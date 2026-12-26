@testable import SmartShoppingListServer
import FluentPostgresDriver
import Foundation
import NIOCore
import Testing
import Vapor

/// Each invocation runs in its own Swift Testing process. Only the local coordinator starts these hosts.
@Test(.enabled(if: Environment.get("SL_IDENTITY_NODE") != nil), .timeLimit(.minutes(3)))
func identityHandoffServer() async throws {
    let path = try #require(Environment.get("SL_LAB"))
    let node = try #require(Environment.get("SL_IDENTITY_NODE"))
    try #require(["blue", "green", "restarted"].contains(node))
    try #require(path.wholeMatch(of: /\/tmp\/sl54a\.[a-zA-Z0-9]{8}/) != nil)
    try #require(Environment.get("SL_SOURCE") == "sl54a_local_testing")
    for directory in [path, path + "/source", path + "/" + node] {
        let attributes = try FileManager.default.attributesOfItem(atPath: directory)
        try #require(attributes[.type] as? FileAttributeType == .typeDirectory)
        try #require(attributes[.posixPermissions] as? Int == 0o700)
    }
    let port = try #require(Environment.get("SL_PORT").flatMap(UInt16.init))
    let source = URL(fileURLWithPath: path + "/source")
    let password = try String(contentsOf: source.appendingPathComponent("password"), encoding: .utf8)
    let configuration = DatabaseConfigurationFactory.postgres(configuration: .init(
        unixDomainSocketPath: source.appendingPathComponent(".s.PGSQL.\(port)").path,
        username: "vapor_test",
        password: password.trimmingCharacters(in: .newlines),
        database: "sl54a_local_testing"
    ))
    let databases = Databases(threadPool: .singleton, on: .singletonMultiThreadedEventLoopGroup)
    let migrations = try await Application.make(.testing)
    let server = try await Application.make(.testing)
    do {
        try await configure(migrations, databases: databases, databaseConfiguration: configuration)
        try await migrations.asyncBoot()
        let host = IdentityHost(directory: URL(fileURLWithPath: path + "/" + node), node: node)
        try await host.serve(server, databases: databases)
    } catch {
        try await server.asyncShutdown()
        try await migrations.asyncShutdown()
        throw error
    }
    try await server.asyncShutdown()
    try await migrations.asyncShutdown()
}

private struct IdentityHost: Sendable {
    let directory: URL
    let node: String

    func exists(_ file: String) -> Bool {
        FileManager.default.fileExists(atPath: directory.appendingPathComponent(file).path)
    }

    func signal(_ file: String, data: Data = Data()) throws {
        try data.write(to: directory.appendingPathComponent(file), options: .atomic)
    }

    func serve(_ server: Application, databases: Databases) async throws {
        let vault = try RefreshTokenVault(
            activeVersion: node == "blue" ? "v1" : "v2",
            keyData: ["v1": Data(repeating: 7, count: 32), "v2": Data(repeating: 8, count: 32)]
        )
        let gateway = IdentityApple(host: self)
        let identity = AppleAuthenticationService(databases: databases, gateway: gateway, vault: vault)
        let deletion = AccountDeletionService(databases: databases, gateway: gateway, vault: vault)
        server.middleware = Middlewares()
        server.middleware.use(APIErrorMiddleware())
        server.middleware.use(ClientContractMiddleware())
        try server.register(collection: AppleAuthenticationRoutes(service: identity))
        try server.register(collection: AccountDeletionRoutes(service: deletion, authentication: identity))
        try await server.asyncBoot()
        let http = server.http.server.shared
        try await http.start(address: .unixDomainSocket(path: directory.appendingPathComponent("api.sock").path))
        do {
            try signal("ready", data: Data(String(ProcessInfo.processInfo.processIdentifier).utf8))
            let worker = AccountDeletionWorker(service: deletion)
            var round = 1
            while !exists("stop") {
                if exists("crash") {
                    try signal("crashing")
                    raise(SIGKILL)
                }
                if exists("work-\(round)") {
                    try #require(try await worker.runNext())
                    try signal("done-\(round)")
                    round += 1
                }
                try await Task.sleep(for: .milliseconds(20))
            }
        } catch {
            await http.shutdown()
            throw error
        }
        await http.shutdown()
    }
}

/// Record only fixture categories. Never write identity proofs, bearer values or provider tokens.
private actor IdentityApple: AppleGateway {
    let host: IdentityHost
    private var events: [String] = []

    init(host: IdentityHost) {
        self.host = host
    }

    func verifyIdentityToken(_ token: String, nonce: String) throws -> String {
        let parts = token.split(separator: "|")
        guard parts.count == 2, parts[1] == nonce else { throw AppleGatewayError.rejected }
        return String(parts[0])
    }

    func exchange(code: String) throws -> AppleTokenResponse {
        let login = code.hasPrefix("login:")
        let initial = host.node == "blue" ? "fixture-initial" : "fixture-secondary"
        return AppleTokenResponse(
            identityToken: login ? String(code.dropFirst(6)) : code,
            refreshToken: login ? initial : "fixture-deletion"
        )
    }

    private func record(_ operation: String, token: String) throws {
        let category: String
        switch token {
        case "fixture-initial": category = "original"
        case "fixture-secondary": category = "secondary"
        case "fixture-blue": category = "source"
        case "fixture-green": category = "destination"
        case "fixture-restarted": category = "restarted"
        case "fixture-deletion": category = "proof"
        default: throw AppleGatewayError.rejected
        }
        events.append(operation + ":" + category)
        try host.signal("events", data: JSONEncoder().encode(events))
    }

    func validate(refreshToken: String) async throws -> AppleTokenResponse {
        try record("validate", token: refreshToken)
        let deadline = ContinuousClock.now + .seconds(30)
        while host.exists("hold") {
            guard ContinuousClock.now < deadline else { throw AppleGatewayError.unavailable }
            try await Task.sleep(for: .milliseconds(10))
        }
        if host.exists("unavailable") {
            throw AppleGatewayError.unavailable
        }
        if host.exists("invalid") {
            throw AppleGatewayError.invalidGrant
        }
        return AppleTokenResponse(identityToken: nil, refreshToken: "fixture-" + host.node)
    }

    func revoke(refreshToken: String) throws {
        try record("revoke", token: refreshToken)
    }
}
