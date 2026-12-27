@testable import SmartShoppingListServer
import FluentPostgresDriver
import Testing
import Vapor

@Test("Recover the deletion witness after restart or loss", .enabled(if: Environment.get("SL_WITNESS_RECOVERY") == "1"))
func deletionWitnessRecovery() async throws {
    let lab = try IntegratedLab()
    try await lab.withDatabase(.source, legacy: true) {}
    try await lab.withDatabase(.source) {
        let (first, second, third) = try await recoveryAccounts()
        let initial = try await first.prepare()
        try lab.step("recover-witness-start")
        try await acceptedOnce(first, initial)
        let next = try await second.prepare()
        try lab.step("recover-witness-stop")
        try await blockedBeforeExchange(second, next)
        try lab.step("recover-witness-restart")
        try await acceptedOnce(second, next)
        let last = try await third.prepare()
        try lab.step("recover-witness-lose")
        try await blockedBeforeExchange(third, last)
        try lab.step("recover-witness-rebuild")
        try await acceptedOnce(third, last)
        for receipt in [initial, next, last] {
            let response = try await third.service.status(operation: receipt.operation, secret: receipt.secret)
            try #require(try DeletionServiceFixture.fields(response)["status"]?.string == "accepted")
        }
        try lab.step("recover-witness-confirm")
    }
}

@Test("Rebuild the independent receipt store", .enabled(if: Environment.get("SL_RECEIPT_RECOVERY") == "1"))
func deletionReceiptRecovery() async throws {
    let lab = try IntegratedLab()
    try await lab.withDatabase(.source, legacy: true) {}
    try await lab.withDatabase(.source) {
        let (first, second, third) = try await recoveryAccounts()
        let initial = try await first.prepare()
        let next = try await second.prepare()
        let last = try await third.prepare()
        try lab.step("recover-receipts-start")
        try await acceptedOnce(first, initial)
        try lab.step("recover-receipts-first")
        try await acceptedOnce(second, next)
        try lab.step("recover-receipts-lose")

        let worker = AccountDeletionWorker(service: first.service)
        try await blockedBeforeExchange(third, last)
        try await blockedWorker(worker, first)
        try lab.step("recover-receipts-rebuild")
        // A streaming replacement still has no grant to process deletions.
        try await blockedBeforeExchange(third, last)
        try await blockedWorker(worker, first)
        try lab.step("recover-receipts-admit")
        try await acceptedOnce(third, last)
        for receipt in [initial, next, last] {
            let response = try await third.service.status(operation: receipt.operation, secret: receipt.secret)
            let fields = try DeletionServiceFixture.fields(response)
            try #require(fields["operationId"]?.string == receipt.operation.uuidString.lowercased())
            try #require(fields["status"]?.string == "accepted")
        }
        try lab.step("recover-receipts-confirm")
        try #require(try await worker.runNext())
        try #require(try await !first.userExists())
        try #require(try await second.userExists())
        try #require(try await third.userExists())
        try #require(await first.gateway.numberOfRevocations() == 2)
        try #require(await first.gateway.revokedTokens() == Set(["existing-refresh", "reauthenticated-refresh"]))
        try lab.step("recover-receipts-retire")
    }
}

private func blockedWorker(_ worker: AccountDeletionWorker, _ client: DeletionServiceFixture) async throws {
    do {
        _ = try await worker.runNext()
        throw APIProblem.invalidRequest
    } catch let error as PSQLError {
        try #require(error.serverInfo?[.sqlState] == "P5401")
    }
    try #require(try await client.userExists())
    try #require(await client.gateway.numberOfRevocations() == 0)
}

private typealias RecoveryAccounts = (DeletionServiceFixture, DeletionServiceFixture, DeletionServiceFixture)

private func recoveryAccounts() async throws -> RecoveryAccounts {
    let survivor = try await ShoppingFixture.user()
    let first = try await DeletionServiceFixture.make()
    let second = try await DeletionServiceFixture.make()
    let third = try await DeletionServiceFixture.make()
    for user in [first.user, second.user, third.user, survivor] {
        let group = try await ShoppingFixture.group(user)
        _ = try await StoreQuotaFixture.add(
            user,
            group: group,
            store: "Test",
            count: 3
        )
    }
    let sql = try shoppingSQL(database)
    try await sql.raw("""
        CREATE TABLE rehearsal_control AS SELECT id FROM users WHERE id = \(bind: survivor.id)
        """).run()
    return (first, second, third)
}

private func blockedBeforeExchange(
    _ client: DeletionServiceFixture,
    _ request: DeletionServiceFixture.Preparation
) async throws {
    do {
        _ = try await client.service.accept(user: client.user.id, body: request.body())
        throw APIProblem.invalidRequest
    } catch let error as PSQLError {
        try #require(error.serverInfo?[.sqlState] == "P5401")
    }
    try #require(await client.gateway.numberOfExchanges() == 0)
}

private func acceptedOnce(
    _ client: DeletionServiceFixture,
    _ request: DeletionServiceFixture.Preparation
) async throws {
    let response = try await client.service.accept(user: client.user.id, body: request.body())
    try #require(try DeletionServiceFixture.fields(response)["status"]?.string == "accepted")
    try #require(await client.gateway.numberOfExchanges() == 1)
}
