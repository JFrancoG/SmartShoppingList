@testable import SmartShoppingListServer
import FluentPostgresDriver
import Foundation
import Testing
import Vapor

/// Only these two socket-only hosts install the experimental response policy.
private struct DeletionAdmission: AsyncMiddleware {
    let service: AccountDeletionService
    let control: URL
    let source: Bool

    private var bounded: Bool { !source && Environment.get("SL_BOUNDED_ADMISSION") == "1" }

    let measureReads = Environment.get("SL_READ_WAIT") == "1"
    let measureBursts = Environment.get("SL_BURST_ORDER") != nil

    // A diagnostic is never a capacity grant. Only the admission gate can issue the busy epoch.
    enum Refusal: String, Error {
        case coverage, pending, changed, evidence, mutation, overlap, checking
        case session, queue, occupied, timeout
    }

    func retryLater(_ reason: Refusal) throws -> Response {
        let response = try APIEncoding.response(APIProblem.unavailable.json, status: .serviceUnavailable)
        response.headers.replaceOrAdd(name: "Retry-After", value: "1")
        if !source && Environment.get("SL_SELECTIVE_ADMISSION") == "1" {
            response.headers.replaceOrAdd(name: "X-Lab-Reason", value: reason.rawValue)
        }
        return response
    }

    private enum Barrier: String {
        case claim, status, cancel, session, renewed

        func wait(in control: URL) async throws {
            let paused = control.appendingPathComponent("paused-" + rawValue)
            let resume = control.appendingPathComponent("resume-" + rawValue)
            try Data().write(to: paused, options: .withoutOverwriting)
            let deadline = ContinuousClock.now + .seconds(30)
            while !FileManager.default.fileExists(atPath: resume.path) {
                guard ContinuousClock.now < deadline else { throw APIProblem.unavailable }
                try await Task.sleep(for: .milliseconds(10))
            }
        }
    }

    // A replacement sender can be healthy without authorizing a reply from its predecessor.
    private func coverage() async throws -> String? {
        let sql = try shoppingSQL(service.databases.database())
        let row = try await sql.raw("""
            SELECT ROW(a.boot, a.policy, a.sender, a.connected, a.receipt_pid, a.receipt_start)::text AS generation
            FROM local_history.admission a
            JOIN local_history.witness_sender w ON (w.pid, w.backend_start) = (a.sender, a.connected)
            JOIN local_history.receipt_sender r ON (r.pid, r.backend_start) = (a.receipt_pid, a.receipt_start)
            WHERE a.boot = pg_postmaster_start_time() AND a.policy = current_setting('synchronous_standby_names')
              AND current_setting('synchronous_commit') = 'remote_apply'
            """).first()
        return try row?.decode(column: "generation", as: String.self)
    }

    func readyGeneration() async throws -> Result<String, Refusal> {
        guard let generation = try await coverage() else { return .failure(.coverage) }
        let sql = try shoppingSQL(service.databases.database())
        let pending = try await sql.raw("""
            SELECT 1 FROM local_history.acceptances a
            WHERE NOT EXISTS (
                SELECT FROM local_history.confirmed_jobs c JOIN account_deletion_jobs j ON j.id = c.job
                WHERE c.position = a.position AND c.account = a.account AND j.user_id = c.account
            ) LIMIT 1
            """).first()
        guard pending == nil else { return .failure(.pending) }
        guard let current = try await coverage() else { return .failure(.coverage) }
        guard current == generation else { return .failure(.changed) }
        return .success(generation)
    }

    func respond(to request: Request, chainingTo next: any AsyncResponder) async throws -> Response {
        let arrival = measureBursts ? ReadWait.now : 0
        let timed = measureReads && bounded && request.method == .GET && request.url.path.hasSuffix("/stores")
        let start = timed ? ReadWait.now : 0
        // Reject before authentication, challenge allocation or a FOR UPDATE status query.
        guard let initial = try await coverage() else { return try retryLater(.coverage) }
        let barrier = Environment.get("SL_INFLIGHT_COVERAGE") == "1"
            ? request.headers.first(name: "X-Lab-Hold").flatMap(Barrier.init(rawValue:))
            : nil
        let sql = try shoppingSQL(service.databases.database())
        let path = request.url.path
        if path == "/v1/account/deletions/status" || path == "/v1/account/deletions/cancel" {
            _ = try await request.body.collect(max: 131_072).get()
            let fields: Set<String> = ["operationId", "statusSecret"]
            let body = try APIObject.body(request, allowed: fields, required: fields)
            let operation = try body.uuid("operationId")
            let secretHash = try IdentitySecrets.hash(body.string("statusSecret"))
            let pending = try await sql.raw("""
                SELECT 1 FROM account_deletion_jobs j WHERE j.id = \(bind: operation)
                  AND j.secret_hash = \(bind: secretHash) AND j.accepted_at IS NOT NULL
                  AND NOT EXISTS (SELECT FROM local_history.confirmed_jobs c
                                  WHERE c.job = j.id AND c.account = j.user_id)
                """).first()
            guard pending == nil else { return try retryLater(.pending) }
        }
        if barrier == .claim {
            try await barrier?.wait(in: control)
        }
        guard let before = try await coverage() else { return try retryLater(.coverage) }
        guard before == initial else { return try retryLater(.changed) }
        let response = try await next.respond(to: request)
        let pageEnd = timed ? ReadWait.now : 0
        guard (200..<300).contains(response.status.code) else { return response }
        guard try await hasEvidence(request, response) else { return try retryLater(.evidence) }
        if barrier != .claim {
            try await barrier?.wait(in: control)
        }
        guard let after = try await coverage() else { return try retryLater(.coverage) }
        guard after == initial else { return try retryLater(.changed) }
        if measureBursts && measureReads && bounded,
           timed || (request.method == .POST && path.hasSuffix("/item-batches")) {
            response.headers.replaceOrAdd(name: "X-Lab-Arrival-Ns", value: String(arrival))
        }
        if timed {
            try ReadWait.finish(
                response,
                request: request,
                start: start,
                pageEnd: pageEnd
            )
        }
        return response
    }

    private func hasEvidence(_ request: Request, _ response: Response) async throws -> Bool {
        let sql = try shoppingSQL(service.databases.database())
        let path = request.url.path
        guard response.status == .accepted || response.status == .ok else { return true }
        guard path.hasPrefix("/v1/account/deletions") || path == "/v1/account/deletion-session-status" else {
            return true
        }
        guard let data = response.body.data,
              let fields = try JSONSerialization.jsonObject(with: data) as? [String: Any] else {
            throw APIProblem.unavailable
        }
        if path == "/v1/account/deletion-session-status" {
            guard let token = request.headers.bearerAuthorization?.token else { return false }
            guard let accepted = fields["deletionAccepted"] as? Bool else { return false }
            if accepted {
                return try await sql.raw("""
                    SELECT 1 FROM local_history.confirmed_jobs c
                    JOIN app_sessions s ON s.user_id = c.account AND s.token_hash = ANY(c.sessions)
                    WHERE s.token_hash = \(bind: IdentitySecrets.hash(token)) AND s.revoked_at IS NOT NULL
                    """).first() != nil
            }
            if bounded {
                // A snapshot during SyncRep may see the claimed challenge but not the session receipt yet.
                return try await sql.raw("""
                    SELECT 1 FROM app_sessions s JOIN account_deletion_jobs j ON j.user_id = s.user_id
                    WHERE s.token_hash = \(bind: IdentitySecrets.hash(token))
                      AND (j.accepted_at IS NOT NULL OR (j.state = 'prepared' AND EXISTS (
                          SELECT FROM account_deletion_challenges c WHERE c.job_id = j.id AND c.claimed_at IS NOT NULL
                      )))
                    """).first() == nil
            }
        } else if response.status == .accepted || fields["status"] as? String == "accepted" {
            guard let value = fields["operationId"] as? String, let job = UUID(uuidString: value) else {
                throw APIProblem.unavailable
            }
            if try await sql.raw("""
                SELECT 1 FROM local_history.confirmed_jobs c JOIN account_deletion_jobs j
                  ON j.id = c.job AND j.user_id = c.account WHERE c.job = \(bind: job)
                """).first() == nil {
                if response.status == .accepted {
                    try await holdAcceptance()
                }
                return false
            }
        }
        return true
    }

    private func holdAcceptance() async throws {
        let name = source ? "raw-3" : "raw-4"
        try Data().write(to: control.appendingPathComponent(name), options: .withoutOverwriting)
        if source {
            // The coordinator closes the client socket before the response can leave Vapor.
            let deadline = ContinuousClock.now + .seconds(10)
            while !FileManager.default.fileExists(atPath: control.appendingPathComponent("dropped-3").path) {
                guard ContinuousClock.now < deadline else { throw APIProblem.unavailable }
                try await Task.sleep(for: .milliseconds(10))
            }
        }
    }
}

func rehearseDeletionHTTP(_ lab: IntegratedLab, sessions: [DeletionSessions]) async throws {
    try #require(sessions.count == 2)
    let clients = sessions.map {
        ["subject": $0.client.user.id.uuidString, "token": $0.client.user.token, "other": $0.otherToken]
    }
    let input = Pipe()
    try input.fileHandleForWriting.write(contentsOf: JSONEncoder().encode(clients))
    try input.fileHandleForWriting.close()
    let promotion = try lab.launch("promote", input: input)
    defer {
        if promotion.isRunning {
            promotion.terminate()
        }
    }
    let control = lab.root.appendingPathComponent("control")
    func waitFor(_ phase: String) async throws {
        let sustained = phase == "promoted-stop" && Environment.get("SL_SUSTAINED") == "1"
        let deadline = ContinuousClock.now + .seconds(sustained ? 240 : 90)
        while !FileManager.default.fileExists(atPath: control.appendingPathComponent(phase).path) {
            try #require(promotion.isRunning && ContinuousClock.now < deadline, "Missing \(phase)")
            try await Task.sleep(for: .milliseconds(20))
        }
    }
    func signal(_ phase: String) throws {
        try Data().write(to: control.appendingPathComponent(phase), options: .withoutOverwriting)
    }

    for (offset, session) in sessions.enumerated() {
        let source = offset == 0
        let node = source ? "original" : "promoted"
        try await waitFor(source ? "accept-3" : "offline")
        try await lab.withDatabase(source ? .source : .replica) {
            let client = session.client
            let service = try AccountDeletionService(
                databases: testDatabases,
                gateway: client.gateway,
                vault: client.service.vault
            )
            let current = DeletionServiceFixture(user: client.user, service: service, gateway: client.gateway)
            let gate = DeletionAdmission(service: service, control: control, source: source)
            try await gate.serve(current, socket: node + ".sock") {
                try signal(node + "-ready")
                if !source {
                    let worker = AccountDeletionWorker(service: service)
                    for phase in ["offline", "witness-only", "receipts-only", "unverified"] {
                        try await waitFor(phase)
                        try await blockedWorker(worker, current)
                        try #require(await client.gateway.numberOfExchanges() == 0)
                        try signal("checked-" + phase)
                    }
                }
                try await waitFor(node + "-stop")
                try #require(await client.gateway.numberOfExchanges() == 1)
                try #require(await client.gateway.numberOfRevocations() == 0)
                try #require(try await current.userExists())
            }
        }
        try signal(source ? "observed-3" : "checked-4")
    }
    promotion.waitUntilExit()
    try #require(promotion.terminationStatus == 0)
}

/// Only the promoted lab host uses this budget. Each request occupies at most one database connection.
private actor BoundedDeletionAdmission: AsyncMiddleware {
    private let admission: DeletionAdmission
    private var probing = false
    private var checking = false
    private var mutating = false
    private var active = false
    private var waiting = false
    private var sequence = 0
    private var admissions = 0
    private var generation: String?
    private var epoch = UUID()
    private let checks = Environment.get("SL_TRAFFIC_READINESS") == "1"
    private let selective = Environment.get("SL_SELECTIVE_ADMISSION") == "1"

    init(admission: DeletionAdmission) {
        self.admission = admission
    }

    // Only the admission gate may classify a refusal, before the operation starts.
    private func capacityRefusal(_ reason: DeletionAdmission.Refusal) throws -> Response {
        let response = try admission.retryLater(reason)
        if selective, generation != nil {
            response.headers.replaceOrAdd(name: "X-Lab-Busy-Epoch", value: epoch.uuidString)
        }
        return response
    }

    private func readiness() async throws -> Response {
        // Read-only work may overlap a coverage check. A mutation invalidates the sample.
        guard !checking else { return try admission.retryLater(.checking) }
        guard !mutating else { return try admission.retryLater(.mutation) }
        guard selective || (!active && !waiting && !probing) else { return try admission.retryLater(.occupied) }
        checking = true
        defer { checking = false }
        let before = admissions
        let current: String
        switch try await admission.readyGeneration() {
        case .failure(let reason):
            return try admission.retryLater(reason)
        case .success(let value):
            current = value
        }
        guard before == admissions else { return try admission.retryLater(.overlap) }
        // Expose an opaque epoch only. A replacement sender must earn fresh successful probes.
        if current != generation {
            generation = current
            epoch = UUID()
        }
        return Response(status: .noContent, headers: ["X-Lab-Epoch": epoch.uuidString])
    }

    func respond(to request: Request, chainingTo next: any AsyncResponder) async throws -> Response {
        if checks && request.method == .GET {
            switch request.url.path {
            case "/lab-checkout" where selective && admission.measureReads:
                return try await ReadWait.probe(admission.service.databases)
            case "/hello":
                return Response(status: .ok, body: .init(string: "Hello, world!"))
            case "/ready":
                return try await readiness()
            default:
                break
            }
        }
        // Shopping shares the pool and coverage checks, but uses no deletion admission slot.
        if selective && request.url.path.hasPrefix("/v1/groups/") {
            return try await admission.respond(to: request, chainingTo: next)
        }
        // Session checks do not take the account lock. Never lend this slot to a private status query.
        if request.method == .POST && request.url.path == "/v1/account/deletion-session-status" {
            guard !probing, selective || !checking else { return try capacityRefusal(.session) }
            probing = true
            defer { probing = false }
            return try await admission.respond(to: request, chainingTo: next)
        }

        if let reason = try await acquire(request) { return try capacityRefusal(reason) }
        defer {
            active = false
            mutating = false
        }
        return try await admission.respond(to: request, chainingTo: next)
    }

    private func acquire(_ request: Request) async throws -> DeletionAdmission.Refusal? {
        guard !waiting else { return .queue }
        if active {
            // Only a private read may wait. Mutations never enter the queue.
            guard request.method == .POST && request.url.path == "/v1/account/deletions/status" else {
                return .occupied
            }
            let deadline = ContinuousClock.now + .seconds(1)
            waiting = true
            defer { waiting = false }
            sequence += 1
            let signal = admission.control.appendingPathComponent("queued-\(sequence)")
            try Data().write(to: signal, options: .withoutOverwriting)
            while active && ContinuousClock.now < deadline {
                try await Task.sleep(for: .milliseconds(10))
            }
            guard ContinuousClock.now < deadline else { return .timeout }
        }
        try Task.checkCancellation()
        mutating = request.method != .POST || request.url.path != "/v1/account/deletions/status"
        if !selective || mutating { admissions += 1 }
        active = true
        return nil
    }
}

private extension DeletionAdmission {
    func serve(
        _ client: DeletionServiceFixture,
        socket: String,
        run: () async throws -> Void
    ) async throws {
        let server = try await Application.make(.testing)
        do {
            server.middleware = Middlewares()
            server.middleware.use(APIErrorMiddleware())
            server.middleware.use(ClientContractMiddleware())
            if bounded {
                server.middleware.use(BoundedDeletionAdmission(admission: self))
            } else {
                server.middleware.use(self)
            }
            let routes = try AccountDeletionRoutes(service: service, authentication: client.authentication())
            try server.register(collection: routes)
            if bounded && Environment.get("SL_SELECTIVE_ADMISSION") == "1" {
                let auth = try client.authentication()
                let shopping = ShoppingRoutes(
                    databases: service.databases,
                    authentication: measureReads ? ReadWait(authentication: auth) : auth,
                    invitationOrigin: nil
                )
                try server.register(collection: shopping)
            }
            try await server.asyncBoot()
            try await $_application.withValue(server) {
                try await withLabHTTP(root: control, socket: socket, run: run)
            }
        } catch {
            try await server.asyncShutdown()
            throw error
        }
        try await server.asyncShutdown()
    }
}
