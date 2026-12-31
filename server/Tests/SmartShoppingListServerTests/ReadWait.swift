@testable import SmartShoppingListServer
import Dispatch
import FluentKit
import Vapor

/// Only the promoted socket fixture installs this observer. Keep the real authentication and page transaction.
struct ReadWait: SessionAuthenticating {
    let authentication: any SessionAuthenticating

    private struct Authentication: StorageKey {
        typealias Value = (start: UInt64, end: UInt64)
    }

    static var now: UInt64 { DispatchTime.now().uptimeNanoseconds }

    func authenticate(_ request: Request) async throws -> UUID {
        let start = Self.now
        let user = try await authentication.authenticate(request)
        request.storage[Authentication.self] = (start, Self.now)
        return user
    }

    static func finish(_ response: Response, request: Request, start: UInt64, pageEnd: UInt64) throws {
        guard let auth = request.storage[Authentication.self] else { throw APIProblem.unavailable }
        let phases = [auth.start - start, auth.end - auth.start, pageEnd - auth.end, now - pageEnd]
        response.headers.replaceOrAdd(name: "X-Lab-Read-Ns", value: phases.map(String.init).joined(separator: ","))
    }

    // Time a separate checkout on the same event loop. Release immediately without executing a query.
    static func probe(_ databases: Databases) async throws -> Response {
        let database = try databases.database()
        let start = now
        let elapsed = try await database.withConnection { connection in
            connection.eventLoop.makeSucceededFuture(now - start)
        }.get()
        return Response(status: .noContent, headers: ["X-Lab-Checkout-Ns": String(elapsed)])
    }
}
