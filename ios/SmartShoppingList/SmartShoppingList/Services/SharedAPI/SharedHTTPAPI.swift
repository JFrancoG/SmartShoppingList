import Foundation
import OSLog

/// Diagnostics use fixed templates, never request URLs, queries, credentials or resource identifiers.
struct SharedHTTPDiagnosticContext {
    let method: String
    let route: String

    init(method: String, path: String) {
        self.method = ["GET", "POST", "PATCH", "DELETE"].contains(method) ? method : "OTHER"
        let segments = path.split(separator: "/", omittingEmptySubsequences: false)
        route = Self.routes.first { template in
            let expected = template.split(separator: "/", omittingEmptySubsequences: false)
            return expected.count == segments.count && zip(expected, segments).allSatisfy { expected, actual in
                expected.hasPrefix(":") || expected == actual
            }
        } ?? "<unrecognized>"
    }

    private static let routes = [
        "v1/auth/challenges",
        "v1/auth/apple",
        "v1/me",
        "v1/groups",
        "v1/account/free-group",
        "v1/account/deletion-preview",
        "v1/account/deletion-session-status",
        "v1/account/deletion-challenges",
        "v1/account/deletions",
        "v1/account/deletions/status",
        "v1/account/deletions/cancel",
        "v1/groups/:group/administration-claim",
        "v1/account/subscription",
        "v1/account/subscription/transactions",
        "v1/account/subscription/recovery-challenges",
        "v1/account/subscription/recovery",
        "v1/session",
        "v1/groups/:group/stores",
        "v1/groups/:group/capacity",
        "v1/groups/:group/stores/:store/archive",
        "v1/groups/:group/stores/:store/restore",
        "v1/groups/:group/members",
        "v1/groups/:group/administration",
        "v1/groups/:group/administration-transfers",
        "v1/groups/:group/administration-transfers/:transfer/accept",
        "v1/groups/:group/administration-transfers/:transfer/reject",
        "v1/groups/:group/administration-transfers/:transfer/withdraw",
        "v1/groups/:group/departure",
        "v1/groups/:group/invitations",
        "v1/groups/:group/invitations/:invitation",
        "v1/invitations/:invitation/preview",
        "v1/invitations/:invitation/accept",
        "v1/groups/:group/item-batches",
        "v1/groups/:group/items/:item",
        "v1/groups/:group/items/:item/cancellation",
        "v1/groups/:group/purchases",
        "v1/groups/:group/stores/:store/items"
    ]
}

protocol SharedHTTPTransport: Sendable {
    func response(to request: URLRequest) async throws -> (Data, HTTPURLResponse)
}

actor URLSessionSharedTransport: SharedHTTPTransport {
    private let session: URLSession

    init() {
        let configuration = URLSessionConfiguration.ephemeral
        configuration.httpShouldSetCookies = false
        configuration.urlCache = nil
        configuration.urlCredentialStorage = nil
        configuration.timeoutIntervalForRequest = 30
        configuration.timeoutIntervalForResource = 60
        session = URLSession(configuration: configuration)
    }

    deinit {
        session.invalidateAndCancel()
    }

    func response(to request: URLRequest) async throws -> (Data, HTTPURLResponse) {
        let result = try await session.data(for: request, delegate: RejectSharedAPIRedirects())
        guard let response = result.1 as? HTTPURLResponse else { throw SharedAPIError.invalidResponse }
        return (result.0, response)
    }
}

/// Neither bearer credentials nor one-use Apple credentials may follow a redirect.
final class RejectSharedAPIRedirects: NSObject, URLSessionTaskDelegate {
    func urlSession(
        _ session: URLSession,
        task: URLSessionTask,
        willPerformHTTPRedirection response: HTTPURLResponse,
        newRequest request: URLRequest,
        completionHandler: @escaping @Sendable (URLRequest?) -> Void
    ) {
        // Swift 6.4 crashes generating the async delegate's Objective-C thunk (Xcode 27A266a).
        // Keep this stateless SDK callback behind URLSession's async data API, without concurrency escapes.
        completionHandler(nil)
    }
}

actor SharedHTTPAPI: SharedShoppingAPI, SharedAccountDeletionAPI, SharedSubscriptionRecoveryAPI {
    private static let logger = Logger(subsystem: "com.plusprojects.SmartShoppingList", category: "SharedHTTP")
    private let configuration: SharedAPIConfiguration
    private let transport: any SharedHTTPTransport

    init(configuration: SharedAPIConfiguration, transport: any SharedHTTPTransport = URLSessionSharedTransport()) {
        self.configuration = configuration
        self.transport = transport
    }

    func deletionSessionStatus(token: String) async throws -> Bool {
        struct Result: Decodable { let deletionAccepted: Bool }
        let result: Result = try await send(
            path: "v1/account/deletion-session-status",
            method: "POST",
            body: EmptySharedRequest(),
            token: token,
            status: 200
        )
        return result.deletionAccepted
    }

    func deletionPreview(token: String) async throws -> SharedDeletionPreview {
        let preview: SharedDeletionPreview = try await get(path: "v1/account/deletion-preview", token: token)
        guard !preview.revision.isEmpty, preview.ownContentCount >= 0, preview.legacyContentCount >= 0,
              preview.groups.allSatisfy({ $0.memberCount >= 0 }),
              Set(preview.groups.map(\.id)).count == preview.groups.count else {
            throw SharedAPIError.invalidResponse
        }
        return preview
    }

    func deletionChallenge(_ request: SharedDeletionPreparation, token: String) async throws -> SharedChallenge {
        let challenge: SharedChallenge = try await send(
            path: "v1/account/deletion-challenges",
            method: "POST",
            body: request,
            token: token,
            status: 201
        )
        guard SharedAPIConfiguration.isCanonicalSecret(challenge.nonce) else { throw SharedAPIError.invalidResponse }
        return challenge
    }

    func deleteAccount(_ request: SharedDeletionRequest, token: String) async throws -> SharedDeletionStatus {
        let result: SharedDeletionStatus = try await send(
            path: "v1/account/deletions",
            method: "POST",
            body: request,
            token: token,
            status: 202
        )
        guard result.operationId == request.operationId, result.status.wasAccepted else {
            throw SharedAPIError.invalidResponse
        }
        return result
    }

    func deletionStatus(_ receipt: SharedDeletionReceipt) async throws -> SharedDeletionStatus {
        try await deletionReceiptResult(receipt, action: "status")
    }

    func cancelDeletion(_ receipt: SharedDeletionReceipt) async throws -> SharedDeletionStatus {
        try await deletionReceiptResult(receipt, action: "cancel")
    }

    private func deletionReceiptResult(_ receipt: SharedDeletionReceipt, action: String) async throws -> SharedDeletionStatus {
        let result: SharedDeletionStatus = try await send(
            path: "v1/account/deletions/" + action,
            method: "POST",
            body: receipt,
            token: nil,
            status: 200
        )
        guard result.operationId == receipt.operationId else { throw SharedAPIError.invalidResponse }
        return result
    }

    func claimAdministration(
        _ request: ResolveGroupTransferRequest,
        groupID: UUID,
        token: String
    ) async throws -> SharedGroup {
        let result: SharedGroup = try await send(
            path: "v1/groups/\(id(groupID))/administration-claim",
            method: "POST",
            body: request,
            token: token,
            status: 200
        )
        guard result.id == groupID, result.administratorUserId != nil, !result.isPendingAdministration else {
            throw SharedAPIError.invalidResponse
        }
        return result
    }

    func createChallenge() async throws -> SharedChallenge {
        let challenge: SharedChallenge = try await send(
            path: "v1/auth/challenges",
            method: "POST",
            body: EmptySharedRequest(),
            token: nil,
            status: 201
        )
        guard SharedAPIConfiguration.isCanonicalSecret(challenge.nonce) else { throw SharedAPIError.invalidResponse }
        return challenge
    }

    func loginWithApple(_ request: AppleLoginRequest) async throws -> SharedSession {
        let session: SharedSession = try await send(
            path: "v1/auth/apple",
            method: "POST",
            body: request,
            token: nil,
            status: 200
        )
        guard session.tokenType == "Bearer", SharedAPIConfiguration.isCanonicalSecret(session.accessToken) else {
            throw SharedAPIError.invalidResponse
        }
        return session
    }

    func currentUser(token: String) async throws -> SharedUser {
        try await get(path: "v1/me", token: token)
    }

    func groups(token: String) async throws -> [SharedGroup] {
        let groups = try await pages(GroupPage.self, path: "v1/groups", token: token)
        guard groups.allSatisfy({ $0.capabilities != nil }) else { throw SharedAPIError.invalidResponse }
        return groups
    }

    func selectFreeGroup(_ request: SelectFreeGroupRequest, token: String) async throws -> SharedAccountCapabilities {
        let result: SharedAccountCapabilities = try await send(
            path: "v1/account/free-group",
            method: "POST",
            body: request,
            token: token,
            status: 200
        )
        guard result.membershipAccess?.freeGroupId == request.groupId else { throw SharedAPIError.invalidResponse }
        return result
    }

    func subscriptionRecoveryChallenge(
        _ request: SharedRecoveryChallengeRequest,
        token: String
    ) async throws -> SharedRecoveryChallenge {
        try await send(path: "v1/account/subscription/recovery-challenges", method: "POST", body: request, token: token, status: 201)
    }

    func recoverSubscription(
        _ request: SharedRecoveryRequest,
        token: String
    ) async throws -> SharedSubscriptionAcknowledgement {
        try await send(path: "v1/account/subscription/recovery", method: "POST", body: request, token: token, status: 200)
    }

    func subscription(token: String) async throws -> SharedSubscriptionStatus {
        try await get(path: "v1/account/subscription", token: token)
    }

    func verifySubscription(
        _ request: VerifySharedSubscriptionRequest,
        token: String
    ) async throws -> SharedSubscriptionAcknowledgement {
        try await send(
            path: "v1/account/subscription/transactions",
            method: "POST",
            body: request,
            token: token,
            status: 200
        )
    }

    func logout(token: String) async throws {
        _ = try await exchange(
            path: "v1/session",
            method: "DELETE",
            body: nil,
            token: token,
            status: 204
        )
    }

    func createGroup(_ request: CreateGroupRequest, token: String) async throws -> SharedGroup {
        try await send(
            path: "v1/groups",
            method: "POST",
            body: request,
            token: token,
            status: 201
        )
    }

    func stores(groupID: UUID, token: String) async throws -> [SharedStore] {
        let stores = try await pages(StorePage.self, path: "v1/groups/\(id(groupID))/stores", token: token)
        guard stores.allSatisfy({ $0.groupId == groupID && $0.archivedAt == nil }) else {
            throw SharedAPIError.invalidResponse
        }
        return stores
    }

    func archivedStores(groupID: UUID, token: String) async throws -> [SharedStore] {
        let stores = try await pages(
            StorePage.self,
            path: "v1/groups/\(id(groupID))/stores",
            token: token,
            filters: [URLQueryItem(name: "state", value: "archived")]
        )
        guard stores.allSatisfy({ $0.groupId == groupID && $0.state != nil && $0.archivedAt != nil }) else {
            throw SharedAPIError.invalidResponse
        }
        return stores
    }

    func groupCapacity(groupID: UUID, token: String) async throws -> SharedGroupCapacity {
        let capacity: SharedGroupCapacity = try await get(path: "v1/groups/\(id(groupID))/capacity", token: token)
        guard capacity.groupId == groupID else { throw SharedAPIError.invalidResponse }
        return capacity
    }

    func changeStoreState(
        _ request: ChangeStoreStateRequest,
        groupID: UUID,
        storeID: UUID,
        action: SharedStoreAction,
        token: String
    ) async throws -> SharedStore {
        let store: SharedStore = try await send(
            path: "v1/groups/\(id(groupID))/stores/\(id(storeID))/\(action.rawValue)",
            method: "POST",
            body: request,
            token: token,
            status: 200
        )
        guard store.id == storeID, store.groupId == groupID, store.state != nil,
              (store.archivedAt != nil) == (action == .archive) else {
            throw SharedAPIError.invalidResponse
        }
        return store
    }

    func groupMembers(groupID: UUID, token: String) async throws -> [SharedGroupMember] {
        try await pages(GroupMemberPage.self, path: "v1/groups/\(id(groupID))/members", token: token)
    }

    func groupAdministration(groupID: UUID, token: String) async throws -> SharedGroupAdministration {
        let result: SharedGroupAdministration = try await get(
            path: "v1/groups/\(id(groupID))/administration",
            token: token
        )
        let administratorID = result.group.administratorUserId
        guard result.group.id == groupID,
              administratorID != nil || result.group.isPendingAdministration,
              !result.group.isPendingAdministration || (administratorID == nil && result.pendingTransfer == nil
                  && !result.capabilities.canManageInvitations && !result.capabilities.canProposeTransfer),
              result.memberCount > 0, result.capabilities.capacityOwnerUserId == administratorID,
              result.capabilities.limits.groupsPerAccount.maximum.map({ $0 >= 0 }) ?? true,
              result.capabilities.limits.storesPerGroup.maximum.map({ $0 >= 0 }) ?? true,
              result.capabilities.limits.pendingItemsPerStore.maximum.map({ $0 >= 0 }) ?? true else {
            throw SharedAPIError.invalidResponse
        }
        if let transfer = result.pendingTransfer {
            guard transfer.groupId == groupID, transfer.proposerUserId == administratorID,
                  transfer.proposerUserId != transfer.recipientUserId,
                  transfer.status == .pending, transfer.resolvedAt == nil,
                  transfer.expiresAt > transfer.createdAt else {
                throw SharedAPIError.invalidResponse
            }
        }
        return result
    }

    func proposeTransfer(
        _ request: ProposeGroupTransferRequest,
        groupID: UUID,
        token: String
    ) async throws -> SharedGroupTransferResult {
        let result: SharedGroupTransferResult = try await send(
            path: "v1/groups/\(id(groupID))/administration-transfers",
            method: "POST",
            body: request,
            token: token,
            status: 201
        )
        guard validTransferResult(result, groupID: groupID), result.transfer.status == .pending,
              result.transfer.recipientUserId == request.recipientUserId,
              result.group.administratorUserId == result.transfer.proposerUserId else {
            throw SharedAPIError.invalidResponse
        }
        return result
    }

    func resolveTransfer(
        _ request: ResolveGroupTransferRequest,
        groupID: UUID,
        transferID: UUID,
        action: SharedGroupTransferAction,
        token: String
    ) async throws -> SharedGroupTransferResult {
        let result: SharedGroupTransferResult = try await send(
            path: "v1/groups/\(id(groupID))/administration-transfers/\(id(transferID))/\(action.rawValue)",
            method: "POST",
            body: request,
            token: token,
            status: 200
        )
        let expectedStatus: SharedGroupTransferStatus = switch action {
        case .accept: .accepted
        case .reject: .rejected
        case .withdraw: .withdrawn
        }
        guard validTransferResult(result, groupID: groupID), result.transfer.id == transferID,
              result.transfer.status == expectedStatus,
              result.group.administratorUserId == (action == .accept
                ? result.transfer.recipientUserId : result.transfer.proposerUserId) else {
            throw SharedAPIError.invalidResponse
        }
        return result
    }

    func leaveGroup(_ request: LeaveGroupRequest, groupID: UUID, token: String) async throws -> SharedGroupDeparture {
        let result: SharedGroupDeparture = try await send(
            path: "v1/groups/\(id(groupID))/departure",
            method: "POST",
            body: request,
            token: token,
            status: 200
        )
        guard result.groupId == groupID, !result.groupClosed || request.confirmClosure else {
            throw SharedAPIError.invalidResponse
        }
        return result
    }

    private func validTransferResult(_ result: SharedGroupTransferResult, groupID: UUID) -> Bool {
        let transfer = result.transfer
        return result.group.id == groupID && transfer.groupId == groupID
            && result.group.administratorUserId != nil && transfer.proposerUserId != transfer.recipientUserId
            && transfer.expiresAt > transfer.createdAt
            && ((transfer.status == .pending && transfer.resolvedAt == nil)
                || (transfer.status != .pending && transfer.resolvedAt.map { $0 >= transfer.createdAt } == true))
    }

    func createInvitation(groupID: UUID, token: String) async throws -> CreatedInvitation {
        let created: CreatedInvitation = try await send(
            path: "v1/groups/\(id(groupID))/invitations",
            method: "POST",
            body: EmptySharedRequest(),
            token: token,
            status: 201
        )
        let link = try configuration.invitation(from: created.url)
        guard link.id == created.invitation.id, created.invitation.groupId == groupID else {
            throw SharedAPIError.invalidResponse
        }
        return created
    }

    func invitations(groupID: UUID, token: String) async throws -> [SharedInvitation] {
        let invitations = try await pages(
            InvitationPage.self,
            path: "v1/groups/\(id(groupID))/invitations",
            token: token
        )
        guard invitations.allSatisfy({ $0.groupId == groupID }) else { throw SharedAPIError.invalidResponse }
        return invitations
    }

    func revokeInvitation(groupID: UUID, invitationID: UUID, token: String) async throws {
        _ = try await exchange(
            path: "v1/groups/\(id(groupID))/invitations/\(id(invitationID))",
            method: "DELETE",
            body: nil,
            token: token,
            status: 204
        )
    }

    func previewInvitation(_ invitation: PendingInvitation, token: String) async throws -> InvitationPreview {
        try await send(
            path: "v1/invitations/\(id(invitation.id))/preview",
            method: "POST",
            body: InvitationSecret(token: invitation.token),
            token: token,
            status: 200
        )
    }

    func acceptInvitation(_ invitation: PendingInvitation, token: String) async throws -> SharedGroup {
        try await send(
            path: "v1/invitations/\(id(invitation.id))/accept",
            method: "POST",
            body: InvitationSecret(token: invitation.token),
            token: token,
            status: 200
        )
    }

    func addItems(_ request: AddItemsRequest, groupID: UUID, token: String) async throws -> [SharedItem] {
        let response: AddedItemList = try await send(
            path: "v1/groups/\(id(groupID))/item-batches",
            method: "POST",
            body: request,
            token: token,
            status: 201
        )
        guard response.items.count == request.items.count,
              Set(response.items.map(\.id)).count == response.items.count,
              response.items.allSatisfy({ $0.groupId == groupID && Self.isPending($0) }) else {
            throw SharedAPIError.invalidResponse
        }
        return response.items
    }

    func changeItem(_ request: SharedItemChangeRequest, item: SharedItem, token: String) async throws -> SharedItem {
        let editing = request.replacement != nil
        let result: SharedItem = try await send(
            path: "v1/groups/\(id(item.groupId))/items/\(id(item.id))" + (editing ? "" : "/cancellation"),
            method: editing ? "PATCH" : "POST",
            body: request,
            token: token,
            status: 200
        )
        guard result.id == item.id, result.groupId == item.groupId,
              request.expectedVersion < 9_007_199_254_740_991,
              result.version == request.expectedVersion + 1,
              result.createdBy == item.createdBy, result.createdAt == item.createdAt,
              result.purchasedBy == nil, result.purchasedAt == nil,
              result.status == (editing ? "pending" : "cancelled") else {
            throw SharedAPIError.invalidResponse
        }
        if let replacement = request.replacement {
            guard result.name == replacement.name, result.quantity == replacement.quantity else {
                throw SharedAPIError.invalidResponse
            }
            if case .existing(let store) = replacement.store, result.storeId != store {
                throw SharedAPIError.invalidResponse
            }
        } else {
            guard result.name == item.name, result.quantity == item.quantity, result.storeId == item.storeId else {
                throw SharedAPIError.invalidResponse
            }
        }
        return result
    }

    func finalizePurchase(
        _ request: FinalizePurchaseRequest,
        groupID: UUID,
        token: String
    ) async throws -> PurchaseResult {
        guard (1...50).contains(request.items.count),
              Set(request.items.map(\.id)).count == request.items.count else { throw SharedAPIError.invalidResponse }
        let response: PurchaseResult = try await send(
            path: "v1/groups/\(id(groupID))/purchases",
            method: "POST",
            body: request,
            token: token,
            status: 200,
            purchaseContext: PurchaseConflictContext(groupID: groupID, request: request)
        )
        let versions = Dictionary(uniqueKeysWithValues: request.items.map { ($0.id, $0.expectedVersion) })
        guard response.items.count == request.items.count,
              Set(response.items.map(\.id)) == Set(versions.keys),
              response.items.allSatisfy({ item in
                  guard let version = versions[item.id], version < 9_007_199_254_740_991 else { return false }
                  return item.groupId == groupID && item.storeId == request.storeId && item.status == "purchased"
                      && item.version == version + 1 && item.purchasedBy != nil
                      && item.purchasedAt == response.confirmedAt
              }) else { throw SharedAPIError.invalidResponse }
        return response
    }

    func pendingItems(groupID: UUID, storeID: UUID, token: String) async throws -> [SharedItem] {
        let items = try await pages(
            PendingItemPage.self,
            path: "v1/groups/\(id(groupID))/stores/\(id(storeID))/items",
            token: token
        )
        guard items.allSatisfy({ $0.groupId == groupID && $0.storeId == storeID && Self.isPending($0) }) else {
            throw SharedAPIError.invalidResponse
        }
        return items
    }

    private func pages<Page: SharedAPIPage>(
        _ type: Page.Type,
        path: String,
        token: String,
        filters: [URLQueryItem] = []
    ) async throws -> [Page.Element] {
        var result: [Page.Element] = []
        var indices: [UUID: Int] = [:]
        var seenCursors: Set<String> = []
        var cursor: String?
        repeat {
            try Task.checkCancellation()
            var query = filters + [URLQueryItem(name: "limit", value: "100")]
            if let cursor {
                guard !cursor.isEmpty, cursor.utf8.count <= 512, seenCursors.insert(cursor).inserted,
                      seenCursors.count < 100 else {
                    throw SharedAPIError.invalidResponse
                }
                query.append(URLQueryItem(name: "cursor", value: cursor))
            }
            let page: Page = try await get(path: path, token: token, query: query)
            guard page.entries.count <= 100 else { throw SharedAPIError.invalidResponse }
            for entry in page.entries {
                if let index = indices[entry.id] {
                    if Page.version(of: entry) >= Page.version(of: result[index]) {
                        result[index] = entry
                    }
                } else {
                    indices[entry.id] = result.count
                    result.append(entry)
                }
            }
            cursor = page.nextCursor
        } while cursor != nil
        return result
    }

    private func get<Response: Decodable & Sendable>(
        path: String,
        token: String,
        query: [URLQueryItem] = []
    ) async throws -> Response {
        let data = try await exchange(
            path: path,
            method: "GET",
            body: nil,
            token: token,
            status: 200,
            query: query
        )
        return try decode(Response.self, from: data, diagnostic: SharedHTTPDiagnosticContext(method: "GET", path: path))
    }

    private func send<Body: Encodable & Sendable, Response: Decodable & Sendable>(
        path: String,
        method: String,
        body: Body,
        token: String?,
        status: Int,
        purchaseContext: PurchaseConflictContext? = nil
    ) async throws -> Response {
        let encoder = JSONEncoder()
        encoder.outputFormatting = [.sortedKeys, .withoutEscapingSlashes]
        let encoded = try encoder.encode(body)
        guard encoded.count <= 128 * 1_024 else { throw SharedAPIError.requestTooLarge }
        let data = try await exchange(
            path: path,
            method: method,
            body: encoded,
            token: token,
            status: status,
            purchaseContext: purchaseContext
        )
        return try decode(
            Response.self,
            from: data,
            diagnostic: SharedHTTPDiagnosticContext(method: method, path: path)
        )
    }

    private func exchange(
        path: String,
        method: String,
        body: Data?,
        token: String?,
        status: Int,
        query: [URLQueryItem] = [],
        purchaseContext: PurchaseConflictContext? = nil
    ) async throws -> Data {
        try Task.checkCancellation()
        let endpoint = configuration.baseURL.appending(path: path)
        guard var components = URLComponents(url: endpoint, resolvingAgainstBaseURL: false) else {
            throw SharedAPIError.configuration
        }
        components.queryItems = query.isEmpty ? nil : query
        guard let url = components.url else { throw SharedAPIError.configuration }
        var request = URLRequest(url: url, cachePolicy: .reloadIgnoringLocalCacheData)
        request.httpMethod = method
        request.httpBody = body
        request.setValue("application/json", forHTTPHeaderField: "Accept")
        request.setValue("0.6", forHTTPHeaderField: "X-SmartList-Contract")
        if body != nil {
            request.setValue("application/json; charset=utf-8", forHTTPHeaderField: "Content-Type")
        }
        if let token {
            guard SharedAPIConfiguration.isCanonicalSecret(token) else {
                throw SharedAPIError.server(
                    status: 401,
                    code: "invalid_session",
                    requestID: nil,
                    retryAfter: nil
                )
            }
            request.setValue("Bearer \(token)", forHTTPHeaderField: "Authorization")
        }
        let data: Data
        let response: HTTPURLResponse
        let diagnostic = SharedHTTPDiagnosticContext(method: method, path: path)
        do {
            (data, response) = try await transport.response(to: request)
        } catch is CancellationError {
            Self.logger.info("method=\(diagnostic.method, privacy: .public) route=\(diagnostic.route, privacy: .public) stage=transport result=cancelled")
            throw CancellationError()
        } catch let error as URLError where error.code == .cancelled {
            Self.logger.info("method=\(diagnostic.method, privacy: .public) route=\(diagnostic.route, privacy: .public) stage=transport url_error=\(error.code.rawValue)")
            throw CancellationError()
        } catch let error as URLError {
            Self.logger.error("method=\(diagnostic.method, privacy: .public) route=\(diagnostic.route, privacy: .public) stage=transport url_error=\(error.code.rawValue)")
            throw SharedAPIError.transport
        } catch {
            Self.logger.error("method=\(diagnostic.method, privacy: .public) route=\(diagnostic.route, privacy: .public) stage=transport result=unknown_failure")
            throw SharedAPIError.transport
        }
        Self.logger.info("method=\(diagnostic.method, privacy: .public) route=\(diagnostic.route, privacy: .public) stage=http status=\(response.statusCode)")
        guard response.url == request.url, data.count <= 1_024 * 1_024 else {
            Self.logger.error("method=\(diagnostic.method, privacy: .public) route=\(diagnostic.route, privacy: .public) stage=http_validation reason=response_envelope")
            throw SharedAPIError.invalidResponse
        }
        guard response.statusCode == status else {
            let failure = try? SharedJSON.decoder().decode(ServerFailure.self, from: data)
            var conflicts: [SharedItem] = []
            if failure?.code == "item_conflict", let purchaseContext {
                guard response.statusCode == 409 else { throw SharedAPIError.invalidResponse }
                do {
                    conflicts = try purchaseContext.validate(data)
                } catch {
                    Self.logger.error("method=\(diagnostic.method, privacy: .public) route=\(diagnostic.route, privacy: .public) stage=decoding reason=purchase_conflict")
                    throw error
                }
            }
            let retryAfter = response.value(forHTTPHeaderField: "Retry-After").flatMap(Int.init)
            throw SharedAPIError.server(
                status: response.statusCode,
                code: failure?.code ?? "invalid_response",
                requestID: failure?.requestId,
                retryAfter: retryAfter.flatMap { $0 >= 0 ? $0 : nil },
                conflicts: conflicts
            )
        }
        if status != 204 {
            let contentType = response.value(forHTTPHeaderField: "Content-Type")?.split(separator: ";").first
            guard contentType?.trimmingCharacters(in: .whitespaces).lowercased() == "application/json" else {
                Self.logger.error("method=\(diagnostic.method, privacy: .public) route=\(diagnostic.route, privacy: .public) stage=http_validation reason=content_type")
                throw SharedAPIError.invalidResponse
            }
        }
        return data
    }

    private func decode<Response: Decodable>(
        _ type: Response.Type,
        from data: Data,
        diagnostic: SharedHTTPDiagnosticContext
    ) throws -> Response {
        do {
            return try SharedJSON.decoder().decode(type, from: data)
        } catch {
            Self.logger.error("method=\(diagnostic.method, privacy: .public) route=\(diagnostic.route, privacy: .public) stage=decoding reason=response_payload")
            throw SharedAPIError.invalidResponse
        }
    }

    private func id(_ value: UUID) -> String { value.uuidString.lowercased() }

    private static func isPending(_ item: SharedItem) -> Bool {
        item.status == "pending" && (1...9_007_199_254_740_991).contains(item.version)
            && item.purchasedBy == nil && item.purchasedAt == nil
    }
}

private struct EmptySharedRequest: Encodable {}

private struct InvitationSecret: Encodable {
    let token: String
}

private struct ServerFailure: Decodable {
    private let errorCode: String
    private let correlationID: UUID

    var code: String { errorCode }
    var requestId: UUID { correlationID }
}

extension ServerFailure {
    init(from decoder: any Decoder) throws {
        let values = try decoder.container(keyedBy: CodingKeys.self)
        let message = try values.decode(String.self, forKey: .message)
        guard (1...500).contains(message.unicodeScalars.count) else {
            throw DecodingError.dataCorruptedError(
                forKey: .message,
                in: values,
                debugDescription: "The API error message must contain 1 to 500 Unicode scalars"
            )
        }
        errorCode = try values.decode(String.self, forKey: .code)
        correlationID = try values.decode(UUID.self, forKey: .requestId)
    }

    enum CodingKeys: String, CodingKey {
        case code
        case message
        case requestId
    }
}

private struct AddedItemList: Decodable {
    let items: [SharedItem]
}

private protocol SharedAPIPage: Decodable, Sendable {
    associatedtype Element: Identifiable & Sendable where Element.ID == UUID
    var entries: [Element] { get }
    var nextCursor: String? { get }
    static func version(of element: Element) -> Int
}

private extension SharedAPIPage {
    static func version(of element: Element) -> Int { 0 }
}

private struct StorePage: SharedAPIPage {
    let stores: [SharedStore]
    let nextCursor: String?
    var entries: [SharedStore] { stores }
}

private struct GroupMemberPage: SharedAPIPage {
    let data: [SharedGroupMember]
    let nextCursor: String?
    var entries: [SharedGroupMember] { data }
}

private struct GroupPage: SharedAPIPage {
    let data: [SharedGroup]
    let nextCursor: String?
    var entries: [SharedGroup] { data }
}

extension GroupPage {
    init(from decoder: any Decoder) throws {
        let values = try decoder.container(keyedBy: CodingKeys.self)
        data = try values.decode([SharedGroup].self, forKey: .data)
        nextCursor = try values.decode(String?.self, forKey: .nextCursor)
    }

    private enum CodingKeys: String, CodingKey {
        case data, nextCursor
    }
}

extension GroupMemberPage {
    init(from decoder: any Decoder) throws {
        let values = try decoder.container(keyedBy: CodingKeys.self)
        data = try values.decode([SharedGroupMember].self, forKey: .data)
        nextCursor = try values.decode(String?.self, forKey: .nextCursor)
    }

    enum CodingKeys: String, CodingKey {
        case data
        case nextCursor
    }
}

private struct InvitationPage: SharedAPIPage {
    let invitations: [SharedInvitation]
    let nextCursor: String?
    var entries: [SharedInvitation] { invitations }
}

private struct PendingItemPage: SharedAPIPage {
    let items: [SharedItem]
    let nextCursor: String?
    var entries: [SharedItem] { items }
    static func version(of element: SharedItem) -> Int { element.version }
}

/// Both canonical UTC timestamps accepted by the contract are decoded explicitly.
enum SharedJSON {
    static func decoder() -> JSONDecoder {
        let decoder = JSONDecoder()
        decoder.dateDecodingStrategy = .custom { decoder in
            let container = try decoder.singleValueContainer()
            let value = try container.decode(String.self)
            guard value.hasSuffix("Z") else {
                throw DecodingError.dataCorruptedError(in: container, debugDescription: "Expected a UTC timestamp")
            }
            let formatter = ISO8601DateFormatter()
            formatter.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
            if let date = formatter.date(from: value) {
                return date
            }
            formatter.formatOptions = [.withInternetDateTime]
            guard let date = formatter.date(from: value) else {
                throw DecodingError.dataCorruptedError(in: container, debugDescription: "Invalid UTC timestamp")
            }
            return date
        }
        return decoder
    }
}

extension StorePage {
    init(from decoder: any Decoder) throws {
        let values = try decoder.container(keyedBy: CodingKeys.self)
        stores = try values.decode([SharedStore].self, forKey: .stores)
        nextCursor = try values.decode(String?.self, forKey: .nextCursor)
    }

    enum CodingKeys: String, CodingKey {
        case stores
        case nextCursor
    }
}

extension InvitationPage {
    init(from decoder: any Decoder) throws {
        let values = try decoder.container(keyedBy: CodingKeys.self)
        invitations = try values.decode([SharedInvitation].self, forKey: .invitations)
        nextCursor = try values.decode(String?.self, forKey: .nextCursor)
    }

    enum CodingKeys: String, CodingKey {
        case invitations
        case nextCursor
    }
}

extension PendingItemPage {
    init(from decoder: any Decoder) throws {
        let values = try decoder.container(keyedBy: CodingKeys.self)
        items = try values.decode([SharedItem].self, forKey: .items)
        nextCursor = try values.decode(String?.self, forKey: .nextCursor)
    }

    enum CodingKeys: String, CodingKey {
        case items
        case nextCursor
    }
}


private struct PurchaseConflictContext {
    let groupID: UUID
    let request: FinalizePurchaseRequest

    func validate(_ data: Data) throws -> [SharedItem] {
        guard let payload = try? SharedJSON.decoder().decode(PurchaseConflictPayload.self, from: data),
              (1...request.items.count).contains(payload.conflicts.count),
              Set(payload.conflicts.map(\.itemId)).count == payload.conflicts.count else {
            throw SharedAPIError.invalidResponse
        }
        for conflict in payload.conflicts {
            guard let selected = request.items.first(where: { $0.id == conflict.itemId }) else {
                throw SharedAPIError.invalidResponse
            }
            if conflict.reason == "not_found" {
                guard conflict.current == nil else { throw SharedAPIError.invalidResponse }
                continue
            }
            guard let item = conflict.current, item.id == conflict.itemId, item.groupId == groupID,
                  (1...9_007_199_254_740_991).contains(item.version) else {
                throw SharedAPIError.invalidResponse
            }
            let valid: Bool
            switch conflict.reason {
            case "store_mismatch":
                valid = item.storeId != request.storeId
            case "not_pending":
                valid = item.storeId == request.storeId && ["purchased", "cancelled"].contains(item.status)
            case "version_mismatch":
                valid = item.storeId == request.storeId && item.status == "pending"
                    && item.version != selected.expectedVersion
            default:
                valid = false
            }
            guard valid else { throw SharedAPIError.invalidResponse }
        }
        return payload.conflicts.compactMap(\.current)
    }
}

private struct PurchaseConflictPayload: Decodable {
    let conflicts: [PurchaseConflict]
}

private struct PurchaseConflict: Decodable {
    let itemId: UUID
    let reason: String
    let current: SharedItem?
}

private extension PurchaseConflict {
    init(from decoder: any Decoder) throws {
        let values = try decoder.container(keyedBy: CodingKeys.self)
        itemId = try values.decode(UUID.self, forKey: .itemId)
        reason = try values.decode(String.self, forKey: .reason)
        current = try values.decode(SharedItem?.self, forKey: .current)
    }

    enum CodingKeys: String, CodingKey {
        case itemId, reason, current
    }
}
