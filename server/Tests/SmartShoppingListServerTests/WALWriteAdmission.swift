@testable import SmartShoppingListServer
import FluentPostgresDriver
import Foundation
import Testing
import Vapor
import VaporTesting

@Test("Gate writes and worker checkpoints on WAL coverage", .enabled(if: Environment.get("SL_WAL_WRITES") == "1"))
func walWriteAdmission() async throws {
    let lab = try IntegratedLab()
    try await lab.withDatabase(.source, legacy: true) {}
    try await lab.withDatabase(.source) {
        let survivor = try await ShoppingFixture.user()
        let group = try await ShoppingFixture.group(survivor)
        let items = try await StoreQuotaFixture.add(
            survivor,
            group: group,
            store: "Test",
            count: 3
        )
        let sql = try shoppingSQL(database)
        try await sql.raw("""
            CREATE TABLE rehearsal_control AS SELECT id FROM users WHERE id = \(bind: survivor.id)
            """).run()
        let first = try await DeletionServiceFixture.make()
        let queued = try await DeletionServiceFixture.make()
        let waiting = try await queued.prepare()
        let second = try await DeletionServiceFixture.make()
        let pending = try await first.prepare()
        let next = try await second.prepare()
        try lab.step("writes-start")
        _ = try await first.service.accept(user: first.user.id, body: pending.body())

        let provider = DelayedRevocations()
        let service = try AccountDeletionService(databases: testDatabases, gateway: provider, vault: first.service.vault)
        let worker = AccountDeletionWorker(service: service)
        async let inFlight = requireWALRefusal {
            _ = try await worker.runNext()
        }
        try await provider.waitForPendingCall()
        _ = try await queued.service.accept(user: queued.user.id, body: waiting.body())
        try lab.step("writes-block")
        await provider.release()
        try await inFlight
        try await requireWALRefusal {
            _ = try await worker.runNext()
        }
        try await requireWALRefusal {
            _ = try await second.service.accept(user: second.user.id, body: next.body())
        }
        try #require(await second.gateway.numberOfExchanges() == 0)
        try #require(await provider.calls.count == 2)
        let status = try await service.status(operation: pending.operation, secret: pending.secret)
        try #require(try DeletionServiceFixture.fields(status)["status"]?.string == "data_deleted")

        try #require(try await queued.userExists())
        let product = try #require(items.first?["id"]?.string)
        let store = try #require(items.first?["storeId"]?.string)
        let purchase = APIJSON.object([
            "operationId": .string(UUID().uuidString.lowercased()), "storeId": .string(store),
            "items": .array([.object(["id": .string(product), "expectedVersion": .integer(3)])])
        ])
        let endpoint = "/v1/groups/\(group)"
        let invitation = endpoint + "/invitations"
        let path = endpoint + "/item-batches"
        let payload = ShoppingFixture.batch(names: ["Leche"], stores: ["Test"])
        let operations: [(String, APIJSON)] = [
            (path, payload), (endpoint + "/purchases", purchase), (invitation, .object([:]))
        ]
        for (route, body) in operations {
            let response = try await ShoppingFixture.request(
                .POST,
                route,
                survivor,
                body
            )
            try #require(response.status == .serviceUnavailable)
        }
        let logout = try await ShoppingFixture.request(.DELETE, "/v1/session", survivor)
        try #require(logout.status == .serviceUnavailable)
        let listed = try await ShoppingFixture.request(.GET, invitation, survivor)
        try #require(listed.status == .ok)
        try lab.step("writes-resume")
        try #require(try await worker.runNext())
        let queuedWorker = AccountDeletionWorker(service: queued.service)
        try #require(try await queuedWorker.runNext())
        try #require(try await !queued.userExists())
        try #require(await queued.gateway.numberOfRevocations() == 2)
        try #require(try await !worker.runNext())
        let calls = await provider.calls
        try #require(calls.count == 3)
        try #require(calls.prefix(2).sorted() == ["existing-refresh", "reauthenticated-refresh"])
        try #require(calls[2] == calls[1])
        _ = try await second.service.accept(user: second.user.id, body: next.body())
        let resumed = AccountDeletionWorker(service: second.service)
        try #require(try await resumed.runNext())
        try #require(try await !resumed.runNext())
        try #require(await second.gateway.numberOfRevocations() == 2)

        let accepted = try await ShoppingFixture.request(
            .POST,
            path,
            survivor,
            payload
        )
        let replay = try await ShoppingFixture.request(
            .POST,
            path,
            survivor,
            payload
        )
        try #require(accepted.status == .created && replay.status == .created)
        try #require(accepted.body.string == replay.body.string)
        let purchased = try await ShoppingFixture.request(
            .POST,
            endpoint + "/purchases",
            survivor,
            purchase
        )
        try #require(purchased.status == .ok)
        let created = try await ShoppingFixture.request(
            .POST,
            invitation,
            survivor,
            .object([:])
        )
        try #require(created.status == .created)
        let closed = try await ShoppingFixture.request(.DELETE, "/v1/session", survivor)
        try #require(closed.status == .noContent)
        try lab.step("writes-check")
    }
}

private func requireWALRefusal(_ operation: () async throws -> Void) async throws {
    do {
        try await operation()
        throw APIProblem.invalidRequest
    } catch let error as PSQLError {
        try #require(error.serverInfo?[.sqlState] == "P5402")
    }
}
