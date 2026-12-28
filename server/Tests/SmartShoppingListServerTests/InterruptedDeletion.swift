@testable import SmartShoppingListServer
import Foundation
import FluentPostgresDriver
import Testing
import Vapor

@Test("Interrupt a deletion during synchronous commit", .enabled(if: Environment.get("SL_INTERRUPTED_DELETION") == "1"))
func interruptedDeletion() async throws {
    let lab = try IntegratedLab()
    try await lab.withDatabase(.source, legacy: true) {}
    try await lab.withDatabase(.source) {
        let cancelled = try await PendingDeletion.make()
        let disconnected = try await PendingDeletion.make()
        let lost = try await PendingDeletion.make()
        try lab.step("interruption-start")
        try await cancelled.interrupt(lab, mode: .cancel)
        try await disconnected.interrupt(lab, mode: .disconnect)
        try await lost.interrupt(lab, mode: .loss)
    }
}

@Test("Recover an interrupted deletion on promotion", .enabled(if: Environment.get("SL_PENDING_HANDOFF") == "1"))
func pendingDeletionHandoff() async throws {
    let lab = try IntegratedLab()
    try await lab.withDatabase(.source, legacy: true) {}
    let (pending, survivor) = try await lab.withDatabase(.source) {
        let survivor = try await retentionControl()
        let first = try await PendingDeletion.make()
        let pending = try await PendingDeletion.make()
        try lab.step("pending-start")
        _ = try await first.client.service.accept(user: first.client.user.id, body: first.request.body())
        try lab.step("pending-first")
        try await first.finish()
        try await pending.interrupt(lab, mode: .loss, phase: "pending-loss")
        return (pending, survivor)
    }
    try lab.step("pending-promote")
    try lab.step("pending-reconnect")
    try await lab.withDatabase(.replica) {
        // Keep the original credentials and fake Apple ledger, but never reuse the dead pool.
        let resumed = try pending.onCurrentWriter()
        let control = try await DeletionServiceFixture.make(user: survivor)
        let request = try await control.prepare()
        try await blockedBeforeExchange(control, request)
        try await resumed.observe("accepted", confirmed: false)
        let worker = AccountDeletionWorker(service: resumed.client.service)
        try await blockedWorker(worker, resumed.client)
        try lab.step("pending-reconcile")
        try await resumed.finish()
        try #require(try await control.userExists())
        try lab.step("pending-final")
    }
}

@Test("Rotate WAL and deletion evidence", .enabled(if: Environment.get("SL_COORDINATED_RETENTION") == "1"))
func coordinatedRetention() async throws {
    let lab = try IntegratedLab()
    try await lab.withDatabase(.source, legacy: true) {}
    let promoting = Environment.get("SL_PROMOTION_DELETIONS") == "1"
    let http = Environment.get("SL_HTTP_DELETIONS") == "1"
    let (requests, sessions) = try await lab.withDatabase(.source) {
        _ = try await retentionControl()
        let first = try await PendingDeletion.make()
        let second = try await PendingDeletion.make()
        var concurrent = [PendingDeletion]()
        var sessions = [DeletionSessions]()
        if Environment.get("SL_LIVE_DELETIONS") == "1" {
            let sql = try shoppingSQL(database)
            try await sql.raw("CREATE TABLE rehearsal_future (position int PRIMARY KEY, id uuid UNIQUE NOT NULL)").run()
            for position in 3...4 {
                let pending = try await DeletionSessions.make()
                try await sql.raw("""
                    INSERT INTO rehearsal_future VALUES (\(bind: position), \(bind: pending.client.user.id))
                    """).run()
                if http {
                    sessions.append(pending)
                } else {
                    concurrent.append(try await pending.prepare())
                }
            }
        }
        try lab.step("coordinated-start")
        try await acceptedOnce(first.client, first.request)
        try lab.step("coordinated-confirm")
        try await first.finish()
        try lab.step("coordinated-terminal")
        let cleanup = AccountDeletionWorker(service: first.client.service)
        try #require(try await !cleanup.runNext())
        try lab.step("coordinated-replace")
        try await acceptedOnce(second.client, second.request)
        if concurrent.isEmpty || promoting {
            try lab.step("coordinated-seal")
        } else {
            try await acceptDuringRotation(lab, requests: concurrent)
        }
        try await second.observe("accepted", confirmed: true)
        try #require(try await second.client.userExists())
        return (concurrent, sessions)
    }
    if http {
        try await rehearseDeletionHTTP(lab, sessions: sessions)
    } else if promoting {
        try await acceptAcrossPromotion(lab, requests: requests)
    }
}

private func acceptAcrossPromotion(_ lab: IntegratedLab, requests: [PendingDeletion]) async throws {
    try #require(requests.count == 2)
    let promotion = try lab.launch("promote")
    defer {
        if promotion.isRunning {
            promotion.terminate()
        }
    }
    let control = lab.root.appendingPathComponent("control")
    func waitFor(_ phase: String) async throws {
        let signal = control.appendingPathComponent(phase)
        let deadline = ContinuousClock.now + .seconds(90)
        while !FileManager.default.fileExists(atPath: signal.path) {
            try #require(promotion.isRunning && ContinuousClock.now < deadline, "Missing \(phase)")
            try await Task.sleep(for: .milliseconds(20))
        }
    }
    func signal(_ phase: String) throws {
        try Data().write(to: control.appendingPathComponent(phase), options: .withoutOverwriting)
    }

    try await waitFor("accept-3")
    try await lab.withDatabase(.source) {
        let first = try requests[0].onCurrentWriter()
        try await acceptedOnce(first.client, first.request)
        try await first.observe("accepted", confirmed: false)
    }
    // Close the original pool before the physical writer disappears.
    try signal("observed-3")
    try await waitFor("offline")
    try await lab.withDatabase(.replica) {
        let first = try requests[0].onCurrentWriter()
        let next = try requests[1].onCurrentWriter()
        let worker = AccountDeletionWorker(service: next.client.service)
        for phase in ["offline", "witness-only", "receipts-only", "unverified"] {
            try await waitFor(phase)
            try await blockedBeforeExchange(next.client, next.request)
            try await blockedWorker(worker, next.client)
            // The private status query takes FOR UPDATE. With one subscriber its COMMIT waits for the other.
            if phase == "witness-only" || phase == "receipts-only" {
                try #require(try await first.visibleSession(first.otherToken) == nil)
            } else {
                try await first.observe("accepted", confirmed: false)
            }
            try signal("checked-" + phase)
        }
        try await waitFor("accept-4")
        try await first.observe("accepted", confirmed: true)
        try await acceptedOnce(next.client, next.request)
        try await next.observe("accepted", confirmed: false)
        try signal("observed-4")
        try await waitFor("confirmed-4")
        for pending in [first, next] {
            try await pending.verifyRetry()
            try #require(try await pending.client.userExists())
            try #require(await pending.client.gateway.numberOfExchanges() == 1)
            try #require(await pending.client.gateway.numberOfRevocations() == 0)
        }
    }
    try signal("checked-4")
    promotion.waitUntilExit()
    try #require(promotion.terminationStatus == 0)
}

private func acceptDuringRotation(_ lab: IntegratedLab, requests: [PendingDeletion]) async throws {
    let cleaner = try lab.launch("coordinated-seal")
    defer {
        if cleaner.isRunning {
            cleaner.terminate()
        }
    }
    let control = lab.root.appendingPathComponent("control")
    for (offset, pending) in requests.enumerated() {
        let position = offset + 3
        let signal = control.appendingPathComponent("accept-\(position)")
        let deadline = ContinuousClock.now + .seconds(90)
        while !FileManager.default.fileExists(atPath: signal.path) {
            try #require(cleaner.isRunning && ContinuousClock.now < deadline)
            try await Task.sleep(for: .milliseconds(20))
        }
        try await acceptedOnce(pending.client, pending.request)
        try await pending.observe("accepted", confirmed: false)
        try Data().write(to: control.appendingPathComponent("observed-\(position)"), options: .withoutOverwriting)
    }
    cleaner.waitUntilExit()
    try #require(cleaner.terminationStatus == 0)
    for pending in requests {
        try await pending.observe("accepted", confirmed: true)
        try #require(try await pending.client.userExists())
    }
}

@Test("Retire only covered deletion evidence", .enabled(if: Environment.get("SL_EVIDENCE_RETENTION") == "1"))
func deletionEvidenceRetention() async throws {
    let lab = try IntegratedLab()
    try await lab.withDatabase(.source, legacy: true) {}
    try await lab.withDatabase(.source) {
        let survivor = try await retentionControl()
        let first = try await PendingDeletion.make()
        let second = try await PendingDeletion.make()
        let third = try await PendingDeletion.make()
        try lab.step("retention-start")
        try await acceptedOnce(first.client, first.request)
        try lab.step("retention-first")
        try await first.finish()
        try lab.step("retention-terminal")
        let cleanup = AccountDeletionWorker(service: first.client.service)
        try #require(try await !cleanup.runNext())
        try lab.step("retention-backup")
        try await acceptedOnce(second.client, second.request)
        try lab.step("retention-interrupt")
        let worker = AccountDeletionWorker(service: second.client.service)
        try await blockedWorker(worker, second.client)
        try await blockedBeforeExchange(third.client, third.request)
        try lab.step("retention-resume")
        if Environment.get("SL_RETAINED_LOSS") != nil {
            for phase in ["retained-outage", "retained-rebuild"] {
                try lab.step(phase)
                try await blockedWorker(worker, second.client)
                try await blockedBeforeExchange(third.client, third.request)
            }
            try lab.step("retained-admit")
        }
        try await second.finish()
        try await acceptedOnce(third.client, third.request)
        try lab.step("retention-final")
        try await third.observe("accepted", confirmed: true)
        try #require(try await third.client.userExists())
        let sql = try shoppingSQL(database)
        let retained = try await sql.raw("SELECT 1 FROM users WHERE id = \(bind: survivor.id)").first()
        try #require(retained != nil)
    }
}

private func retentionControl() async throws -> ShoppingFixture.User {
    let survivor = try await ShoppingFixture.user()
    let group = try await ShoppingFixture.group(survivor)
    _ = try await StoreQuotaFixture.add(
        survivor,
        group: group,
        store: "Test",
        count: 3
    )
    let sql = try shoppingSQL(database)
    try await sql.raw("""
        CREATE TABLE rehearsal_control AS SELECT id FROM users WHERE id = \(bind: survivor.id)
        """).run()
    return survivor
}

struct DeletionSessions {
    let client: DeletionServiceFixture
    let otherToken: String

    static func make() async throws -> Self {
        let client = try await DeletionServiceFixture.make()
        _ = try await ShoppingFixture.group(client.user)
        let token = IdentitySecrets.generate()
        let sql = try shoppingSQL(database)
        try await sql.raw("""
            INSERT INTO app_sessions(id,user_id,apple_grant_id,token_hash,created_at,expires_at)
            SELECT \(bind: UUID()), user_id, apple_grant_id, \(bind: IdentitySecrets.hash(token)),
                   created_at, expires_at
            FROM app_sessions WHERE user_id = \(bind: client.user.id)
            """).run()
        try #require(try await !client.service.deletionAcceptedForSession(token))
        return Self(client: client, otherToken: token)
    }

    fileprivate func prepare() async throws -> PendingDeletion {
        try await PendingDeletion(client: client, request: client.prepare(), otherToken: otherToken)
    }
}

private struct PendingDeletion {
    let client: DeletionServiceFixture
    let request: DeletionServiceFixture.Preparation
    let otherToken: String

    static func make() async throws -> Self {
        try await DeletionSessions.make().prepare()
    }

    func onCurrentWriter() throws -> Self {
        let service = try AccountDeletionService(
            databases: testDatabases,
            gateway: client.gateway,
            vault: client.service.vault
        )
        let resumed = DeletionServiceFixture(user: client.user, service: service, gateway: client.gateway)
        return Self(client: resumed, request: request, otherToken: otherToken)
    }

    enum Fault: String {
        case cancel, disconnect, loss
    }

    func interrupt(_ lab: IntegratedLab, mode: Fault, phase: String? = nil) async throws {
        let blocker = try lab.launch(phase ?? "interruption-" + mode.rawValue)
        defer {
            if blocker.isRunning {
                blocker.terminate()
            }
        }
        let control = lab.root.appendingPathComponent("control")
        let deadline = ContinuousClock.now + .seconds(30)
        while !FileManager.default.fileExists(atPath: control.appendingPathComponent(mode.rawValue).path) {
            try #require(blocker.isRunning && ContinuousClock.now < deadline)
            try await Task.sleep(for: .milliseconds(20))
        }
        do {
            let response = try await client.service.accept(user: client.user.id, body: request.body())
            try #require(mode == .cancel)
            try #require(try await visibleStatus(response, expected: "accepted") == nil)
        } catch is PSQLError {
            try #require(mode != .cancel)
        }
        try #require(await client.gateway.numberOfExchanges() == 1)
        if mode != .loss {
            let lookup = control.appendingPathComponent(mode.rawValue + "-lookup")
            try Data().write(to: lookup, options: .withoutOverwriting)
            try await checkPending()
            let checked = control.appendingPathComponent(mode.rawValue + "-checked")
            try Data().write(to: checked, options: .withoutOverwriting)
        }
        blocker.waitUntilExit()
        try #require(blocker.terminationStatus == 0)
        if mode != .loss {
            try await finish()
        }
    }

    // Lab-only delivery policy. Never turn uncertainty into a negative deletion signal.
    func visibleStatus(_ response: APIJSON, expected: String) async throws -> String? {
        let fields = try DeletionServiceFixture.fields(response)
        try #require(fields["operationId"]?.string == request.operation.uuidString.lowercased())
        let state = try #require(fields["status"]?.string)
        try #require(state == expected)
        let sql = try shoppingSQL(database)
        let confirmation = try await sql.raw("""
            SELECT 1 FROM local_history.confirmed_jobs WHERE job = \(bind: request.operation)
            """).first()
        return confirmation == nil ? nil : state
    }

    // A second device only knows its own token. It has no operation ID or private status secret.
    func visibleSession(_ token: String) async throws -> Bool? {
        let signal = try await client.service.deletionAcceptedForSession(token)
        try #require(signal)
        let sql = try shoppingSQL(database)
        let confirmation = try await sql.raw("""
            SELECT 1 FROM local_history.confirmed_jobs WHERE \(bind: IdentitySecrets.hash(token)) = ANY(sessions)
            """).first()
        return confirmation == nil ? nil : signal
    }

    func observe(_ expected: String, confirmed: Bool) async throws {
        let response = try await client.service.status(operation: request.operation, secret: request.secret)
        let status = try await visibleStatus(response, expected: expected)
        let session = try await visibleSession(otherToken)
        try #require(status == (confirmed ? expected : nil))
        try #require(session == (confirmed ? true : nil))
    }

    func checkPending() async throws {
        try await observe("accepted", confirmed: false)
        let worker = AccountDeletionWorker(service: client.service)
        do {
            _ = try await worker.runNext()
            throw APIProblem.invalidRequest
        } catch let error as PSQLError {
            try #require(error.serverInfo?[.sqlState] == "P5403")
        }
        try #require(try await client.userExists())
        try #require(await client.gateway.numberOfRevocations() == 0)
    }

    func verifyRetry() async throws {
        try await observe("accepted", confirmed: true)
        do {
            _ = try await client.service.accept(user: client.user.id, body: request.body())
            throw APIProblem.invalidRequest
        } catch let error as APIProblem {
            try #require(error.code == "invalid_session")
        }
    }

    func finish() async throws {
        try await verifyRetry()
        let worker = AccountDeletionWorker(service: client.service)
        try #require(try await worker.runNext())
        try #require(try await !worker.runNext())
        try await observe("completed", confirmed: true)
        try #require(try await !client.userExists())
        try #require(await client.gateway.numberOfExchanges() == 1)
        try #require(await client.gateway.numberOfRevocations() == 2)
        try #require(await client.gateway.revokedTokens() == Set(["existing-refresh", "reauthenticated-refresh"]))
    }
}
