@testable import SmartShoppingListServer
import Foundation
import Testing
import Vapor

/// Lab-only admission policy. Reserve one slot per request class even with a stale health observation.
actor LabAdmission: AsyncMiddleware {
    private let permit: URL
    private var reading = false
    private var writing = false

    init(root: URL) {
        permit = root.appendingPathComponent("admit-api")
    }

    func respond(to request: Request, chainingTo next: any AsyncResponder) async throws -> Response {
        guard request.url.path.hasPrefix("/v1/") else {
            return try await next.respond(to: request)
        }
        let read = request.method == .GET
        guard FileManager.default.fileExists(atPath: permit.path), !(read ? reading : writing) else {
            return Response(status: .serviceUnavailable, headers: ["Retry-After": "1"])
        }
        if read { reading = true } else { writing = true }
        defer {
            if read { reading = false } else { writing = false }
        }
        return try await next.respond(to: request)
    }
}

func rehearseAvailability(root: URL, owner: ShoppingFixture.User, group: UUID) async throws {
    try await withLabHTTP(root: root, socket: "api.sock") {
        try await runLabClient(script: "availability.py", owner: owner, group: group)
    }
}

func withLabHTTP(root: URL, socket: String, run: () async throws -> Void) async throws {
    let server = try app.http.server.shared
    try await server.start(address: .unixDomainSocket(path: root.appendingPathComponent(socket).path))
    do {
        try await run()
    } catch {
        await server.shutdown()
        throw error
    }
    await server.shutdown()
}

func runLabClient(
    script: String,
    owner: ShoppingFixture.User,
    group: UUID,
    arguments: [String] = []
) async throws {
    // Keep the synthetic bearer off disk, logs and process arguments.
    let input = try JSONEncoder().encode(["token": owner.token, "group": group.uuidString.lowercased()])
    try await runLabClient(script: script, arguments: arguments, input: input)
}

func runLabClient(script: String, arguments: [String] = [], input: Data) async throws {
    let pipe = Pipe()
    let process = Process()
    process.executableURL = URL(fileURLWithPath: try #require(Environment.get("SL_PYTHON")))
    process.arguments = ["recovery/" + script] + arguments
    process.standardInput = pipe
    try pipe.fileHandleForWriting.write(contentsOf: input)
    try pipe.fileHandleForWriting.close()
    // Leave cooperative threads available to serve the Python client's requests.
    let status: Int32 = try await withCheckedThrowingContinuation { continuation in
        process.terminationHandler = { continuation.resume(returning: $0.terminationStatus) }
        do {
            try process.run()
        } catch {
            continuation.resume(throwing: error)
        }
    }
    try #require(status == 0)
}
