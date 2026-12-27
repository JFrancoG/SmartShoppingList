@testable import SmartShoppingListServer
import Foundation
import FluentPostgresDriver
import Testing
import Vapor

@Test("Witness each deletion before replying", .enabled(if: Environment.get("SL_RECEIPT_CONTINUITY") == "1"))
func deletionReceiptContinuity() async throws {
    let lab = try IntegratedLab()
    try await lab.withDatabase(.source, legacy: true) {}
    try await lab.withDatabase(.source) {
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
        let firstRequest = try await first.prepare()
        let secondRequest = try await second.prepare()
        let thirdRequest = try await third.prepare()
        try lab.step("receipts-start")
        try await loseReply(lab, first, firstRequest)

        // The new connection has not yet been authorized for another acceptance.
        do {
            _ = try await second.service.accept(user: second.user.id, body: secondRequest.body())
            throw APIProblem.invalidRequest
        } catch let error as PSQLError {
            try #require(error.serverInfo?[.sqlState] == "P5401")
        }
        try #require(await second.gateway.numberOfExchanges() == 0)
        try lab.step("receipts-readmit")

        // Hold both simulated exchanges open before allowing either final transaction.
        await second.gateway.suspendExchange()
        await third.gateway.suspendExchange()
        async let left = acceptOnce(second, secondRequest)
        async let right = acceptOnce(third, thirdRequest)
        let deadline = ContinuousClock.now + .seconds(30)
        var overlapping = false
        while !Task.isCancelled, ContinuousClock.now < deadline {
            if await second.gateway.numberOfExchanges() == 1, await third.gateway.numberOfExchanges() == 1 {
                overlapping = true
                break
            }
            try? await Task.sleep(for: .milliseconds(20))
        }
        await second.gateway.resumeExchange()
        await third.gateway.resumeExchange()
        _ = try await (left, right)
        try #require(overlapping)
        // No post-acceptance checkpoint or final SQL query on the writer.
        try lab.step("receipts-crash")
    }
}

private func loseReply(
    _ lab: IntegratedLab,
    _ client: DeletionServiceFixture,
    _ request: DeletionServiceFixture.Preparation
) async throws {
    let blocker = try lab.launch("receipts-interrupt")
    defer {
        if blocker.isRunning { blocker.terminate() }
    }
    let control = lab.root.appendingPathComponent("control")
    let deadline = ContinuousClock.now + .seconds(30)
    while !FileManager.default.fileExists(atPath: control.appendingPathComponent("locked").path) {
        try #require(blocker.isRunning && ContinuousClock.now < deadline)
        try await Task.sleep(for: .milliseconds(20))
    }
    // Discard the response. The client can only use its original operation and secret.
    _ = try await client.service.accept(user: client.user.id, body: request.body())
    try Data().write(to: control.appendingPathComponent("returned"), options: .withoutOverwriting)
    blocker.waitUntilExit()
    try #require(blocker.terminationStatus == 0)
    for _ in 0..<2 {
        let response = try await client.service.status(operation: request.operation, secret: request.secret)
        try verifyAcceptance(response, request)
    }
    do {
        _ = try await client.service.accept(user: client.user.id, body: request.body())
        throw APIProblem.invalidRequest
    } catch let error as APIProblem {
        try #require(error.code == "invalid_session")
    }
    try #require(await client.gateway.numberOfExchanges() == 1)
}

private func acceptOnce(_ client: DeletionServiceFixture, _ request: DeletionServiceFixture.Preparation) async throws {
    let response = try await client.service.accept(user: client.user.id, body: request.body())
    try verifyAcceptance(response, request)
    try #require(await client.gateway.numberOfExchanges() == 1)
}

private func verifyAcceptance(_ response: APIJSON, _ request: DeletionServiceFixture.Preparation) throws {
    let fields = try DeletionServiceFixture.fields(response)
    try #require(fields["status"]?.string == "accepted")
    try #require(fields["operationId"]?.string == request.operation.uuidString.lowercased())
}
