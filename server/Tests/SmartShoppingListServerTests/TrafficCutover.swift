@testable import SmartShoppingListServer
import FluentKit
import FluentSQL
import Foundation
import Vapor

enum TrafficNode: String, Sendable {
    case blue, green
}

/// Both test servers check their own lease, even for requests delayed by the proxy.
struct TrafficAdmission: AsyncMiddleware {
    let node: TrafficNode
    let databases: Databases

    func respond(to request: Request, chainingTo next: any AsyncResponder) async throws -> Response {
        if request.url.path == "/hello" {
            let response = try await next.respond(to: request)
            response.headers.replaceOrAdd(name: "X-Lab-Node", value: node.rawValue)
            return response
        }
        guard let generation = UUID(uuidString: request.headers.first(name: "X-Lab-Generation") ?? "") else {
            return unavailable()
        }
        let probe = request.method == .GET && request.url.path == "/v1/me"
        return try await databases.database().transaction { transaction in
            let sql = try shoppingSQL(transaction)
            // Share the barrier until the downstream transaction has finished. The coordinator
            // can close admission immediately, but cannot change the route while a request holds it.
            try await sql.raw("SELECT pg_advisory_xact_lock_shared(54019)").run()
            let lease = try await sql.raw("""
                SELECT 1 FROM lab_traffic WHERE node = \(bind: node.rawValue)
                    AND generation = \(bind: generation) AND expires_at > clock_timestamp()
                    AND (phase = 'live' OR (phase = 'probe' AND \(bind: probe)))
                    AND (node = 'blue' OR sealed OR \(bind: probe))
                """).first()
            guard lease != nil else { return unavailable() }
            let response = try await next.respond(to: request)
            response.headers.replaceOrAdd(name: "X-Lab-Node", value: node.rawValue)
            return response
        }
    }

    private func unavailable() -> Response {
        Response(status: .serviceUnavailable, headers: ["Retry-After": "1"])
    }
}
