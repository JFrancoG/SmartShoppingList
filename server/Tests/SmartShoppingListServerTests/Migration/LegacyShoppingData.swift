@testable import SmartShoppingListServer
import FluentKit
import FluentSQL
import Foundation
import Testing
import Vapor
import VaporTesting

struct LegacyShoppingData {
    let baseline: MigrationBaseline
    let owner: ShoppingFixture.User
    let member: ShoppingFixture.User
    let outsider: ShoppingFixture.User
    let group = UUID()
    let store = UUID()
    let completed = UUID()
    let queued = UUID()

    static func seed(_ db: any Database, baseline: MigrationBaseline) async throws -> Self {
        try await db.transaction { transaction in
            try await $_database.withValue(transaction) {
                let fixture = try await Self(
                    baseline: baseline,
                    owner: ShoppingFixture.user(),
                    member: ShoppingFixture.user(),
                    outsider: ShoppingFixture.user()
                )
                try await fixture.insert(on: shoppingSQL(transaction))
                return fixture
            }
        }
    }

    private func insert(on sql: any SQLDatabase) async throws {
        switch baseline {
        case .production:
            try await insertProductionGroup(on: sql)
        case .preDeletion:
            try await insertPreDeletionGroup(on: sql)
        }
        try await sql.raw("""
            INSERT INTO items(id,group_id,store_id,name,quantity,status,version,created_by,purchased_by,purchased_at)
            VALUES (gen_random_uuid(),\(bind: group),\(bind: store),'Café','2','pending',3,
                    \(bind: member.id),NULL,NULL),
                (gen_random_uuid(),\(bind: group),\(bind: store),'Pan',NULL,'purchased',2,
                    \(bind: owner.id),\(bind: member.id),now())
            """).run()
        try await sql.raw("""
            INSERT INTO invitations(id,group_id,secret_hash,created_at,expires_at)
            VALUES (gen_random_uuid(),\(bind: group),'synthetic-invitation',now(),now()+interval '1 day')
            """).run()
        // Encode the historical request independently of the current service's idempotency implementation.
        try await sql.raw("""
            INSERT INTO mutation_receipts(user_id,operation_id,operation_type,group_id,fingerprint,status,body)
            VALUES (\(bind: owner.id),\(bind: completed),'createGroup',\(bind: group),
                encode(sha256(convert_to('{"group":null,"operation":"createGroup","payload":{"name":"Casa"}}',
                    'UTF8')), 'hex'),201,\(bind: historicalReply))
            """).run()
        guard baseline == .preDeletion else { return }
        // These are synthetic ledger labels on one private socket. No Apple gateway is configured.
        try await sql.raw("""
            INSERT INTO account_premium_access(user_id,verification_environment,premium_until,transition_allowed)
            VALUES (\(bind: owner.id),'Production',now()+interval '1 day',false),
                (\(bind: member.id),'Sandbox',now()+interval '1 day',false)
            """).run()
        try await sql.raw("""
            INSERT INTO app_store_subscriptions(environment,original_transaction_id,user_id,transaction_id,
                product_id,state,purchase_date,expires_at,auto_renew_enabled,revision,verified_at)
            VALUES ('Production','local-chain',\(bind: owner.id),'local-sale','local-product','subscribed',
                now(),now()+interval '1 day',true,now(),now())
            """).run()
        try await sql.raw("""
            INSERT INTO app_store_transactions(environment,transaction_id,user_id,original_transaction_id,verified_at)
            VALUES ('Production','local-sale',\(bind: owner.id),'local-chain',now())
            """).run()
    }

    private func insertProductionGroup(on sql: any SQLDatabase) async throws {
        try await sql.raw("""
            INSERT INTO groups(id,name,creator_user_id,created_at)
            VALUES (\(bind: group),'Casa',\(bind: owner.id),'2026-10-10T12:00:00Z')
            """).run()
        try await sql.raw("""
            UPDATE users SET group_id = \(bind: group) WHERE id IN (\(bind: owner.id), \(bind: member.id))
            """).run()
        try await sql.raw("""
            INSERT INTO stores(id,group_id,name,normalized_key)
            VALUES (\(bind: store),\(bind: group),'Mercado','mercado')
            """).run()
    }

    private func insertPreDeletionGroup(on sql: any SQLDatabase) async throws {
        try await sql.raw("""
            INSERT INTO groups(id,name,creator_user_id,administrator_user_id,created_at)
            VALUES (\(bind: group),'Casa',\(bind: owner.id),\(bind: owner.id),'2026-10-10T12:00:00Z')
            """).run()
        for user in [owner, member] {
            try await sql.raw("""
                INSERT INTO group_memberships(group_id,user_id) VALUES (\(bind: group),\(bind: user.id))
                """).run()
            try await sql.raw("""
                UPDATE users SET group_id = \(bind: group), free_group_id = \(bind: group) WHERE id = \(bind: user.id)
                """).run()
        }
        try await sql.raw("""
            INSERT INTO stores(id,group_id,name,normalized_key,archived_at) VALUES
                (\(bind: store),\(bind: group),'Mercado','mercado',NULL),
                (gen_random_uuid(),\(bind: group),'Antigua','antigua',now())
            """).run()
        try await sql.raw("""
            INSERT INTO group_administration_transfers(id,group_id,proposer_user_id,recipient_user_id,
                status,created_at,expires_at)
            VALUES (gen_random_uuid(),\(bind: group),\(bind: owner.id),\(bind: member.id),
                'pending',now(),now()+interval '1 day')
            """).run()
    }

    private var historicalReply: String {
        let admin = owner.id.uuidString.lowercased()
        if baseline == .production {
            // The original 201 in dde27b7 predates administrator and capability fields.
            return #"""
            {"createdAt":"2026-10-10T12:00:00.000Z","creatorUserId":"\#(admin)",
            "id":"\#(group.uuidString.lowercased())","name":"Casa"}
            """#.replacingOccurrences(of: "\n", with: "")
        }
        return #"""
        {"administratorUserId":"\#(admin)","capabilities":{"canUseShopping":true,"isFreeGroup":true},
        "createdAt":"2026-10-10T12:00:00.000Z","creatorUserId":"\#(admin)",
        "id":"\#(group.uuidString.lowercased())","name":"Casa"}
        """#.replacingOccurrences(of: "\n", with: "")
    }

    func checkMembershipMigration(_ sql: any SQLDatabase) async throws {
        try #require(try await sql.raw("""
            SELECT 1 FROM groups WHERE id = \(bind: group) AND administrator_user_id = \(bind: owner.id)
                AND closed_at IS NULL
                AND (SELECT count(*) FROM group_memberships) = 2
                AND (SELECT count(*) FROM group_memberships WHERE group_id = \(bind: group)
                    AND user_id IN (\(bind: owner.id), \(bind: member.id))) = 2
                AND NOT EXISTS (SELECT 1 FROM group_administration_transfers)
                AND NOT EXISTS (SELECT 1 FROM stores WHERE archived_at IS NOT NULL)
            """).first() != nil)
    }

    func checkUpgrade(_ app: Application, on sql: any SQLDatabase) async throws {
        try #require(try await sql.raw("""
            SELECT 1 FROM items WHERE name_author_user_id IS NOT NULL OR quantity_author_user_id IS NOT NULL
                OR name_redacted
            UNION ALL SELECT 1 FROM stores WHERE created_by IS NOT NULL OR name_redacted
            UNION ALL SELECT 1 FROM groups WHERE pending_administration
            UNION ALL SELECT 1 FROM users WHERE deleting_at IS NOT NULL
            UNION ALL SELECT 1 FROM app_store_subscriptions WHERE detached_at IS NOT NULL
            UNION ALL SELECT 1 FROM mutation_receipts WHERE result_removed
            UNION ALL SELECT 1 FROM account_deletion_jobs
            UNION ALL SELECT 1 FROM subscription_recovery_jobs
            """).first() == nil)
        if baseline == .production {
            try await checkMembershipMigration(sql)
            try #require(try await sql.raw("""
                SELECT 1 FROM account_premium_access
                UNION ALL SELECT 1 FROM app_store_subscriptions
                UNION ALL SELECT 1 FROM app_store_transactions
                UNION ALL SELECT 1 FROM users WHERE free_group_id IS NOT NULL OR free_group_changed_at IS NOT NULL
                """).first() == nil)
        }
        for contract in [nil, "0.5"] {
            let read = try await get(
                app,
                "/v1/me",
                as: owner,
                contract: contract
            )
            let write = try await create(
                app,
                operation: queued,
                as: outsider,
                contract: contract
            )
            for response in [read, write] {
                try #require(response.status == .upgradeRequired)
                #expect(try ShoppingFixture.object(response)["code"] == .string("client_update_required"))
            }
        }
        for user in [owner, member, outsider] {
            let response = try await get(app, "/v1/me", as: user)
            try #require(response.status == .ok)
            let capabilities = try MembershipFixture.capabilities(response)
            let hasPremium = baseline == .preDeletion && user.id == owner.id
            #expect(capabilities["premiumActive"] == .bool(hasPremium))
            if baseline == .production {
                let belongs = user.id != outsider.id
                #expect(capabilities["membershipCount"] == .integer(belongs ? 1 : 0))
                #expect(capabilities["freeGroupId"] == (belongs ? .string(group.uuidString.lowercased()) : .null))
            }
        }
        let base = "/v1/groups/\(group.uuidString.lowercased())"
        let path = base + "/stores/\(store.uuidString.lowercased())/items"
        let items = try await get(app, path, as: member)
        try #require(items.status == .ok)
        guard case .array(let products) = try ShoppingFixture.object(items)["items"],
              case .object(let product) = products.first else {
            Issue.record("The original pending item is missing")
            return
        }
        #expect(products.count == 1)
        #expect(product["name"] == .string("Café"))
        #expect(product["version"] == .integer(3))
        #expect(product["quantity"] == .string("2"))
        #expect(product["createdBy"] == .string(member.id.uuidString.lowercased()))
        #expect(try await get(app, path, as: outsider).status == .notFound)
        #expect(try await get(app, base + "/invitations", as: member).status == .forbidden)
        let invitations = try await get(app, base + "/invitations", as: owner)
        try #require(invitations.status == .ok)
        guard case .array(let entries) = try ShoppingFixture.object(invitations)["invitations"] else {
            Issue.record("The migrated administrator cannot see invitations")
            return
        }
        #expect(entries.count == 1)
        let replay = try await create(app, operation: completed, as: owner)
        try #require(replay.status == .created)
        #expect(replay.body.string == historicalReply)
    }

    func submitPendingOperation(_ app: Application, on sql: any SQLDatabase) async throws {
        // Only the simulated old client retains this request across the restart.
        let first = try await create(app, operation: queued, as: outsider)
        let retry = try await create(app, operation: queued, as: outsider)
        try #require(first.status == .created && retry.status == .created)
        #expect(first.body.string == retry.body.string)
        let rows = try await sql.raw("""
            SELECT id FROM groups WHERE creator_user_id = \(bind: outsider.id)
            """).all()
        try #require(rows.count == 1)
        let id = try rows[0].decode(column: "id", as: UUID.self)
        #expect(id != group)
        #expect(try ShoppingFixture.object(first)["id"] == .string(id.uuidString.lowercased()))
    }

    private func get(
        _ app: Application,
        _ path: String,
        as user: ShoppingFixture.User,
        contract: String? = "0.6"
    ) async throws -> TestingHTTPResponse {
        try await app.sendRequest(.GET, path, headers: headers(user, contract))
    }

    private func create(
        _ app: Application,
        operation: UUID,
        as user: ShoppingFixture.User,
        contract: String? = "0.6"
    ) async throws -> TestingHTTPResponse {
        var fields = headers(user, contract)
        fields.contentType = .json
        let body = #"{"operationId":"\#(operation.uuidString.lowercased())","name":"Casa"}"#
        return try await app.sendRequest(
            .POST,
            "/v1/groups",
            headers: fields,
            body: ByteBuffer(string: body)
        )
    }

    private func headers(_ user: ShoppingFixture.User, _ contract: String?) -> HTTPHeaders {
        var fields: HTTPHeaders = ["Authorization": "Bearer \(user.token)"]
        if let contract {
            fields.add(name: "X-SmartList-Contract", value: contract)
        }
        return fields
    }
}
