import Foundation

protocol SharedShoppingAPI: SharedSubscriptionAPI {
    func createChallenge() async throws -> SharedChallenge
    func loginWithApple(_ request: AppleLoginRequest) async throws -> SharedSession
    func currentUser(token: String) async throws -> SharedUser
    func groups(token: String) async throws -> [SharedGroup]
    func selectFreeGroup(_ request: SelectFreeGroupRequest, token: String) async throws -> SharedAccountCapabilities
    func subscription(token: String) async throws -> SharedSubscriptionStatus
    func verifySubscription(
        _ request: VerifySharedSubscriptionRequest,
        token: String
    ) async throws -> SharedSubscriptionAcknowledgement
    func logout(token: String) async throws
    func createGroup(_ request: CreateGroupRequest, token: String) async throws -> SharedGroup
    func groupMembers(groupID: UUID, token: String) async throws -> [SharedGroupMember]
    func groupAdministration(groupID: UUID, token: String) async throws -> SharedGroupAdministration
    func proposeTransfer(
        _ request: ProposeGroupTransferRequest,
        groupID: UUID,
        token: String
    ) async throws -> SharedGroupTransferResult
    func resolveTransfer(
        _ request: ResolveGroupTransferRequest,
        groupID: UUID,
        transferID: UUID,
        action: SharedGroupTransferAction,
        token: String
    ) async throws -> SharedGroupTransferResult
    func leaveGroup(_ request: LeaveGroupRequest, groupID: UUID, token: String) async throws -> SharedGroupDeparture
    func stores(groupID: UUID, token: String) async throws -> [SharedStore]
    func archivedStores(groupID: UUID, token: String) async throws -> [SharedStore]
    func groupCapacity(groupID: UUID, token: String) async throws -> SharedGroupCapacity
    func changeStoreState(
        _ request: ChangeStoreStateRequest,
        groupID: UUID,
        storeID: UUID,
        action: SharedStoreAction,
        token: String
    ) async throws -> SharedStore
    func createInvitation(groupID: UUID, token: String) async throws -> CreatedInvitation
    func invitations(groupID: UUID, token: String) async throws -> [SharedInvitation]
    func revokeInvitation(groupID: UUID, invitationID: UUID, token: String) async throws
    func previewInvitation(_ invitation: PendingInvitation, token: String) async throws -> InvitationPreview
    func acceptInvitation(_ invitation: PendingInvitation, token: String) async throws -> SharedGroup
    func addItems(_ request: AddItemsRequest, groupID: UUID, token: String) async throws -> [SharedItem]
    func finalizePurchase(_ request: FinalizePurchaseRequest, groupID: UUID, token: String) async throws -> PurchaseResult
    func changeItem(_ request: SharedItemChangeRequest, item: SharedItem, token: String) async throws -> SharedItem
    func pendingItems(groupID: UUID, storeID: UUID, token: String) async throws -> [SharedItem]
}

enum SharedAPIError: Error, Equatable {
    case configuration
    case invalidInvitation
    case invalidResponse
    case requestTooLarge
    case transport
    case server(status: Int, code: String, requestID: UUID?, retryAfter: Int?, conflicts: [SharedItem] = [])

    var isSessionInvalid: Bool {
        guard case .server(401, let code, _, _, _) = self else { return false }
        return Self.matchesContract(status: 401, code: code)
    }

    var isUncertain: Bool {
        switch self {
        case .transport, .invalidResponse: true
        case .server(let status, let code, _, _, _):
            status >= 500 || status == 429 || !Self.matchesContract(status: status, code: code)
        default: false
        }
    }

    /// A proxy or malformed error body cannot prove the outcome of a mutation or consume an invitation.
    private static func matchesContract(status: Int, code: String) -> Bool {
        switch status {
        case 400: ["invalid_request", "invalid_app_store_transaction"].contains(code)
        case 401: ["invalid_session", "invalid_apple_credentials", "challenge_expired"].contains(code)
        case 403:
            ["creator_required", "administrator_required", "transfer_recipient_required", "transaction_account_mismatch", "invalid_subscription_recovery"]
                .contains(code)
        case 404: code == "not_found"
        case 409:
            ["already_in_group", "challenge_consumed", "idempotency_key_reused", "item_conflict", "invitation_consumed",
             "transfer_required", "closure_confirmation_required", "transfer_not_pending", "transfer_pending",
             "invalid_transfer_recipient", "group_limit_reached", "store_limit_reached", "pending_item_limit_reached",
             "store_archived", "store_not_empty", "group_access_restricted", "free_group_change_cooldown",
             "transaction_already_bound", "deletion_impact_changed", "deletion_in_progress",
             "administration_pending", "administration_already_assigned", "subscription_expired", "subscription_recovery_pending_review"]
                .contains(code)
        case 410: ["invitation_expired", "invitation_revoked", "invitation_consumed", "result_removed"].contains(code)
        case 413: code == "body_too_large"
        case 426: code == "client_update_required"
        default: false
        }
    }
}

struct SharedChallenge: Codable, Equatable {
    let id: UUID
    let nonce: String
    let expiresAt: Date
}

struct SharedGroup: Identifiable, Codable, Equatable {
    let id: UUID
    let name: String
    let creatorUserId: UUID?
    let createdAt: Date
    // Legacy Keychain sessions predate this field; absence never grants creator permissions.
    var administratorUserId: UUID? = nil
    var capabilities: SharedGroupAccess? = .ordinary
    var state: String? = nil

    var isPendingAdministration: Bool { state == "pending_administration" }
}

struct SharedUser: Identifiable, Codable, Equatable {
    let id: UUID
    let displayName: String?
    var group: SharedGroup?
    var accountCapabilities: SharedAccountCapabilities? = nil
}

extension SharedUser {
    init(from decoder: any Decoder) throws {
        let values = try decoder.container(keyedBy: CodingKeys.self)
        id = try values.decode(UUID.self, forKey: .id)
        displayName = try values.decode(String?.self, forKey: .displayName)
        group = try values.decode(SharedGroup?.self, forKey: .group)
        accountCapabilities = try values.decodeIfPresent(SharedAccountCapabilities.self, forKey: .accountCapabilities)
    }

    func encode(to encoder: any Encoder) throws {
        var values = encoder.container(keyedBy: CodingKeys.self)
        try values.encode(id, forKey: .id)
        try values.encode(displayName, forKey: .displayName)
        try values.encode(group, forKey: .group)
        try values.encodeIfPresent(accountCapabilities, forKey: .accountCapabilities)
    }

    private enum CodingKeys: String, CodingKey {
        case id
        case displayName
        case group
        case accountCapabilities
    }
}

struct SharedSession: Codable, Equatable {
    let accessToken: String
    let tokenType: String
    let expiresAt: Date
    var user: SharedUser
    // Device-local selection. Never sent to the server or inferred from its legacy group projection.
    var activeGroupID: UUID? = nil
}

struct SharedStore: Identifiable, Codable, Equatable {
    let id: UUID
    let groupId: UUID
    let name: String
    var state: SharedStoreState? = nil

    var archivedAt: Date? { state?.archivedAt }
    var pendingItemCount: Int? { state?.pendingItemCount }
    var capabilities: SharedStoreCapabilities? { state?.capabilities }
}

struct SharedItem: Identifiable, Codable, Equatable {
    let id: UUID
    let groupId: UUID
    let storeId: UUID
    let name: String
    let quantity: String?
    let status: String
    let version: Int
    let createdBy: UUID?
    let createdAt: Date
    let purchasedBy: UUID?
    let purchasedAt: Date?
}

struct SharedInvitation: Identifiable, Codable, Equatable {
    let id: UUID
    let groupId: UUID
    let createdAt: Date
    let expiresAt: Date
    let revokedAt: Date?
    let acceptedAt: Date?
    let acceptedBy: UUID?
}

struct CreatedInvitation: Codable, Equatable {
    let invitation: SharedInvitation
    let url: URL
}

struct InvitationPreview: Codable, Equatable {
    let group: SharedGroup
    let expiresAt: Date
    let alreadyAccepted: Bool
}

struct PendingInvitation: Codable, Equatable {
    let id: UUID
    let token: String
}

struct AppleLoginRequest: Codable, Equatable {
    let challengeId: UUID
    let identityToken: String
    let authorizationCode: String
    let displayName: String?
}

extension AppleLoginRequest {
    func encode(to encoder: any Encoder) throws {
        var values = encoder.container(keyedBy: CodingKeys.self)
        try values.encode(challengeId.uuidString.lowercased(), forKey: .challengeId)
        try values.encode(identityToken, forKey: .identityToken)
        try values.encode(authorizationCode, forKey: .authorizationCode)
        try values.encodeIfPresent(displayName, forKey: .displayName)
    }
}

struct CreateGroupRequest: Codable, Equatable {
    let operationId: UUID
    let name: String
}

extension CreateGroupRequest {
    func encode(to encoder: any Encoder) throws {
        var values = encoder.container(keyedBy: CodingKeys.self)
        try values.encode(operationId.uuidString.lowercased(), forKey: .operationId)
        try values.encode(name, forKey: .name)
    }
}

enum SharedStoreReference: Codable, Equatable {
    case existing(UUID)
    case newName(String)

    private enum CodingKeys: String, CodingKey {
        case id
        case newName
    }

    func encode(to encoder: any Encoder) throws {
        var values = encoder.container(keyedBy: CodingKeys.self)
        switch self {
        case .existing(let id):
            try values.encode(id.uuidString.lowercased(), forKey: .id)
        case .newName(let name):
            try values.encode(name, forKey: .newName)
        }
    }
}

extension SharedStoreReference {
    init(from decoder: any Decoder) throws {
        let values = try decoder.container(keyedBy: CodingKeys.self)
        if let id = try values.decodeIfPresent(UUID.self, forKey: .id), !values.contains(.newName) {
            self = .existing(id)
        } else if let name = try values.decodeIfPresent(String.self, forKey: .newName), !values.contains(.id) {
            self = .newName(name)
        } else {
            throw DecodingError.dataCorrupted(.init(codingPath: decoder.codingPath, debugDescription: "Invalid store"))
        }
    }
}

struct SharedNewItem: Codable, Equatable {
    let name: String
    let quantity: String?
    let store: SharedStoreReference
}

extension SharedNewItem {
    func encode(to encoder: any Encoder) throws {
        var values = encoder.container(keyedBy: CodingKeys.self)
        try values.encode(name, forKey: .name)
        try values.encode(quantity, forKey: .quantity)
        try values.encode(store, forKey: .store)
    }
}

struct AddItemsRequest: Codable, Equatable {
    let operationId: UUID
    let items: [SharedNewItem]
}

extension AddItemsRequest {
    func encode(to encoder: any Encoder) throws {
        var values = encoder.container(keyedBy: CodingKeys.self)
        try values.encode(operationId.uuidString.lowercased(), forKey: .operationId)
        try values.encode(items, forKey: .items)
    }
}

/// Retained until the same authenticated user resolves the original server result.
enum PendingSharedOperation: Codable, Equatable {
    case createGroup(userID: UUID, request: CreateGroupRequest)
    case addItems(userID: UUID, groupID: UUID, request: AddItemsRequest, sourceDraft: ShoppingDraftSnapshot)
    case changeItem(userID: UUID, original: SharedItem, request: SharedItemChangeRequest)
    case purchase(userID: UUID, groupID: UUID, request: FinalizePurchaseRequest, selection: [SharedItem])
    case proposeTransfer(userID: UUID, groupID: UUID, request: ProposeGroupTransferRequest)
    case resolveTransfer(
        userID: UUID,
        groupID: UUID,
        transferID: UUID,
        action: SharedGroupTransferAction,
        request: ResolveGroupTransferRequest
    )
    case leaveGroup(userID: UUID, groupID: UUID, request: LeaveGroupRequest)
    case selectFreeGroup(userID: UUID, request: SelectFreeGroupRequest)
    case changeStoreState(
        userID: UUID,
        groupID: UUID,
        storeID: UUID,
        action: SharedStoreAction,
        request: ChangeStoreStateRequest
    )

    var userID: UUID {
        switch self {
        case .createGroup(let userID, _), .addItems(let userID, _, _, _), .purchase(let userID, _, _, _),
             .changeItem(let userID, _, _), .proposeTransfer(let userID, _, _),
             .resolveTransfer(let userID, _, _, _, _), .leaveGroup(let userID, _, _),
             .changeStoreState(let userID, _, _, _, _), .selectFreeGroup(let userID, _): userID
        }
    }

    var operationID: UUID {
        switch self {
        case .createGroup(_, let request): request.operationId
        case .addItems(_, _, let request, _): request.operationId
        case .purchase(_, _, let request, _): request.operationId
        case .changeItem(_, _, let request): request.operationId
        case .proposeTransfer(_, _, let request): request.operationId
        case .resolveTransfer(_, _, _, _, let request): request.operationId
        case .leaveGroup(_, _, let request): request.operationId
        case .changeStoreState(_, _, _, _, let request): request.operationId
        case .selectFreeGroup(_, let request): request.operationId
        }
    }
}

protocol SharedCredentialStoring: Sendable {
    func loadSession() async throws -> SharedSession?
    func saveSession(_ session: SharedSession?) async throws
    func loadInvitation() async throws -> PendingInvitation?
    func saveInvitation(_ invitation: PendingInvitation?) async throws
    func loadIncomingInvitation() async throws -> PendingInvitation?
    func saveIncomingInvitation(_ invitation: PendingInvitation) async throws
    func clearIncomingInvitation(matching invitation: PendingInvitation) async throws -> Bool
    func loadOperation() async throws -> PendingSharedOperation?
    func saveOperation(_ operation: PendingSharedOperation?) async throws
}

actor MemorySharedCredentialStore: SharedCredentialStoring, SharedSubscriptionCredentialStoring, SharedDeletionCredentialStoring, SharedSubscriptionRecoveryStoring, SharedDeletedAccountCleanupStoring {
    private var deletedAccountUserID: UUID?
    private var accountDeletion: PendingAccountDeletion?
    private var subscriptionRecovery: PendingSubscriptionRecovery?
    private var subscriptionVerification: PendingSubscriptionVerification?
    private var session: SharedSession?
    private var invitation: PendingInvitation?
    private var incomingInvitation: PendingInvitation?
    private var operation: PendingSharedOperation?

    init(
        session: SharedSession? = nil,
        invitation: PendingInvitation? = nil,
        operation: PendingSharedOperation? = nil,
        subscriptionVerification: PendingSubscriptionVerification? = nil
    ) {
        self.session = session
        self.invitation = invitation
        self.operation = operation
        self.subscriptionVerification = subscriptionVerification
    }

    func loadSubscriptionRecovery() -> PendingSubscriptionRecovery? { subscriptionRecovery }

    func saveSubscriptionRecovery(_ recovery: PendingSubscriptionRecovery?) {
        subscriptionRecovery = recovery
    }

    func loadDeletedAccountUserID() -> UUID? { deletedAccountUserID }

    func saveDeletedAccountUserID(_ userID: UUID?) { deletedAccountUserID = userID }

    func loadAccountDeletion() -> PendingAccountDeletion? { accountDeletion }

    func saveAccountDeletion(_ deletion: PendingAccountDeletion?) {
        accountDeletion = deletion
    }

    func loadSubscriptionVerification() -> PendingSubscriptionVerification? { subscriptionVerification }

    func saveSubscriptionVerification(_ verification: PendingSubscriptionVerification?) {
        subscriptionVerification = verification
    }

    func loadSession() -> SharedSession? { session }
    func loadInvitation() -> PendingInvitation? { invitation }
    func loadIncomingInvitation() -> PendingInvitation? { incomingInvitation }
    func loadOperation() -> PendingSharedOperation? { operation }

    func saveSession(_ session: SharedSession?) {
        self.session = session
    }

    func saveInvitation(_ invitation: PendingInvitation?) {
        self.invitation = invitation
    }

    func saveIncomingInvitation(_ invitation: PendingInvitation) {
        incomingInvitation = invitation
    }

    func clearIncomingInvitation(matching invitation: PendingInvitation) -> Bool {
        guard incomingInvitation == invitation else { return false }
        incomingInvitation = nil
        return true
    }

    func saveOperation(_ operation: PendingSharedOperation?) {
        self.operation = operation
    }
}

struct SelectedPurchaseItem: Codable, Equatable {
    let id: UUID
    let expectedVersion: Int
}

extension SelectedPurchaseItem {
    func encode(to encoder: any Encoder) throws {
        var values = encoder.container(keyedBy: CodingKeys.self)
        try values.encode(id.uuidString.lowercased(), forKey: .id)
        try values.encode(expectedVersion, forKey: .expectedVersion)
    }
}

struct FinalizePurchaseRequest: Codable, Equatable {
    let operationId: UUID
    let storeId: UUID
    let items: [SelectedPurchaseItem]
}

extension FinalizePurchaseRequest {
    func encode(to encoder: any Encoder) throws {
        var values = encoder.container(keyedBy: CodingKeys.self)
        try values.encode(operationId.uuidString.lowercased(), forKey: .operationId)
        try values.encode(storeId.uuidString.lowercased(), forKey: .storeId)
        try values.encode(items, forKey: .items)
    }
}

struct PurchaseResult: Codable, Equatable {
    let items: [SharedItem]
    let confirmedAt: Date
}


/// The complete submitted representation is persisted before contacting the server.
/// A nil replacement is an explicitly confirmed cancellation.
struct SharedItemChangeRequest: Codable, Equatable {
    let operationId: UUID
    let expectedVersion: Int
    let replacement: SharedNewItem?

    private enum CodingKeys: String, CodingKey {
        case operationId, expectedVersion, name, quantity, store
    }

    func encode(to encoder: any Encoder) throws {
        var values = encoder.container(keyedBy: CodingKeys.self)
        try values.encode(operationId.uuidString.lowercased(), forKey: .operationId)
        try values.encode(expectedVersion, forKey: .expectedVersion)
        if let replacement {
            try values.encode(replacement.name, forKey: .name)
            try values.encode(replacement.quantity, forKey: .quantity)
            try values.encode(replacement.store, forKey: .store)
        }
    }
}

extension SharedItemChangeRequest {
    init(from decoder: any Decoder) throws {
        let values = try decoder.container(keyedBy: CodingKeys.self)
        operationId = try values.decode(UUID.self, forKey: .operationId)
        expectedVersion = try values.decode(Int.self, forKey: .expectedVersion)
        if values.contains(.name) || values.contains(.quantity) || values.contains(.store) {
            replacement = SharedNewItem(
                name: try values.decode(String.self, forKey: .name),
                quantity: try values.decode(String?.self, forKey: .quantity),
                store: try values.decode(SharedStoreReference.self, forKey: .store)
            )
        } else {
            replacement = nil
        }
    }
}

// Existing preview and test services deliberately do not simulate purchasing unless they opt into this boundary.
extension SharedShoppingAPI {
    func selectFreeGroup(_ request: SelectFreeGroupRequest, token: String) async throws -> SharedAccountCapabilities {
        throw SharedAPIError.configuration
    }

    func subscription(token: String) async throws -> SharedSubscriptionStatus {
        throw SharedAPIError.configuration
    }

    func verifySubscription(
        _ request: VerifySharedSubscriptionRequest,
        token: String
    ) async throws -> SharedSubscriptionAcknowledgement {
        throw SharedAPIError.configuration
    }
}
