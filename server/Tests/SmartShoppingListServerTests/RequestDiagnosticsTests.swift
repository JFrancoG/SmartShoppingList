@testable import SmartShoppingListServer
import Logging
import Synchronization
import Testing
import Vapor
import VaporTesting

extension SmartShoppingListServerTests {
    @Test("Access logs use registered routes and omit client metadata on success and failure")
    func requestDiagnostics() async throws {
        let application = try app
        let capture = HTTPLogCapture()
        let previousLogger = application.logger
        application.logger = capture.logger
        defer { application.logger = previousLogger }
        let headers: HTTPHeaders = [
            "X-Request-Id": "PRIVATE_REQUEST", "User-Agent": "PRIVATE_AGENT",
            "Authorization": "Bearer PRIVATE_AUTH", "Cookie": "PRIVATE_COOKIE"
        ]
        let landing = try await application.sendRequest(
            .GET, "/invite/abcdabcd-1234-4321-8765-123456789abc?token=PRIVATE_QUERY", headers: headers
        )
        #expect(landing.status == .ok)
        let missing = try await application.sendRequest(.GET, "/PRIVATE_UNKNOWN", headers: headers)
        #expect(missing.status == .notFound)
        let items = try await application.sendRequest(
            .GET, "/v1/groups/PRIVATE_GROUP/stores/PRIVATE_STORE/items?cursor=PRIVATE_CURSOR", headers: headers
        )
        #expect(items.status == .unauthorized)
        let deletion = try await application.sendRequest(
            .POST, "/v1/account/deletions/status?secret=PRIVATE_QUERY",
            headers: ["Content-Type": "application/json", "X-Request-Id": "PRIVATE_REQUEST"],
            body: ByteBuffer(string: #"{"operationId":"PRIVATE_OPERATION","statusSecret":"PRIVATE_SECRET"}"#)
        )
        #expect(deletion.status == .badRequest)
        let rows = capture.entries
        #expect(!String(reflecting: rows).contains("PRIVATE"))
        #expect(rows.map { $0.metadata["route"] } == [
            "GET /invite/:invitationId", "unmatched", "GET /v1/groups/:groupId/stores/:storeId/items",
            "POST /v1/account/deletions/status"
        ])
        #expect(rows.map { $0.metadata["status"] } == ["200", "404", "401", "400"])
        for row in rows {
            #expect(row.message == "HTTP request")
            #expect(row.error == nil)
            #expect(Set(row.metadata.keys) == ["route", "status", "duration"])
            #expect(["fast", "medium", "slow"].contains(row.metadata["duration"] ?? ""))
        }
    }

    @Test("Even an escaping error and a downstream logger cannot expose request details")
    func requestDiagnosticsFailure() async throws {
        let application = try app
        let capture = HTTPLogCapture()
        let previousLogger = application.logger
        application.logger = capture.logger
        defer { application.logger = previousLogger }
        let request = Request(
            application: application,
            method: .POST,
            url: "/PRIVATE_PATH",
            headers: ["X-Request-Id": "PRIVATE_ID"],
            collectedBody: .init(string: "PRIVATE_BODY"),
            logger: capture.logger,
            on: application.eventLoopGroup.next()
        )
        let next = AsyncBasicResponder { req in
            req.logger.notice("fixed diagnostic")
            throw Abort(.internalServerError, reason: "PRIVATE_ERROR")
        }
        let response = try await RequestDiagnosticsMiddleware().respond(to: request, chainingTo: next)
        #expect(response.status == .internalServerError)
        let rows = capture.entries
        #expect(rows.map(\.message) == ["fixed diagnostic", "HTTP request"])
        #expect(rows.first?.metadata.isEmpty == true)
        #expect(rows.last?.metadata["status"] == "500")
        #expect(!String(reflecting: rows).contains("PRIVATE"))
    }
}

private final class HTTPLogCapture: Sendable {
    struct Entry: Sendable {
        let message: String
        let metadata: [String: String]
        let error: String?
    }
    private let storage = Mutex<[Entry]>([])
    var entries: [Entry] { storage.withLock { $0 } }
    var logger: Logger { Logger(label: "test.http") { _ in Handler(capture: self) } }

    private struct Handler: LogHandler {
        let capture: HTTPLogCapture
        var metadata: Logger.Metadata = [:]
        var metadataProvider: Logger.MetadataProvider?
        var logLevel: Logger.Level = .info
        subscript(metadataKey key: String) -> Logger.Metadata.Value? {
            get { metadata[key] }
            set { metadata[key] = newValue }
        }
        func log(event: LogEvent) {
            var fields = metadata
            fields.merge(metadataProvider?.get() ?? [:]) { _, new in new }
            fields.merge(event.metadata ?? [:]) { _, new in new }
            let entry = Entry(message: event.message.description, metadata: fields.mapValues(\.description),
                              error: event.error.map { String(reflecting: $0) })
            capture.storage.withLock { $0.append(entry) }
        }
    }
}
