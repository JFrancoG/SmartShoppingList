@testable import SmartShoppingListServer
import FluentKit
import FluentPostgresDriver
import FluentSQL
import Foundation
import Testing
import Vapor

enum MigrationBaseline: Int {
    case production = 3
    case preDeletion = 8
}

// Intentionally outside AppTrait: it would migrate to the latest schema before we could seed the old one.
@Test(
    "Recover the pre-upgrade schema after a failed boot and preserve shared data through restart",
    .enabled(if: Environment.get("SL_MIGRATION_LAB") != nil)
)
func offlineMigrationRehearsal() async throws {
    for baseline in [MigrationBaseline.production, .preDeletion] {
        let lab = try MigrationLab(baseline)
        try await rehearseUpgrade(lab)
        let marker = lab.directory.appendingPathComponent("verified-\(baseline.rawValue)")
        try Data().write(to: marker, options: .withoutOverwriting)
    }
}

private func rehearseUpgrade(_ lab: MigrationLab) async throws {
    let baseline = lab.baseline
    let (fixture, original, dump) = try await lab.withDatabase(.upgrade, legacy: true) { app, db in
        try await app.asyncBoot()
        let sql = try shoppingSQL(db)
        try await requireLedger(sql, baseline, through: baseline.rawValue)
        let fixture = try await LegacyShoppingData.seed(db, baseline: baseline)
        let original = try await LegacySnapshot.capture(sql, baseline: baseline)
        let dump = try lab.dump()

        // Inject a collision only after the clean dump. Each migration must roll back its earlier DDL.
        switch baseline {
        case .production:
            try await sql.raw("CREATE TABLE account_premium_access (collision INTEGER)").run()
        case .preDeletion:
            try await sql.raw("CREATE TABLE account_deletion_tokens (collision INTEGER)").run()
        }
        return (fixture, original, dump)
    }

    try await lab.withDatabase(.upgrade) { app, db in
        do {
            try await app.asyncBoot()
            Issue.record("The server booted despite a conflicting table")
            return
        } catch let error as PSQLError {
            try #require(error.serverInfo?[.sqlState] == "42P07")
        }
        let sql = try shoppingSQL(db)
        switch baseline {
        case .production:
            try await requireLedger(sql, baseline, through: 6)
            try await fixture.checkMembershipMigration(sql)
            try #require(try await sql.raw("""
                SELECT 1 WHERE to_regclass('account_premium_access') IS NOT NULL
                    AND to_regclass('app_store_subscriptions') IS NULL
                    AND NOT EXISTS (SELECT 1 FROM information_schema.columns
                        WHERE table_name = 'users' AND column_name IN ('free_group_id', 'free_group_changed_at'))
                """).first() != nil)
        case .preDeletion:
            try await requireLedger(sql, baseline, through: 10)
            try #require(try await sql.raw("""
                SELECT 1 WHERE to_regclass('account_deletion_jobs') IS NULL
                    AND to_regclass('account_deletion_tokens') IS NOT NULL
                    AND to_regclass('account_deletion_challenges') IS NULL
                    AND to_regclass('subscription_recovery_jobs') IS NULL
                    AND NOT EXISTS (SELECT 1 FROM information_schema.columns
                        WHERE table_name = 'apple_grants' AND column_name = 'validation_id')
                """).first() != nil)
        }
        try await original.requirePreserved(sql)
    }

    // Do not repair, revert or overwrite the interrupted database.
    try lab.restore(dump)
    try await lab.withDatabase(.restore, legacy: true) { app, db in
        let sql = try shoppingSQL(db)
        try await requireLedger(sql, baseline, through: baseline.rawValue)
        try #require(try await sql.raw("""
            SELECT 1 WHERE to_regclass('account_deletion_tokens') IS NULL
                AND NOT EXISTS (SELECT 1 FROM information_schema.columns
                    WHERE table_name = 'users' AND column_name = 'deleting_at')
            """).first() != nil)
        if baseline == .production {
            try #require(try await sql.raw("""
                SELECT 1 WHERE to_regclass('account_premium_access') IS NULL
                    AND to_regclass('group_memberships') IS NULL
                    AND to_regclass('group_administration_transfers') IS NULL
                    AND NOT EXISTS (SELECT 1 FROM information_schema.columns
                        WHERE (table_name = 'groups' AND column_name = 'administrator_user_id')
                           OR (table_name = 'stores' AND column_name = 'archived_at'))
                """).first() != nil)
        }
        try await original.requirePreserved(sql)
        try await app.asyncBoot()
        try await requireLedger(sql, baseline, through: baseline.rawValue)
    }

    for boot in 1...2 {
        try await lab.withDatabase(.restore) { app, db in
            try await app.asyncBoot()
            let sql = try shoppingSQL(db)
            try await requireLedger(sql, baseline, through: 12)
            try await original.requirePreserved(sql)
            try await fixture.checkUpgrade(app, on: sql)
            try await original.requirePreserved(sql)
            if boot == 2 {
                try await fixture.submitPendingOperation(app, on: sql)
            }
        }
    }
}

private func requireLedger(_ sql: any SQLDatabase, _ baseline: MigrationBaseline, through count: Int) async throws {
    let migrations = [
        "CreateTodo", "CreateSharedShopping", "CreateAppleAuthentication", "AddGroupAdministration",
        "AddGroupMemberships", "AddStoreArchiving", "AddAccountPremiumAccess", "AddAppStoreSubscriptions",
        "AddContentProvenance", "AddAccountDeletion", "AddAccountDeletionJobs", "AddSubscriptionRecovery"
    ]
    let rows = try await sql.raw("""
        SELECT name, batch FROM _fluent_migrations ORDER BY batch, created_at, name
        """).all()
    let actual = try rows.map { row in
        let name = try row.decode(column: "name", as: String.self)
        let batch = try row.decode(column: "batch", as: Int.self)
        return "\(batch):\(name)"
    }
    let expected = migrations.prefix(count).enumerated().map { index, name in
        "\(index < baseline.rawValue ? 1 : 2):SmartShoppingListServer.\(name)"
    }
    try #require(actual == expected)
}

private struct MigrationLab {
    enum Target: String {
        case upgrade
        case restore
    }

    let directory: URL
    let baseline: MigrationBaseline

    private func databaseName(_ target: Target) -> String {
        "sl54_m\(baseline.rawValue)_\(target.rawValue)_testing"
    }

    init(_ baseline: MigrationBaseline) throws {
        self.baseline = baseline
        let path = try #require(Environment.get("SL_MIGRATION_LAB"))
        try #require(path.wholeMatch(of: /\/tmp\/sl54b-test\.[a-zA-Z0-9]{8}/) != nil)
        directory = URL(fileURLWithPath: path, isDirectory: true)
        let attributes = try FileManager.default.attributesOfItem(atPath: path)
        try #require(attributes[.type] as? FileAttributeType == .typeDirectory)
        try #require(attributes[.posixPermissions] as? Int == 0o700)
        try #require(FileManager.default.fileExists(atPath: path + "/data/postmaster.pid"))
    }

    func withDatabase<T>(
        _ target: Target,
        legacy: Bool = false,
        run: (Application, any Database) async throws -> T
    ) async throws -> T {
        let app = try await Application.make(.testing)
        let pools = Databases(threadPool: .singleton, on: .singletonMultiThreadedEventLoopGroup)
        let config = DatabaseConfigurationFactory.postgres(configuration: .init(
            unixDomainSocketPath: directory.path + "/.s.PGSQL.55432",
            username: "vapor_test",
            database: databaseName(target)
        ))
        let result: T
        do {
            if legacy && baseline == .production {
                // Same migration definitions and order as the deployed revision dde27b7.
                pools.use(config, as: .psql)
                app.lifecycle.use(MigrateLifecycleHandler(
                    databases: pools,
                    migrations: CreateTodo(),
                    CreateSharedShopping(),
                    CreateAppleAuthentication()
                ))
            } else if legacy {
                // Migration list at 4596c2f, immediately before the account-deletion contract.
                pools.use(config, as: .psql)
                app.lifecycle.use(MigrateLifecycleHandler(
                    databases: pools,
                    migrations: CreateTodo(),
                    CreateSharedShopping(),
                    CreateAppleAuthentication(),
                    AddGroupAdministration(),
                    AddGroupMemberships(),
                    AddStoreArchiving(),
                    AddAccountPremiumAccess(),
                    AddAppStoreSubscriptions()
                ))
            } else {
                try await configure(app, databases: pools, databaseConfiguration: config)
                // configure skips the client contract in .testing. Run the actual middleware on the real routes.
                app.middleware.use(ClientContractMiddleware())
            }
            let db = try pools.database()
            let sql = try shoppingSQL(db)
            let row = try #require(try await sql.raw("""
                SELECT current_setting('data_directory') AS root WHERE inet_server_addr() IS NULL
                    AND current_setting('listen_addresses') = '' AND current_database() = \(bind: databaseName(target))
                """).first())
            let root = try row.decode(column: "root", as: String.self)
            let expected = directory.appendingPathComponent("data").resolvingSymlinksInPath().path
            try #require(URL(fileURLWithPath: root).resolvingSymlinksInPath().path == expected)
            result = try await run(app, db)
        } catch {
            try? await app.asyncShutdown()
            throw error
        }
        try await app.asyncShutdown()
        return result
    }

    // Small synthetic dump only. No unencrypted archive on disk or inherited libpq connection parameters.
    func dump() throws -> Data {
        let process = command(.upgrade, ["pg_dump", "--format=custom"])
        let output = Pipe()
        process.standardOutput = output
        try process.run()
        let data = output.fileHandleForReading.readDataToEndOfFile()
        process.waitUntilExit()
        try #require(process.terminationStatus == 0 && data.starts(with: Data("PGDMP".utf8)))
        return data
    }

    func restore(_ data: Data) throws {
        let process = command(.restore, [
            "pg_restore", "--single-transaction", "--exit-on-error", "--no-owner", "--no-privileges"
        ])
        let input = Pipe()
        process.standardInput = input
        try process.run()
        try input.fileHandleForWriting.write(contentsOf: data)
        try input.fileHandleForWriting.close()
        process.waitUntilExit()
        try #require(process.terminationStatus == 0)
    }

    private func command(_ target: Target, _ arguments: [String]) -> Process {
        let process = Process()
        process.executableURL = URL(fileURLWithPath: "/usr/bin/env")
        process.environment = ["PATH": Environment.get("PATH") ?? ""]
        process.arguments = arguments + [
            "-h", directory.path, "-p", "55432", "-U", "vapor_test", "--no-password", "-d", databaseName(target)
        ]
        return process
    }
}
