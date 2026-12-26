@testable import SmartShoppingListServer
import FluentPostgresDriver
import Foundation
import Testing
import Vapor

/// The connection label identifies a synthetic node in this lab, never a production credential.
struct WorkerInstance {
    let node: TrafficNode
    let store: RecoveryGateway
    let id = UUID()
    var name: String { node.rawValue + ":" + id.uuidString }
}

/// One revocation request stays in flight across the switch. Its replacement loses the reply.
private actor DelayedRevocations: AppleGateway {
    private var calls: [String] = []
    private var released = false
    private var lateSuccess = false
    private var dropNextReply = false

    func verifyIdentityToken(_ token: String, nonce: String) throws -> String { throw AppleGatewayError.rejected }
    func exchange(code: String) throws -> AppleTokenResponse { throw AppleGatewayError.rejected }
    func validate(refreshToken: String) throws -> AppleTokenResponse { throw AppleGatewayError.rejected }

    func revoke(refreshToken: String) async throws {
        calls.append(refreshToken)
        if calls.count == 2 {
            let deadline = ContinuousClock.now + .seconds(30)
            while !released {
                guard ContinuousClock.now < deadline else { throw AppleGatewayError.unavailable }
                try await Task.sleep(for: .milliseconds(10))
            }
            lateSuccess = true
        } else if dropNextReply {
            dropNextReply = false
            throw AppleGatewayError.unavailable
        }
    }

    func waitForPendingCall() async throws {
        let deadline = ContinuousClock.now + .seconds(10)
        while calls.count < 2 {
            guard ContinuousClock.now < deadline else { throw APIProblem.unavailable }
            try await Task.sleep(for: .milliseconds(10))
        }
    }

    func loseNextReply() throws {
        try #require(calls.count == 4 && !released)
        dropNextReply = true
    }

    func release() {
        released = true
    }

    func verify() throws {
        let expected = ["existing-refresh", "reauthenticated-refresh"]
        try #require(lateSuccess && !dropNextReply)
        try #require(calls.count == 6)
        try #require(calls.prefix(2).sorted() == expected)
        try #require(calls[2...3].sorted() == expected)
        try #require(calls[4] == calls[1] && calls[5] == calls[1])
    }
}

struct WorkerHandoff {
    let owner: ShoppingFixture.User
    let group: UUID
    let pending: PendingDeletionReceipt
    let blue: WorkerInstance
    let green: WorkerInstance
    private let provider = DelayedRevocations()

    static func make(owner: ShoppingFixture.User, group: UUID, pending: PendingDeletionReceipt) async throws -> Self {
        let now = Date()
        let store = RecoveryGateway(expiry: now.addingTimeInterval(3_600), now: now)
        try await store.setAppAccountToken(originalTransactionID: "700000", token: owner.id)
        return Self(
            owner: owner,
            group: group,
            pending: pending,
            blue: WorkerInstance(node: .blue, store: store),
            green: WorkerInstance(node: .green, store: store)
        )
    }

    private func phase(_ name: String) async throws {
        try await runLabClient(
            script: "workers.py",
            owner: owner,
            group: group,
            arguments: [name, blue.name, green.name]
        )
    }

    private func deletionService() throws -> AccountDeletionService {
        let vault = try RefreshTokenVault(activeVersion: "test", keyData: ["test": Data(repeating: 7, count: 32)])
        return try AccountDeletionService(databases: testDatabases, gateway: provider, vault: vault)
    }

    func worker() throws -> AccountDeletionWorker {
        try AccountDeletionWorker(service: deletionService())
    }

    private func refused(_ worker: AccountDeletionWorker) async throws {
        do {
            _ = try await worker.runNext()
            throw APIProblem.invalidRequest
        } catch let error as PSQLError {
            try #require(error.serverInfo?[.sqlState] == "P5401")
        }
    }

    func switchServers(to destination: AccountDeletionWorker) async throws {
        let source = try worker()
        try await phase("expired")
        try await refused(source)
        try await phase("start")
        async let delayed = source.runNext()
        try await provider.waitForPendingCall()

        // Accept another deletion while the source still serves requests. It must remain queued through the pause.
        let fresh = try await DeletionServiceFixture.make()
        let request = try await fresh.prepare()
        _ = try await fresh.service.accept(user: fresh.user.id, body: request.body())
        try await phase("pause")
        try await refused(worker())
        try await phase("probe")
        try await refused(destination)
        try await phase("open")
        try await refused(worker())
        try #require(try await destination.runNext())
        try #require(try await !fresh.userExists())
        try #require(try await !destination.runNext())

        try await phase("expire-job")
        try await provider.loseNextReply()
        try #require(try await destination.runNext())
        try await phase("lost")
        await provider.release()
        let finished = try await delayed
        try #require(finished)
        try await phase("late")
    }

    func rejectInactiveWorker() async throws {
        try await refused(worker())
    }

    func finish(on destination: AccountDeletionWorker) async throws {
        try #require(try await destination.runNext())
        try #require(try await !destination.runNext())
        try await provider.verify()
        try await phase("verify")
    }

    func checkReceipt() async throws {
        let service = try deletionService()
        let result = try await service.status(operation: pending.operation, secret: pending.secret)
        let fields = try DeletionServiceFixture.fields(result)
        try #require(fields["status"] == .string("completed"))
        try #require(fields["appleRevocationOutcome"] == .string("confirmed"))
    }
}
