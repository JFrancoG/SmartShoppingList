@testable import SmartShoppingListServer
import FluentPostgresDriver
import Foundation
import Testing
import Vapor

@Test("Keep the deletion witness across promotion", .enabled(if: Environment.get("SL_WITNESS_HANDOFF") == "1"))
func deletionWitnessHandoff() async throws {
    let lab = try IntegratedLab()
    try await lab.withDatabase(.source, legacy: true) {}
    let (receipt, later) = try await startHandoff(lab, phase: "witness-start")
    try lab.step("witness-promote")
    try await lab.withDatabase(.replica) {
        let second = try await DeletionServiceFixture.make(user: later)
        let request = try await second.prepare()
        let status = try await second.service.status(operation: receipt.operation, secret: receipt.secret)
        try #require(try DeletionServiceFixture.fields(status)["status"]?.string == "accepted")
        do {
            _ = try await second.service.accept(user: later.id, body: request.body())
            throw APIProblem.invalidRequest
        } catch let error as PSQLError {
            try #require(error.serverInfo?[.sqlState] == "P5401")
        }
        try #require(await second.gateway.numberOfExchanges() == 0)
        try lab.step("witness-resume")
        let response = try await second.service.accept(user: later.id, body: request.body())
        try #require(try DeletionServiceFixture.fields(response)["status"]?.string == "accepted")
        try #require(await second.gateway.numberOfExchanges() == 1)
        try lab.step("witness-check")
    }
}

@Test("Transfer the witness and receipts together", .enabled(if: Environment.get("SL_JOINT_HANDOFF") == "1"))
func jointDeletionHandoff() async throws {
    try await exerciseHandoff(prefix: "joint", phases: ["offline", "witness", "receipts", "both"])
}

@Test("Lose the writer and one independent record", .enabled(if: Environment.get("SL_DUAL_LOSS") != nil))
func dualDeletionLoss() async throws {
    try await exerciseHandoff(prefix: "dual", phases: ["survivor", "rebuild"])
}

private func exerciseHandoff(prefix: String, phases: [String]) async throws {
    let lab = try IntegratedLab()
    try await lab.withDatabase(.source, legacy: true) {}
    let (receipt, later) = try await startHandoff(lab, phase: prefix + "-start")
    try lab.step(prefix + "-promote")
    try await lab.withDatabase(.replica) {
        let client = try await DeletionServiceFixture.make(user: later)
        let request = try await client.prepare()
        let worker = AccountDeletionWorker(service: client.service)
        // Neither partial path nor two connected but unverified senders authorize work.
        for phase in phases {
            try lab.step(prefix + "-" + phase)
            try await blockedBeforeExchange(client, request)
            try await blockedWorker(worker, client)
        }
        try lab.step(prefix + "-admit")
        try await acceptedOnce(client, request)
        for original in [receipt, request] {
            let response = try await client.service.status(operation: original.operation, secret: original.secret)
            let fields = try DeletionServiceFixture.fields(response)
            try #require(fields["operationId"]?.string == original.operation.uuidString.lowercased())
            try #require(fields["status"]?.string == "accepted")
        }
        try lab.step(prefix + "-confirm")
        try #require(try await worker.runNext())
        let result = try await client.service.status(operation: receipt.operation, secret: receipt.secret)
        try #require(try DeletionServiceFixture.fields(result)["status"]?.string == "completed")
        try #require(try await client.userExists())
        try #require(await client.gateway.numberOfRevocations() == 2)
        try #require(await client.gateway.revokedTokens() == Set(["existing-refresh", "reauthenticated-refresh"]))
        try lab.step(prefix + "-final")
    }
}

private func startHandoff(
    _ lab: IntegratedLab,
    phase: String
) async throws -> (DeletionServiceFixture.Preparation, ShoppingFixture.User) {
    try await lab.withDatabase(.source) {
        let first = try await DeletionServiceFixture.make()
        let survivor = try await ShoppingFixture.user()
        let later = try await ShoppingFixture.user()
        for user in [first.user, survivor, later] {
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
        let request = try await first.prepare()
        try lab.step(phase)
        let response = try await first.service.accept(user: first.user.id, body: request.body())
        try #require(try DeletionServiceFixture.fields(response)["status"]?.string == "accepted")
        try #require(await first.gateway.numberOfExchanges() == 1)
        return (request, later)
    }
}
