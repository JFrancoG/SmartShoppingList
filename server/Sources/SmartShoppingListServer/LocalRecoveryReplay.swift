#if DEBUG
import FluentKit
import FluentPostgresDriver
import FluentSQL
import Foundation
import Vapor

/// Internal helper for recovery/local.py. Never boot Vapor, migrate or run a worker on a restored database.
enum LocalRecoveryReplay {
    static func run() async throws {
        let environment = ProcessInfo.processInfo.environment
        guard let socket = environment["SL_SOCKET"], socket.hasPrefix("/"),
              let password = environment["SL_PASSWORD"], !password.isEmpty,
              let name = environment["SL_TARGET"], name.wholeMatch(of: /slrestore_[0-9a-f]{32}_testing/) != nil,
              let token = environment["SL_TOKEN"].flatMap(UUID.init(uuidString:)) else {
            throw APIProblem.unavailable
        }
        let databases = Databases(threadPool: .singleton, on: .singletonMultiThreadedEventLoopGroup)
        databases.use(.postgres(configuration: .init(
            unixDomainSocketPath: socket,
            username: "vapor_test",
            password: password,
            database: name
        )), as: .psql)
        do {
            try await databases.database().accountTransaction(exclusive: true) { transaction in
                let sql = try shoppingSQL(transaction)
                guard try await sql.raw("""
                    SELECT 1 FROM local_restore.guard_token
                    WHERE token = \(bind: token) AND current_database() = \(bind: name)
                        AND inet_server_addr() IS NULL
                    """).first() != nil else {
                    throw APIProblem.unavailable
                }
                // Also finish local erasure for accounts accepted but still awaiting purge at snapshot time.
                let accounts = try await sql.raw("""
                    SELECT id FROM users WHERE deleting_at IS NOT NULL
                    UNION SELECT id FROM local_restore.pending ORDER BY id
                    """).all()
                for row in accounts {
                    let id = try row.decode(column: "id", as: UUID.self)
                    try await sql.raw("""
                        UPDATE users SET deleting_at = COALESCE(deleting_at, clock_timestamp())
                        WHERE id = \(bind: id)
                        """).run()
                    try await AccountDataPurger.purge(user: id, on: sql)
                }
                try await sql.raw("UPDATE local_restore.guard_token SET applied = TRUE").run()
            }
        } catch {
            await databases.shutdownAsync()
            throw error
        }
        await databases.shutdownAsync()
    }
}
#endif
