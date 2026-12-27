@testable import SmartShoppingListServer
import FluentPostgresDriver
import Foundation
import Testing
import Vapor

@Test("Keep the deletion witness across promotion", .enabled(if: Environment.get("SL_WITNESS_HANDOFF") == "1"))
func deletionWitnessHandoff() async throws {
    let lab = try IntegratedLab()
    try await lab.withDatabase(.source, legacy: true) {}
    let (receipt, later) = try await lab.withDatabase(.source) {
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
        try lab.step("witness-start")
        let response = try await first.service.accept(user: first.user.id, body: request.body())
        try #require(try DeletionServiceFixture.fields(response)["status"]?.string == "accepted")
        return (request, later)
    }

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
