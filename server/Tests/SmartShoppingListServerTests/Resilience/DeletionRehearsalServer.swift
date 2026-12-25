@testable import SmartShoppingListServer
import FluentKit
import FluentPostgresDriver
import FluentSQL
import Foundation
import NIOCore
import Testing
import Vapor
import VaporTesting

/// Only the external coordinator can observe a dropped connection and restart this process.
@Test(.enabled(if: Environment.get("SL_DELETION_LAB") != nil), .timeLimit(.minutes(2)))
func deletionResilienceServer() async throws {
    let path = try #require(Environment.get("SL_DELETION_LAB"))
    try #require(path.hasPrefix("/tmp/sl54e-") && path.split(separator: "/").count == 2)
    let attributes = try FileManager.default.attributesOfItem(atPath: path)
    try #require(attributes[.type] as? FileAttributeType == .typeDirectory)
    try #require(attributes[.posixPermissions] as? Int == 0o700)
    let lab = DeletionLab(root: URL(fileURLWithPath: path))
    try #require(lab.exists(".s.PGSQL.55433"))

    let databases = Databases(threadPool: .singleton, on: .singletonMultiThreadedEventLoopGroup)
    let fixtures = try await Application.make(.testing)
    let environment = Environment(name: "testing", arguments: [
        "DeletionLab", "serve", "--hostname", "127.0.0.1", "--port", "0"
    ])
    let server = try await Application.make(environment)
    do {
        let config = DatabaseConfigurationFactory.postgres(configuration: .init(
            unixDomainSocketPath: path + "/.s.PGSQL.55433",
            username: "vapor_test",
            database: "sl54e_deletion_testing"
        ))
        try await configure(fixtures, databases: databases, databaseConfiguration: config)
        try await fixtures.asyncBoot()
        try await lab.serve(server, fixtures: fixtures, databases: databases)
    } catch {
        try await server.asyncShutdown()
        try await fixtures.asyncShutdown()
        throw error
    }
    try await server.asyncShutdown()
    try await fixtures.asyncShutdown()
}

private struct DeletionLab: Sendable {
    let root: URL

    func exists(_ name: String) -> Bool {
        FileManager.default.fileExists(atPath: root.appendingPathComponent(name).path)
    }

    func wait(for name: String) async throws {
        while !exists(name) {
            try await Task.sleep(for: .milliseconds(25))
        }
    }

    func signal(_ name: String, data: Data = Data()) throws {
        try data.write(to: root.appendingPathComponent(name), options: .atomic)
    }

    func serve(_ server: Application, fixtures: Application, databases: Databases) async throws {
        let vault = try RefreshTokenVault(activeVersion: "test", keyData: ["test": Data(repeating: 7, count: 32)])
        let gateway = RehearsalApple(lab: self)
        let authentication = AppleAuthenticationService(
            databases: databases,
            gateway: gateway,
            vault: vault,
            accountCapacity: .init()
        )
        let service = AccountDeletionService(databases: databases, gateway: gateway, vault: vault)
        server.middleware = Middlewares()
        server.middleware.use(APIErrorMiddleware())
        server.middleware.use(ClientContractMiddleware())
        if exists("fixture") {
            server.lifecycle.use(AccountDeletionLifecycle(worker: AccountDeletionWorker(service: service)))
        } else {
            // Keep the worker off until the client has lost the original response.
            server.middleware.use(HoldAcceptance(lab: self))
            try await $_database.withValue(databases.database()) {
                try await $_application.withValue(fixtures) {
                    try await seed(vault)
                }
            }
        }
        try server.register(collection: AccountDeletionRoutes(service: service, authentication: authentication))
        try server.register(collection: ShoppingRoutes(
            databases: databases,
            authentication: authentication,
            invitationOrigin: "https://links.test",
            accountCapacity: .init()
        ))
        let http = server.http.server.shared
        try await server.startup()
        let port = try #require(http.localAddress?.port)
        try signal("port", data: Data(String(port).utf8))
        // SwiftPM may put its test helper in a different process group. Only kill this host.
        while !exists("stop") && exists("port") {
            if exists("crash") {
                try signal("crashing")
                raise(SIGKILL)
            }
            try await Task.sleep(for: .milliseconds(25))
        }
    }

    private func seed(_ vault: RefreshTokenVault) async throws {
        let owner = try await ShoppingFixture.user()
        let member = try await ShoppingFixture.user()
        let group = try await ShoppingFixture.group(owner)
        try await ShoppingFixture.join(member, group: group)
        for (user, name) in [(owner, "Pan"), (member, "Café")] {
            let response = try await ShoppingFixture.request(
                .POST,
                "/v1/groups/\(group)/item-batches",
                user,
                ShoppingFixture.batch(names: [name], stores: ["Mercado"])
            )
            try #require(response.status == .created)
        }
        let sql = try shoppingSQL(database)
        let row = try await sql.raw("SELECT id FROM apple_grants WHERE user_id = \(bind: member.id)").first()
        let grant = try #require(row).decode(column: "id", as: UUID.self)
        let token = try vault.seal("existing-refresh", grantID: grant)
        try await sql.raw("""
            UPDATE apple_grants SET encrypted_refresh_token = \(bind: token.ciphertext)
            WHERE id = \(bind: grant)
            """).run()
        let fixture = ["owner": owner.token, "member": member.token, "subject": member.id.uuidString, "group": group]
        try signal("fixture", data: JSONEncoder().encode(fixture))
    }
}

private struct HoldAcceptance: AsyncMiddleware {
    let lab: DeletionLab

    func respond(to request: Request, chainingTo next: any AsyncResponder) async throws -> Response {
        let response = try await next.respond(to: request)
        if response.status == .accepted && request.url.path == "/v1/account/deletions" {
            try lab.signal("committed")
            try await lab.wait(for: "stop")
        }
        return response
    }
}

private struct RehearsalApple: AppleGateway {
    let lab: DeletionLab

    func verifyIdentityToken(_ token: String, nonce: String) async throws -> String {
        let parts = token.components(separatedBy: "|")
        guard parts.count == 2, parts[1] == nonce else { throw AppleGatewayError.rejected }
        return parts[0]
    }

    func exchange(code: String) async throws -> AppleTokenResponse {
        try lab.signal("exchange-\(UUID())")
        try await lab.wait(for: "allow-exchange")
        return AppleTokenResponse(identityToken: code, refreshToken: "reauthenticated-refresh")
    }

    func validate(refreshToken: String) async throws -> AppleTokenResponse {
        throw AppleGatewayError.unavailable
    }

    func revoke(refreshToken: String) async throws {
        let grant: String
        switch refreshToken {
        case "existing-refresh": grant = "original"
        case "reauthenticated-refresh": grant = "new"
        default: throw AppleGatewayError.rejected
        }
        let online = lab.exists("online")
        try lab.signal("revoke-\(online ? "ok" : "failed")-\(grant)-\(UUID())")
        guard online else { throw AppleGatewayError.unavailable }
    }
}
