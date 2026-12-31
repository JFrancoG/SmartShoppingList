@testable import SmartShoppingListServer
import FluentKit
import FluentPostgresDriver
import FluentSQL
import Foundation
import Testing
import Vapor
import VaporTesting

// Run outside AppTrait. Each baseline must start before the current migrations and survive multiple boots.
@Test("Reconcile a migrated legacy backup before checking clients", .enabled(if: Environment.get("SL_BASELINE") != nil))
func integratedRecovery() async throws {
    let lab = try IntegratedLab()
    let fixture = try await lab.withDatabase(.source, legacy: true) {
        try await LegacyAccounts.seed(baseline: lab.baseline)
    }
    if lab.originLoss || lab.partition {
        try await fixture.recoverReplica(lab)
        return
    }
    try lab.step("snapshot")
    try await lab.withDatabase(.source) {
        try lab.step("install")
        try await fixture.changeAfterUpgrade(lab)
    }
    try lab.step("cut")
    try lab.step("interrupt")
    do {
        try await lab.withDatabase(.interrupted) {}
        throw APIProblem.unavailable
    } catch let error as PSQLError {
        try #require(error.serverInfo?[.sqlState] == "42P07")
    }
    try lab.step("restore")
    try await lab.withDatabase(.target) {}
    try lab.step("reconcile")
    for _ in 1...2 {
        try await lab.withDatabase(.target, clients: true) {
            try await fixture.checkClients()
        }
        try lab.step("verify")
    }
    if Environment.get("SL_CAPACITY") != nil {
        try lab.step("clone")
        try await lab.withDatabase(.load) {
            try await CapacityWorkload.run(root: lab.root)
        }
        try lab.step("check-original")
    }
    let marker = lab.root.appendingPathComponent("integrated-\(lab.baseline)")
    try Data().write(to: marker, options: .withoutOverwriting)
}

private struct DomainNode: AsyncMiddleware {
    let node: TrafficNode

    func respond(to request: Request, chainingTo next: any AsyncResponder) async throws -> Response {
        let response = try await next.respond(to: request)
        response.headers.replaceOrAdd(name: "X-Lab-Node", value: node.rawValue)
        return response
    }
}

@Test("Recover both sides of WAL promotion", .enabled(if: Environment.get("SL_WAL_PROMOTION") == "1"))
func walPromotion() async throws {
    let lab = try IntegratedLab()
    try await lab.withDatabase(.source, legacy: true) {}
    let later = try await lab.withDatabase(.source) {
        let pending = try await DeletionServiceFixture.make()
        let survivor = try await ShoppingFixture.user()
        let later = try await ShoppingFixture.user()
        for user in [pending.user, survivor, later] {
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
        let preparation = try await pending.prepare()
        let response = try await pending.service.accept(user: pending.user.id, body: preparation.body())
        try #require(try DeletionServiceFixture.fields(response)["status"]?.string == "accepted")
        return later
    }

    try lab.step("promote-wal")
    try await lab.withDatabase(.replica) {
        let fixture = try await DeletionServiceFixture.make(user: later)
        let preparation = try await fixture.prepare()
        let response = try await fixture.service.accept(user: later.id, body: preparation.body())
        try #require(try DeletionServiceFixture.fields(response)["status"]?.string == "accepted")
    }
}

@Test("Keep installed clients and invitations usable through HTTPS cutover", .enabled(if: Environment.get("SL_DOMAINS") == "1"))
func domainContinuity() async throws {
    let lab = try IntegratedLab()
    try #require(lab.baseline == 3)
    try await lab.withDatabase(.source, legacy: true) {}
    try await lab.withDatabase(.source, clients: true) {
        let owner = try await ShoppingFixture.user()
        let guest = try await ShoppingFixture.user()
        try app.middleware.use(DomainNode(node: .blue), at: .beginning)
        try await withLabHTTP(root: lab.root, socket: "blue.sock") {
            try await lab.withDatabase(.source, clients: true) {
                try app.middleware.use(DomainNode(node: .green), at: .beginning)
                try await withLabHTTP(root: lab.root, socket: "green.sock") {
                    let input = try JSONEncoder().encode([
                        "owner": owner.token, "guest": guest.token, "guestID": guest.id.uuidString.lowercased()
                    ])
                    try await runLabClient(script: "domains.py", input: input)
                }
            }
        }
        let sql = try shoppingSQL(database)
        let memberships = try await sql.raw("""
            SELECT group_id FROM group_memberships WHERE user_id = \(bind: guest.id)
            """).all()
        try #require(memberships.count == 1)
    }
    try Data().write(to: lab.root.appendingPathComponent("domains"), options: .withoutOverwriting)
}

// The coordinator issues one temporary, non-admin credential after both verification boots.
@Test("Resume writes on the admitted target", .enabled(if: Environment.get("SL_WRITER_DB") != nil))
func admittedCutoverWriter() async throws {
    let lab = try IntegratedLab()
    try #require(Environment.get("SL_CUTOVER") == "1" && lab.baseline == 3)
    try #require(Environment.get("SL_WRITER_DB") == Environment.get("SL_TARGET"))
    try await lab.withDatabase(.writer) {
        let client = try await DeletionServiceFixture.make()
        let group = try await ShoppingFixture.group(client.user)
        let items = try await StoreQuotaFixture.add(
            client.user,
            group: group,
            store: "Destino",
            count: 1
        )
        try #require(items.count == 1)

        // Advance only the synthetic retry clock. Exercise the real worker with the local Apple stub.
        let sql = try shoppingSQL(database)
        try await sql.raw("""
            UPDATE account_deletion_jobs SET next_attempt_at = now() WHERE state = 'data_deleted'
            """).run()
        let worker = AccountDeletionWorker(service: client.service)
        try #require(try await worker.runNext())
        try #require(await client.gateway.numberOfRevocations() == 2)
        try #require(await client.gateway.revokedTokens() == Set(["existing-refresh", "reauthenticated-refresh"]))
        try #require(try await !worker.runNext())
    }
    try Data().write(to: lab.root.appendingPathComponent("writer-finished"), options: .withoutOverwriting)
}

struct IntegratedLab {
    enum Role: String {
        case source = "SL_SOURCE"
        case replica = "SL_REPLICA"
        case interrupted = "SL_INTERRUPTED"
        case target = "SL_TARGET"
        case load = "SL_LOAD"
        case writer = "SL_WRITER_DB"
    }

    let root: URL
    let baseline: Int
    let partition = Environment.get("SL_PARTITION") == "1"
    let originLoss = Environment.get("SL_ORIGIN_LOSS") == "1"

    init() throws {
        let path = try #require(Environment.get("SL_LAB"))
        try #require(path.wholeMatch(of: /\/tmp\/sl54a\.[a-zA-Z0-9]{8}/) != nil)
        let attributes = try FileManager.default.attributesOfItem(atPath: path)
        try #require(attributes[.type] as? FileAttributeType == .typeDirectory)
        try #require(attributes[.posixPermissions] as? Int == 0o700)
        root = URL(fileURLWithPath: path, isDirectory: true)
        baseline = try #require(Environment.get("SL_BASELINE").flatMap(Int.init))
        try #require([3, 8].contains(baseline))
    }

    func step(_ phase: String, rebuilding: Bool = false) throws {
        let process = try launch(phase, rebuilding: rebuilding)
        process.waitUntilExit()
        try #require(process.terminationStatus == 0)
    }

    func launch(_ phase: String, rebuilding: Bool = false, input: Pipe? = nil) throws -> Process {
        let process = Process()
        process.executableURL = URL(fileURLWithPath: try #require(Environment.get("SL_PYTHON")))
        let script: String
        if phase == "promote" && Environment.get("SL_PROMOTION_DELETIONS") == "1" {
            script = "live_promotion.py"
            if let input {
                process.standardInput = input
            }
        } else if phase.hasPrefix("coordinated-") {
            try #require(Environment.get("SL_COORDINATED_RETENTION") == "1")
            script = "coordinated_retention.py"
        } else if phase.hasPrefix("retained-") {
            let lost = try #require(Environment.get("SL_RETAINED_LOSS"))
            try #require(["witness", "receipts"].contains(lost))
            script = "retained_recovery.py"
        } else if phase.hasPrefix("retention-") {
            try #require(Environment.get("SL_EVIDENCE_RETENTION") == "1")
            script = "evidence_retention.py"
        } else if phase.hasPrefix("dual-") {
            let lost = try #require(Environment.get("SL_DUAL_LOSS"))
            try #require(["witness", "receipts"].contains(lost))
            script = "dual_loss.py"
        } else if phase.hasPrefix("pending-") {
            try #require(Environment.get("SL_PENDING_HANDOFF") == "1")
            script = "pending_handoff.py"
        } else if phase.hasPrefix("joint-") {
            try #require(Environment.get("SL_JOINT_HANDOFF") == "1")
            script = "joint_handoff.py"
        } else if phase.hasPrefix("recover-receipts-") {
            try #require(Environment.get("SL_RECEIPT_RECOVERY") == "1")
            script = "receipt_recovery.py"
        } else if phase.hasPrefix("interruption-") {
            try #require(Environment.get("SL_INTERRUPTED_DELETION") == "1")
            script = "interrupted_deletion.py"
        } else if phase.hasPrefix("receipts-") {
            try #require(Environment.get("SL_RECEIPT_CONTINUITY") == "1")
            script = "receipt_continuity.py"
        } else if phase.hasPrefix("recover-witness-") {
            try #require(Environment.get("SL_WITNESS_RECOVERY") == "1")
            script = "witness_recovery.py"
        } else if phase.hasPrefix("witness-") {
            try #require(Environment.get("SL_WITNESS_HANDOFF") == "1")
            script = "witness_handoff.py"
        } else if phase.hasPrefix("writes-") {
            try #require(Environment.get("SL_WAL_WRITES") == "1")
            script = "rehearse_writes.py"
        } else if phase == "promote-wal" {
            try #require(Environment.get("SL_WAL_PROMOTION") == "1")
            script = "rehearse_promotion.py"
        } else if phase.hasPrefix("outcomes-") {
            try #require(Environment.get("SL_OUTCOMES") == "1")
            script = "outcomes.py"
        } else if rebuilding {
            try #require(partition && Environment.get("SL_REDUNDANCY") == "1")
            script = "redundancy.py"
        } else if partition {
            script = "network_partition.py"
        } else {
            script = originLoss ? "origin_loss.py" : "integrated.py"
        }
        process.arguments = ["recovery/\(script)", phase]
        try process.run()
        return process
    }

    func withDatabase<T>(
        _ role: Role,
        legacy: Bool = false,
        clients: Bool = false,
        availability: Bool = false,
        trafficNode: TrafficNode? = nil,
        worker: WorkerInstance? = nil,
        run: () async throws -> T
    ) async throws -> T {
        let name = try #require(Environment.get(role.rawValue))
        if role == .source || role == .replica {
            try #require(name == "sl54a_local_testing")
        } else {
            try #require(name.wholeMatch(of: /slrestore_[0-9a-f]{32}_testing/) != nil)
        }
        let directory = root.appendingPathComponent(role == .source ? "source" : "target")
        let port = try #require(Environment.get(role == .source ? "SL_SOURCE_PORT" : "SL_PORT").flatMap(Int.init))
        let file = directory.appendingPathComponent("password")
        let password: String
        if role == .writer {
            password = try #require(Environment.get("SL_WRITER_SECRET"))
        } else {
            password = try String(contentsOf: file, encoding: .utf8).trimmingCharacters(in: .newlines)
        }
        var postgres = SQLPostgresConfiguration(
            unixDomainSocketPath: directory.path + "/.s.PGSQL.\(port)",
            username: role == .writer ? "cutover_writer" : "vapor_test",
            password: password,
            database: name
        )
        if let worker {
            postgres.coreConfiguration.options.additionalStartupParameters = [("application_name", worker.name)]
        } else if Environment.get("SL_INTERRUPTED_DELETION") == "1" ||
                    Environment.get("SL_PENDING_HANDOFF") == "1" || Environment.get("SL_PROMOTION_DELETIONS") == "1" {
            postgres.coreConfiguration.options.additionalStartupParameters = [("application_name", "deletion_lab")]
        }
        // A held synchronous commit must leave a connection for the concurrent admission check.
        let inflight = role == .replica && Environment.get("SL_INFLIGHT_COVERAGE") == "1"
        var limit = availability || trafficNode != nil || worker != nil || inflight ? 2 : 1
        if inflight, let size = Environment.get("SL_READ_POOL_SIZE") {
            try #require(Environment.get("SL_SELECTIVE_ADMISSION") == "1")
            try #require(Environment.get("SL_READ_WAIT") == "1" && Environment.get("SL_GENERATOR") == "reserved")
            try #require(Environment.get("SL_SUSTAINED") == "1")
            try #require(Environment.get("NIO_SINGLETON_GROUP_LOOP_COUNT") == "1")
            try #require(size == "2" || size == "4")
            limit = size == "4" ? 4 : 2
        }
        let configuration = DatabaseConfigurationFactory.postgres(
            configuration: postgres,
            maxConnectionsPerEventLoop: limit
        )
        let application = try await Application.make(.testing)
        let pools = Databases(threadPool: .singleton, on: .singletonMultiThreadedEventLoopGroup)
        let result: T
        do {
            if legacy {
                pools.use(configuration, as: .psql)
                application.lifecycle.use(legacyMigrations(pools))
            } else {
                try await configure(
                    application,
                    databases: pools,
                    databaseConfiguration: configuration,
                    appStoreGateway: worker?.store
                )
                if clients {
                    application.middleware.use(ClientContractMiddleware())
                    if availability {
                        application.middleware.use(LabAdmission(root: root))
                    } else if let trafficNode = worker?.node ?? trafficNode {
                        application.middleware.use(TrafficAdmission(node: trafficNode, databases: pools))
                    }
                }
            }
            let db = try pools.database()
            let sql = try shoppingSQL(db)
            if role == .writer {
                let row = try await sql.raw("""
                    SELECT 1 WHERE current_user = 'cutover_writer' AND current_database() = \(bind: name)
                        AND inet_server_addr() IS NULL AND current_setting('is_superuser') = 'off'
                    """).first()
                try #require(row != nil)
            } else {
                let row = try #require(try await sql.raw("""
                    SELECT current_setting('data_directory') AS root WHERE inet_server_addr() IS NULL
                        AND current_setting('listen_addresses') = '' AND current_database() = \(bind: name)
                    """).first())
                let actual = try row.decode(column: "root", as: String.self)
                let expected = directory.appendingPathComponent("db").resolvingSymlinksInPath().path
                try #require(URL(fileURLWithPath: actual).resolvingSymlinksInPath().path == expected)
            }
            try await application.asyncBoot()
            result = try await $_databases.withValue(pools) {
                try await $_database.withValue(db) {
                    try await $_application.withValue(application, operation: run)
                }
            }
        } catch {
            try? await application.asyncShutdown()
            throw error
        }
        try await application.asyncShutdown()
        return result
    }

    private func legacyMigrations(_ pools: Databases) -> MigrateLifecycleHandler {
        if baseline == 3 {
            return MigrateLifecycleHandler(
                databases: pools,
                migrations: CreateTodo(),
                CreateSharedShopping(),
                CreateAppleAuthentication()
            )
        }
        return MigrateLifecycleHandler(
            databases: pools,
            migrations: CreateTodo(),
            CreateSharedShopping(),
            CreateAppleAuthentication(),
            AddGroupAdministration(),
            AddGroupMemberships(),
            AddStoreArchiving(),
            AddAccountPremiumAccess(),
            AddAppStoreSubscriptions()
        )
    }
}

private struct LegacyAccounts {
    let owner: ShoppingFixture.User
    let successor: ShoppingFixture.User
    let first: ShoppingFixture.User
    let second: ShoppingFixture.User
    let group = UUID()

    static func seed(baseline: Int) async throws -> Self {
        let users = try await Self(
            owner: ShoppingFixture.user(),
            successor: ShoppingFixture.user(),
            first: ShoppingFixture.user(),
            second: ShoppingFixture.user()
        )
        try await database.transaction { transaction in
            try await users.insert(baseline: baseline, on: shoppingSQL(transaction))
        }
        return users
    }

    private func insert(baseline: Int, on sql: any SQLDatabase) async throws {
        if baseline == 3 {
            try await sql.raw("""
                INSERT INTO groups(id,name,creator_user_id) VALUES (\(bind: group),'Casa',\(bind: owner.id))
                """).run()
        } else {
            try await sql.raw("""
                INSERT INTO groups(id,name,creator_user_id,administrator_user_id)
                VALUES (\(bind: group),'Casa',\(bind: owner.id),\(bind: owner.id))
                """).run()
            try await sql.raw("""
                INSERT INTO group_memberships(group_id,user_id)
                VALUES (\(bind: group),\(bind: owner.id)),(\(bind: group),\(bind: successor.id))
                """).run()
            try await sql.raw("""
                INSERT INTO account_premium_access(user_id,verification_environment,premium_until,transition_allowed)
                VALUES (\(bind: owner.id),'Sandbox',now() + interval '1 day',false)
                """).run()
        }
        try await sql.raw("""
            UPDATE users SET group_id = \(bind: group) WHERE id IN (\(bind: owner.id),\(bind: successor.id))
            """).run()
        let store = UUID()
        try await sql.raw("""
            INSERT INTO stores(id,group_id,name,normalized_key)
            VALUES (\(bind: store),\(bind: group),'Mercado','mercado')
            """).run()
        try await sql.raw("""
            INSERT INTO items(id,group_id,store_id,name,status,version,created_by)
            SELECT gen_random_uuid(),\(bind: group),\(bind: store),label,'pending',2,\(bind: owner.id)
            FROM unnest(ARRAY['Café','Pan','Leche']) label
            """).run()
        try await sql.raw("CREATE TABLE rehearsal_control AS SELECT id FROM users WHERE id = \(bind: owner.id)").run()
    }

    @discardableResult
    func changeAfterUpgrade(_ lab: IntegratedLab) async throws -> PendingDeletionReceipt {
        let id = group.uuidString.lowercased()
        let proposal = try await AdministrationFixture.propose(owner, recipient: successor, group: id)
        let complete = try await DeletionServiceFixture.make(user: first)
        let retry = try await DeletionServiceFixture.make(user: second)
        let earlier = try await complete.prepare()
        let later = try await retry.prepare()
        if !lab.originLoss && !lab.partition {
            try lab.step("preparations")
        }
        let accepted = try await ShoppingFixture.request(
            .POST,
            "/v1/groups/\(id)/administration-transfers/\(proposal)/accept",
            successor,
            AdministrationFixture.operation()
        )
        try #require(accepted.status == .ok)
        let logout = try await ShoppingFixture.request(.DELETE, "/v1/session", successor)
        try #require(logout.status == .noContent)
        _ = try await complete.service.accept(user: first.id, body: earlier.body())
        try #require(try await AccountDeletionWorker(service: complete.service).runNext())
        await retry.gateway.setRevocationFailure(true)
        _ = try await retry.service.accept(user: second.id, body: later.body())
        try #require(try await AccountDeletionWorker(service: retry.service).runNext())
        return PendingDeletionReceipt(operation: later.operation, secret: later.secret)
    }

    func recoverReplica(_ lab: IntegratedLab) async throws {
        try #require(lab.baseline == 3)
        try lab.step("replicate")
        let path = "/v1/groups/\(group.uuidString.lowercased())/item-batches"
        let batch = ShoppingFixture.batch(names: ["Arroz"], stores: ["Mercado"])

        @Sendable func submit(_ batch: APIJSON, to client: Application) async throws -> Data {
            var headers: HTTPHeaders = ["Authorization": "Bearer \(owner.token)", "X-SmartList-Contract": "0.6"]
            headers.contentType = .json
            let response = try await client.sendRequest(
                .POST,
                path,
                headers: headers,
                body: ByteBuffer(bytes: try APIEncoding.data(batch))
            )
            try #require(response.status == .created)
            return Data(response.body.readableBytesView)
        }

        let (receipt, deletion) = try await lab.withDatabase(.source) {
            let deletion = try await changeAfterUpgrade(lab)
            let client = try app
            let receiptURL = lab.root.appendingPathComponent("client-receipt")
            if lab.partition {
                let data = try await submit(batch, to: client)
                try data.write(to: receiptURL, options: .withoutOverwriting)
                return (data, deletion)
            }
            // Keep an unrelated change open on its own connection. The API commits on another one.
            return try await database.withConnection { connection in
                let sql = try shoppingSQL(connection)
                try await sql.raw("BEGIN").run()
                let pending = try await sql.raw("""
                    UPDATE origin_probe SET ready = false WHERE ready RETURNING ready
                    """).all()
                try #require(pending.count == 1)
                let data = try await submit(batch, to: client)
                try data.write(to: receiptURL, options: .withoutOverwriting)
                // Lose the database while the application is still running. No final snapshot or export.
                try lab.step("lose")
                return (data, deletion)
            }
        }
        try lab.step("recover")
        for _ in 1...2 {
            try await lab.withDatabase(.replica, clients: true) {
                try await checkClients()
                let retry = try await submit(batch, to: app)
                try #require(retry == receipt)
            }
            try lab.step("verify")
        }
        let marker = lab.root.appendingPathComponent(lab.partition ? "partition" : "origin-loss")
        try Data().write(to: marker, options: .withoutOverwriting)

        guard Environment.get("SL_REDUNDANCY") == "1" else { return }
        try lab.step("rebuild", rebuilding: true)
        let next = ShoppingFixture.batch(names: ["Avena"], stores: ["Mercado"])
        let confirmed = try await lab.withDatabase(.replica, clients: true) {
            let data = try await submit(next, to: app)
            try #require(data != receipt)
            try data.write(to: lab.root.appendingPathComponent("protected-receipt"), options: .withoutOverwriting)
            // Stop the promoted writer immediately after the second 201, with Vapor still running.
            try lab.step("interrupt", rebuilding: true)
            return data
        }
        try lab.step("resume", rebuilding: true)
        try await lab.withDatabase(.replica, clients: true) {
            try await checkClients()
            let originalRetry = try await submit(batch, to: app)
            let newRetry = try await submit(next, to: app)
            try #require(originalRetry == receipt && newRetry == confirmed)
        }
        try lab.step("verify", rebuilding: true)
        try Data().write(to: lab.root.appendingPathComponent("redundancy"), options: .withoutOverwriting)

        if Environment.get("SL_WORKERS") == "1" {
            try await rehearseWorkers(lab, deletion: deletion)
            return
        }

        if Environment.get("SL_TRAFFIC") == "1" {
            try await rehearseTraffic(lab)
            return
        }

        if Environment.get("SL_AVAILABILITY") == "1" {
            try await lab.withDatabase(.replica, clients: true, availability: true) {
                try await rehearseAvailability(root: lab.root, owner: owner, group: group)
                try await checkClients()
            }
            try Data().write(to: lab.root.appendingPathComponent("availability"), options: .withoutOverwriting)
            return
        }

        guard Environment.get("SL_OUTCOMES") == "1" else { return }
        let pending = try await lab.withDatabase(.replica, clients: true) {
            let scenario = try await UncertainOutcomes.make(owner: owner, competitor: successor.id, group: group)
            try await scenario.loseReplies(deletion)
            return scenario
        }
        try lab.step("outcomes-pending")
        for pass in 1...2 {
            try await lab.withDatabase(.replica, clients: true) {
                try await checkClients()
                try await pending.reconcile(deletion, firstPass: pass == 1)
            }
            try lab.step(pass == 1 ? "outcomes-settled" : "outcomes-verify")
        }
        try Data().write(to: lab.root.appendingPathComponent("outcomes"), options: .withoutOverwriting)
    }

    private func rehearseWorkers(_ lab: IntegratedLab, deletion: PendingDeletionReceipt) async throws {
        let scenario = try await WorkerHandoff.make(owner: owner, group: group, pending: deletion)
        try await lab.withDatabase(.replica, clients: true, worker: scenario.green) {
            let destination = try scenario.worker()
            try await withLabHTTP(root: lab.root, socket: "green.sock") {
                try await lab.withDatabase(.replica, clients: true, worker: scenario.blue) {
                    try await withLabHTTP(root: lab.root, socket: "blue.sock") {
                        try await scenario.switchServers(to: destination)
                    }
                }
                try await lab.withDatabase(.replica, clients: true, worker: scenario.blue) {
                    try await scenario.rejectInactiveWorker()
                }
                // A new pool on the right node without the admitted instance ID must also fail.
                let impostor = WorkerInstance(node: .green, store: scenario.green.store)
                try await lab.withDatabase(.replica, clients: true, worker: impostor) {
                    try await scenario.rejectInactiveWorker()
                }
                try await scenario.finish(on: destination)
            }
        }
        try await lab.withDatabase(.replica, clients: true) {
            try await checkClients()
            try await scenario.checkReceipt()
        }
        try Data().write(to: lab.root.appendingPathComponent("workers"), options: .withoutOverwriting)
    }

    private func rehearseTraffic(_ lab: IntegratedLab) async throws {
        try await lab.withDatabase(.replica, clients: true, trafficNode: .blue) {
            try await withLabHTTP(root: lab.root, socket: "blue.sock") {
                try await lab.withDatabase(.replica, clients: true, trafficNode: .green) {
                    try await withLabHTTP(root: lab.root, socket: "green.sock") {
                        try await runLabClient(script: "traffic.py", owner: owner, group: group)
                    }
                }
            }
        }
        try await lab.withDatabase(.replica, clients: true) {
            try await checkClients()
        }
        try Data().write(to: lab.root.appendingPathComponent("traffic"), options: .withoutOverwriting)
    }

    func checkClients() async throws {
        let previous = try await ShoppingFixture.request(.GET, "/v1/me", owner)
        try #require(previous.status == .upgradeRequired)
        for user in [owner, successor, first, second] {
            let headers: HTTPHeaders = ["Authorization": "Bearer \(user.token)", "X-SmartList-Contract": "0.6"]
            let response = try await app.sendRequest(.GET, "/v1/me", headers: headers)
            if user.id == owner.id {
                try #require(response.status == .ok)
                let denied = try await app.sendRequest(
                    .GET,
                    "/v1/groups/\(group.uuidString.lowercased())/invitations",
                    headers: headers
                )
                try #require(denied.status == .forbidden)
            } else {
                try #require(response.status == .unauthorized)
            }
        }
    }
}
