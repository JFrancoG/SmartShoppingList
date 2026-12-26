@testable import SmartShoppingListServer
import FluentSQL
import Foundation
import Testing
import Vapor
import VaporTesting

struct PendingDeletionReceipt: Sendable {
    let operation: UUID
    let secret: String
}

/// Only the client intentions and the simulated providers outlive each application instance.
struct UncertainOutcomes: Sendable {
    let owner: ShoppingFixture.User
    let competitor: UUID
    let group: UUID
    let store: RecoveryGateway
    let challenge: RecoveryFixture.Challenge
    let competingChallenge: RecoveryFixture.Challenge
    let revocations = DeletionAppleGateway()
    let committed = UUID()
    let rolledBack = UUID()
    let notification = "notification-during-recovery"

    static func make(owner: ShoppingFixture.User, competitor: UUID, group: UUID) async throws -> Self {
        let fixture = try await RecoveryFixture.make()
        return try await Self(
            owner: owner,
            competitor: competitor,
            group: group,
            store: fixture.gateway,
            challenge: fixture.challenge(owner.id),
            competingChallenge: fixture.challenge(competitor)
        )
    }

    private func add(_ name: String, operation: UUID) async throws -> TestingHTTPResponse {
        let batch = ShoppingFixture.batch(names: [name], stores: ["Mercado"])
        guard case .object(var fields) = batch else { throw APIProblem.invalidRequest }
        fields["operationId"] = .string(operation.uuidString.lowercased())
        var headers: HTTPHeaders = ["Authorization": "Bearer \(owner.token)", "X-SmartList-Contract": "0.6"]
        headers.contentType = .json
        return try await app.sendRequest(
            .POST,
            "/v1/groups/\(group.uuidString.lowercased())/item-batches",
            headers: headers,
            body: ByteBuffer(bytes: try APIEncoding.data(APIJSON.object(fields)))
        )
    }

    private func receipt(_ operation: UUID) async throws -> Data? {
        let sql = try shoppingSQL(database)
        let row = try await sql.raw("""
            SELECT body FROM mutation_receipts WHERE user_id = \(bind: owner.id)
                AND operation_id = \(bind: operation) AND status = 201 AND operation_type = 'addItems'
            """).first()
        guard let row else { return nil }
        return try Data(row.decode(column: "body", as: String.self).utf8)
    }

    private func deletionService() throws -> AccountDeletionService {
        let vault = try RefreshTokenVault(activeVersion: "test", keyData: ["test": Data(repeating: 7, count: 32)])
        return try AccountDeletionService(databases: testDatabases, gateway: revocations, vault: vault)
    }

    private func retryDeletion(_ deletion: PendingDeletionReceipt) async throws {
        // Only advance the pending job's retry clock. Never resubmit the deletion with a revoked session.
        let sql = try shoppingSQL(database)
        let rows = try await sql.raw("""
            UPDATE account_deletion_jobs SET next_attempt_at = clock_timestamp()
            WHERE id = \(bind: deletion.operation) AND state = 'data_deleted' AND lease_id IS NULL RETURNING id
            """).all()
        try #require(rows.count == 1)
        let worker = try AccountDeletionWorker(service: deletionService())
        try #require(try await worker.runNext())
    }

    private func checkDeletion(_ deletion: PendingDeletionReceipt, completed: Bool) async throws {
        let service = try deletionService()
        let result = try await service.status(operation: deletion.operation, secret: deletion.secret)
        let fields = try DeletionServiceFixture.fields(result)
        try #require(fields["status"] == .string(completed ? "completed" : "data_deleted"))
        try #require(fields["appleRevocationOutcome"] == (completed ? .string("confirmed") : .null))
        let worker = AccountDeletionWorker(service: service)
        try #require(try await !worker.runNext())
        let attempts = await revocations.revocationAttempts
        try #require(attempts == ["existing-refresh": completed ? 2 : 1, "reauthenticated-refresh": 1])
        try #require(await revocations.revokedTokens().count == 2)
    }

    func loseReplies(_ deletion: PendingDeletionReceipt) async throws {
        // Check the injected fault at the server boundary. The client keeps neither response.
        try #require(try await add("Sal", operation: committed).status == .created)
        let sql = try shoppingSQL(database)
        try await sql.raw("ALTER TABLE items ADD CONSTRAINT lab_reject CHECK(name <> 'Pimienta')").run()
        try #require(try await add("Pimienta", operation: rolledBack).status == .serviceUnavailable)
        try await sql.raw("ALTER TABLE items DROP CONSTRAINT lab_reject").run()

        await revocations.loseReplyAfterRevoking("existing-refresh")
        try await retryDeletion(deletion)
        try await checkDeletion(deletion, completed: false)

        let fixture = try RecoveryFixture.bind(store)
        await store.failAfterApplyingOnce()
        do {
            _ = try await fixture.recover(owner.id, challenge)
            throw APIProblem.invalidRequest
        } catch AppStoreGatewayError.unavailable {}
        try #require(await store.tokens == [owner.id])
    }

    private func reconcileItems(firstPass: Bool) async throws {
        let saved = try #require(try await receipt(committed))
        let before = try await receipt(rolledBack)
        try #require((before == nil) == firstPass)
        let conflict = try await add("Otro", operation: committed)
        try #require(conflict.status == .conflict)
        try #require(try ShoppingFixture.object(conflict)["code"] == .string("idempotency_key_reused"))
        let replay = try await add("Sal", operation: committed)
        try #require(replay.status == .created && Data(replay.body.readableBytesView) == saved)
        let retry = try await add("Pimienta", operation: rolledBack)
        let persisted = try #require(try await receipt(rolledBack))
        try #require(retry.status == .created && Data(retry.body.readableBytesView) == persisted)
        if let before {
            try #require(before == persisted)
        }
    }

    func reconcile(_ deletion: PendingDeletionReceipt, firstPass: Bool) async throws {
        try await reconcileItems(firstPass: firstPass)
        let subscriptions = try SubscriptionService(databases: testDatabases, gateway: store)
        if firstPass {
            try await checkDeletion(deletion, completed: false)
            try await retryDeletion(deletion)
            let fixture = try RecoveryFixture.bind(store)
            do {
                _ = try await fixture.recover(competitor, competingChallenge)
                throw APIProblem.invalidRequest
            } catch let error as APIProblem {
                try #require(error.code == "transaction_already_bound")
            }
            do {
                try await subscriptions.notification(signed: notification)
                throw APIProblem.invalidRequest
            } catch let error as APIProblem {
                try #require(error.status == .serviceUnavailable && error.code == "subscription_unavailable")
            }
            try #require(await store.tokens == [owner.id])
            let sql = try shoppingSQL(database)
            try #require(try await sql.raw("SELECT 1 FROM account_premium_access").all().isEmpty)
            try #require(try await sql.raw("SELECT 1 FROM app_store_notifications").all().isEmpty)
            let result = try await fixture.recover(owner.id, challenge)
            try #require(try RecoveryFixture.fields(result)["acknowledgedTransactionId"] == .string("700002"))
            _ = try await fixture.recover(owner.id, challenge)
        }
        try await subscriptions.notification(signed: notification)
        try #require(await store.tokens == [owner.id, owner.id])
        try await checkDeletion(deletion, completed: true)
    }
}
