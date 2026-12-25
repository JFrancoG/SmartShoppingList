import FluentSQL
import Testing

/// Compare every old column of every seeded row, including identifiers, timestamps and opaque session material.
/// Keep the values in memory. Report only the table name on failure.
struct LegacySnapshot {
    private let source: MigrationBaseline
    private let rows: [String: [String]]

    static func capture(_ sql: any SQLDatabase, baseline: MigrationBaseline) async throws -> Self {
        var rows: [String: [String]] = [:]
        var tables = [
            "users", "apple_grants", "app_sessions", "groups", "stores", "items", "invitations", "mutation_receipts"
        ]
        if baseline == .preDeletion {
            tables += [
                "group_memberships", "group_administration_transfers", "account_premium_access",
                "app_store_subscriptions", "app_store_transactions"
            ]
        }
        for table in tables {
            let values = try await snapshot(table, baseline: baseline, on: sql)
            try #require(!values.isEmpty, "Missing legacy fixture in \(table)")
            rows[table] = values
        }
        return Self(source: baseline, rows: rows)
    }

    func requirePreserved(_ sql: any SQLDatabase) async throws {
        for (table, before) in rows {
            let unchanged = try await Self.snapshot(table, baseline: source, on: sql) == before
            try #require(unchanged, "Unexpected change to legacy rows in \(table)")
        }
    }

    private static func snapshot(
        _ table: String,
        baseline: MigrationBaseline,
        on sql: any SQLDatabase
    ) async throws -> [String] {
        var added: [String] = switch table {
        case "users": ["deleting_at"]
        case "apple_grants": ["validation_id", "validation_deadline", "validation_uncertain"]
        case "groups": ["pending_administration"]
        case "stores": ["created_by", "name_redacted"]
        case "items": ["name_author_user_id", "quantity_author_user_id", "name_redacted"]
        case "mutation_receipts": ["result_removed"]
        case "app_store_subscriptions": ["detached_at"]
        default: []
        }
        if baseline == .production {
            switch table {
            case "users": added += ["free_group_id", "free_group_changed_at"]
            case "groups": added += ["administrator_user_id", "closed_at"]
            case "stores": added.append("archived_at")
            default: break
            }
        }
        let result = try await sql.raw("""
            SELECT (to_jsonb(t) - \(bind: added)::text[])::text AS value FROM \(ident: table) AS t ORDER BY value
            """).all()
        return try result.map { try $0.decode(column: "value", as: String.self) }
    }
}
