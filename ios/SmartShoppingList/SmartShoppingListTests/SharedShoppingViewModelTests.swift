import AuthenticationServices
import Foundation
import Observation
import Testing
@testable import SmartShoppingList

@Suite(.tags(.fast)) @MainActor
struct SharedShoppingViewModelTests {
    @Test func requiredUpdateKeepsDraftAndBlocksRemoteActionsUntilVerification() async throws {
        let api = SharedFlowAPI()
        let credentials = MemorySharedCredentialStore(session: api.session)
        let item = ShoppingDraftItem(name: "Pan", store: "Aldi")
        let model = try makeModel(api: api, credentials: credentials, items: [item])
        await model.load()
        model.draft.text = "Arroz"
        await api.setReadError(.server(status: 426, code: "client_update_required", requestID: nil, retryAfter: nil))
        await model.refresh()
        #expect(model.requiresClientUpdate)
        #expect(!model.canMutate)
        #expect(!model.canRetryOperation)
        #expect(!model.needsGroupSetup)
        #expect(!model.draftIsLocked)
        #expect(model.readFailure != nil)
        #expect(model.presentedNotice == nil)
        #expect(model.draft.items == [item])
        #expect(model.draft.text == "Arroz")
        #expect(await credentials.loadSession()?.user.id == api.session.user.id)
        await api.setReadError(nil)
        await model.refreshOnActivation()
        #expect(!model.requiresClientUpdate)
        #expect(model.readFailure == nil)
        #expect(model.sessionIsVerified)
        #expect(await api.sentBatches.isEmpty)
    }

    @Test(arguments: [
        SharedAPIError.transport,
        .invalidResponse,
        .server(
            status: 503,
            code: "service_unavailable",
            requestID: nil,
            retryAfter: nil
        )
    ])
    func `A failed cold read keeps saved access and draft without suggesting a new group or an uncertain write`(
        failure: SharedAPIError
    ) async throws {
        let api = SharedFlowAPI()
        await api.setReadError(failure)
        let credentials = MemorySharedCredentialStore(session: api.session)
        let draft = ShoppingDraftItem(name: "Alpro", quantity: "1", store: "Aldi")
        let model = try makeModel(api: api, credentials: credentials, items: [draft])

        await model.load()

        #expect(model.hasUnverifiedGroups)
        #expect(!model.needsGroupSetup)
        #expect(model.presentedNotice == nil)
        var message = try #require(model.readFailure)
        message.locale = Locale(identifier: "en")
        #expect(String(localized: message) == "Could not refresh your shared data. Your saved access and draft are kept. Check your connection and try again.")
        #expect(await credentials.loadSession() == api.session)
        #expect(model.draft.items == [draft])
        #expect(model.pendingOperation == nil)
        #expect(await api.sentBatches.isEmpty)

        await api.setReadError(nil)
        await model.refresh()

        #expect(model.group?.id == api.session.user.group?.id)
        #expect(model.groupsAreVerified)
        #expect(!model.hasUnverifiedGroups)
        #expect(!model.needsGroupSetup)
        #expect(model.readFailure == nil)
        #expect(model.presentedNotice == nil)
        #expect(model.draft.items == [draft])
    }

    @Test(arguments: [false, true])
    func `Only signed out or verified empty accounts show group setup`(signedIn: Bool) async throws {
        let api = SharedFlowAPI()
        await api.configureEmptyMemberships()
        let model = try makeModel(
            api: api,
            credentials: MemorySharedCredentialStore(session: signedIn ? api.session : nil)
        )
        #expect(!model.needsGroupSetup)
        await model.load()
        #expect(model.needsGroupSetup)
        #expect(!model.hasUnverifiedGroups)
        #expect(model.readFailure == nil)
    }

    @Test
    func `Cancelling a read does not present an error or remove the saved account`() async throws {
        let api = SharedFlowAPI()
        await api.cancelReads()
        let credentials = MemorySharedCredentialStore(session: api.session)
        let model = try makeModel(api: api, credentials: credentials)
        await model.load()
        #expect(model.presentedNotice == nil)
        #expect(model.readFailure == nil)
        #expect(await credentials.loadSession() == api.session)
        #expect(!model.needsGroupSetup)
    }

    @Test
    func `An invalid session still asks for authentication instead of becoming a network warning`() async throws {
        let api = SharedFlowAPI()
        await api.setReadError(.server(status: 401, code: "invalid_session", requestID: nil, retryAfter: nil))
        let credentials = MemorySharedCredentialStore(session: api.session)
        let saved = ShoppingDraftItem(name: "Leche", store: "Aldi")
        let model = try makeModel(api: api, credentials: credentials, items: [saved])
        await model.load()
        #expect(model.draft.items == [saved])
        #expect(!model.draftIsLocked)
        #expect(!model.canMutate)
        #expect(await api.sentBatches.isEmpty)
        #expect(model.session == nil)
        #expect(await credentials.loadSession() == nil)
        #expect(model.presentedNotice != nil)
        #expect(model.readFailure == nil)
    }

    @Test
    func `A failed stores lookup is not a verified empty shopping list and recovers without a write`() async throws {
        let api = SharedFlowAPI()
        await api.configureStores(error: .transport)
        let model = try makeModel(api: api, credentials: MemorySharedCredentialStore(session: api.session))
        await model.load()
        #expect(model.group != nil)
        #expect(model.stores.isEmpty)
        #expect(!model.storesAreVerified)
        #expect(model.readFailure != nil)
        #expect(model.presentedNotice == nil)

        await api.configureStores()
        await model.refresh()

        #expect(model.storesAreVerified)
        #expect(model.stores.isEmpty)
        #expect(model.readFailure == nil)
        #expect(await api.sentBatches.isEmpty)
    }

    @Test(arguments: [false, true])
    func `A selected store read cannot claim an uncertain submission or an error for cancellation`(
        cancelled: Bool
    ) async throws {
        let api = SharedFlowAPI()
        let items = try await api.preparePurchaseItems()
        let credentials = MemorySharedCredentialStore(session: api.session)
        let model = try makeModel(api: api, credentials: credentials)
        await model.load()
        model.selectedStoreID = try #require(items.first).storeId
        await api.configurePendingItems(error: cancelled ? nil : .transport, cancelled: cancelled)

        await model.loadSelectedStore()

        #expect(model.presentedNotice == nil)
        #expect((model.readFailure != nil) == !cancelled)
        #expect(model.storeItemsState == (cancelled ? .notLoaded : .failed))
        #expect(model.pendingOperation == nil)
        #expect(await credentials.loadSession()?.user.id == api.session.user.id)
        #expect(await api.sentBatches.isEmpty)
    }

#if DEBUG
    @Test(arguments: [false, true])
    func `Refund completion from a previous session cannot replace the current notice`(staleToken: Bool) async throws {
        let api = SharedFlowAPI()
        let credentials = MemorySharedCredentialStore(session: api.session)
        let sandbox = "https://smartshoppinglistsandbox-sandbox.up.railway.app"
        let model = SharedShoppingViewModel(
            api: api,
            configuration: try SharedAPIConfiguration(baseURL: sandbox, invitationOrigin: sandbox),
            credentials: credentials,
            draft: ShoppingDraftViewModel(
                interpreter: UnavailableDraftInterpreter(),
                speech: UnavailableSpeechCapture(),
                persistence: MemoryDraftPersistence()
            ),
            storeQuery: StoreQueryViewModel(speech: UnavailableSpeechCapture())
        )
        await model.load()
        try #require(model.sessionIsVerified)
        let session = try #require(model.session)
        await model.completeSandboxRefund(
            .failed,
            request: SandboxRefundRequest(transactionID: 43, userID: session.user.id, accessToken: session.accessToken)
        )
        let request = SandboxRefundRequest(
            transactionID: 42,
            userID: session.user.id,
            accessToken: staleToken ? "previous-session-token" : session.accessToken
        )

        await model.completeSandboxRefund(.duplicate, request: request)

        var notice = try #require(model.notice)
        notice.locale = Locale(identifier: "en")
        if staleToken {
            #expect(String(localized: notice) == "The test refund request could not be sent. Try again.")
        } else {
            #expect(String(localized: notice) == "Apple has already received a refund request for this purchase.")
        }
    }
#endif

    @Test("Root alerts wait until the presented sheet finishes dismissing")
    func noticesWaitForSheetDismissal() throws {
        let model = try makeModel(api: SharedFlowAPI(), credentials: MemorySharedCredentialStore())
        #expect(model.canPresentRootNotice)
        model.isReviewPresented = true
        #expect(!model.canPresentRootNotice)
        model.isReviewPresented = false
        #expect(!model.canPresentRootNotice)
        model.reviewPresentationDidDismiss()
        #expect(model.canPresentRootNotice)

        model.isInvitationsPresented = true
        model.isInvitationsPresented = false
        #expect(!model.canPresentRootNotice)
        model.invitationsPresentationDidDismiss()
        #expect(model.canPresentRootNotice)

        model.draft.beginAddingItem()
        #expect(!model.canPresentRootNotice)
        model.draft.cancelEditor()
        #expect(!model.canPresentRootNotice)
        model.draft.editorPresentationDidDismiss()
        #expect(model.canPresentRootNotice)
    }

    @Test("A reopened uncertain batch retries its original intent and consumes only confirmed draft rows", arguments: [false, true])
    func persistedRetry(usesLegacyLimits: Bool) async throws {
        let first = ShoppingDraftItem(
            name: usesLegacyLimits ? String(repeating: "n", count: 160) : "Leche sin lactosa",
            quantity: "2 litros",
            store: usesLegacyLimits ? String(repeating: "s", count: 80) : "Día"
        )
        let later = ShoppingDraftItem(name: "Pan", quantity: "", store: "Día")
        let api = SharedFlowAPI()
        let session = api.session
        let group = try #require(session.user.group)
        let request = AddItemsRequest(
            operationId: UUID(),
            items: [SharedNewItem(name: first.name, quantity: first.quantity, store: .newName(first.store))]
        )
        let original = PendingSharedOperation.addItems(
            userID: session.user.id,
            groupID: group.id,
            request: request,
            sourceDraft: ShoppingDraftSnapshot(items: [first])
        )
        let credentials = MemorySharedCredentialStore(session: session, operation: original)
        let model = try makeModel(api: api, credentials: credentials, items: [first, later])
        await model.load()
        await model.retryPendingOperation()
        #expect(model.pendingOperation == original)
        #expect(model.draft.items == [first, later])
        let failureNotice = try #require(model.presentedNotice)
        model.dismissPresentedNotice(failureNotice)
        #expect(model.notice == nil)
        #expect(model.pendingOperation == original)
        #expect(await credentials.loadOperation() == original)
        #expect(model.draft.items == [first, later])
        await model.retryPendingOperation()
        #expect(await api.sentBatches == [request, request])
        #expect(model.pendingOperation == nil)
        #expect(await credentials.loadOperation() == nil)
        #expect(model.draft.items == [later])
        var confirmation = try #require(model.notice)
        confirmation.locale = Locale(identifier: "en")
        #expect(String(localized: confirmation) == "Added 2 litros \(first.name) to the list for \(first.store).")
        confirmation.locale = Locale(identifier: "es")
        #expect(String(localized: confirmation) == "Se ha añadido 2 litros \(first.name) a la lista de \(first.store).")
    }

    @Test("An uncertain operation from a different account cannot be replayed")
    func anotherAccountCannotRetry() async throws {
        let api = SharedFlowAPI()
        let session = api.session
        let operation = PendingSharedOperation.createGroup(
            userID: UUID(),
            request: CreateGroupRequest(operationId: UUID(), name: "Casa")
        )
        let credentials = MemorySharedCredentialStore(session: session, operation: operation)
        let model = try makeModel(api: api, credentials: credentials)
        await model.load()
        await model.retryPendingOperation()
        #expect(await api.createdGroups == 0)
        #expect(model.pendingOperation == operation)
        #expect(!model.canMutate)
    }

    @Test
    func `Apple login prepares only after loading and reuses a challenge until renewal is needed`() async throws {
        var now = Date(timeIntervalSince1970: 1_800_000_000)
        let api = SharedFlowAPI()
        let first = SharedChallenge(
            id: UUID(),
            nonce: String(repeating: "A", count: 43),
            expiresAt: now.addingTimeInterval(300)
        )
        await api.configureChallenge(first)
        let model = try makeModel(
            api: api,
            credentials: MemorySharedCredentialStore(),
            appleLoginDate: { now }
        )

        await model.prepareAppleLogin()
        #expect(await api.challengeRequests == 0)
        await model.load()
        await model.prepareAppleLogin()
        try #require(model.challenge?.id == first.id)
        #expect(model.canRequestAppleLogin)

        now = now.addingTimeInterval(120)
        await model.prepareAppleLogin()
        #expect(await api.challengeRequests == 1)
        #expect(model.challenge?.id == first.id)

        now = first.expiresAt.addingTimeInterval(-20)
        #expect(!model.canRequestAppleLogin)
        let renewed = SharedChallenge(
            id: UUID(),
            nonce: String(repeating: "B", count: 43),
            expiresAt: now.addingTimeInterval(300)
        )
        await api.configureChallenge(renewed)
        await model.prepareAppleLogin()
        #expect(await api.challengeRequests == 2)
        #expect(model.challenge?.id == renewed.id)
        #expect(model.canRequestAppleLogin)
    }

    @Test
    func `Settings can sign in again after leaving a completed deletion without tapping Done`() async throws {
        let api = SharedFlowAPI()
        let credentials = MemorySharedCredentialStore()
        let receipt = SharedDeletionReceipt(operationId: UUID(), statusSecret: "test-completed-secret")
        let completed = PendingAccountDeletion(
            userID: UUID(),
            receipt: receipt,
            revision: "previous-account",
            submitted: true,
            lastStatus: SharedDeletionStatus(operationId: receipt.operationId, status: .completed),
            localDataCleared: true
        )
        await credentials.saveAccountDeletion(completed)
        let model = try makeModel(api: api, credentials: credentials)
        await model.load()

        #expect(!model.isBusy)
        #expect(await credentials.loadAccountDeletion() == completed)
        await model.prepareAppleLogin()
        try #require(model.canRequestAppleLogin)
        let request = ASAuthorizationAppleIDProvider().createRequest()
        model.configureAppleRequest(request)
        await model.completeAppleLogin(
            token: "new-identity-token",
            code: "authorization-code",
            returnedState: request.state,
            displayName: nil
        )

        #expect(model.session?.user.id == api.session.user.id)
        #expect(model.accountDeletion.pending == nil)
        #expect(await credentials.loadAccountDeletion() == nil)
    }

    @Test(arguments: [false, true])
    func `A cold launch resumes shared data only after the saved preparation is confirmed cancelled`(
        statusUnavailable: Bool
    ) async throws {
        let api = SharedFlowAPI()
        await api.configureDeletion(state: .cancelled, error: statusUnavailable ? .transport : nil)
        let credentials = MemorySharedCredentialStore(session: api.session)
        let receipt = SharedDeletionReceipt(operationId: UUID(), statusSecret: "expired-preparation-secret")
        let saved = PendingAccountDeletion(
            userID: api.session.user.id,
            receipt: receipt,
            revision: "previous-preparation",
            lastStatus: SharedDeletionStatus(operationId: receipt.operationId, status: .prepared)
        )
        await credentials.saveAccountDeletion(saved)
        let item = ShoppingDraftItem(name: "Keep this draft")
        let model = try makeModel(api: api, credentials: credentials, items: [item])

        await model.load()

        #expect(await api.deletionStatusRequests == 1)
        #expect(await api.deletionChallengeRequests == 0)
        #expect(await api.deletionRequests == 0)
        #expect(model.session?.user.id == api.session.user.id)
        #expect(await credentials.loadSession()?.user.id == api.session.user.id)
        #expect(model.draft.items == [item])
        if statusUnavailable {
            #expect(await credentials.loadAccountDeletion() == saved)
            #expect(model.accountDeletion.blocksAccountUse)
            #expect(!model.groupsAreVerified)
            #expect(await api.requestCount == 0)
        } else {
            #expect(await credentials.loadAccountDeletion() == nil)
            #expect(!model.accountDeletion.blocksAccountUse)
            #expect(model.sessionIsVerified)
            #expect(model.group?.id == api.session.user.group?.id)
            #expect(model.groupsAreVerified)
            #expect(!model.needsGroupSetup)
            #expect(model.canMutate)
        }
    }

    @Test(arguments: [false, true])
    func `Settings refresh finishes a live deletion without another submission or reopening its result`(
        onActivation: Bool
    ) async throws {
        let api = SharedFlowAPI()
        await api.configureDeletion(state: .prepared)
        let credentials = MemorySharedCredentialStore(session: api.session)
        let model = try makeModel(api: api, credentials: credentials, items: [ShoppingDraftItem(name: "Private draft")])
        await model.load()
        model.groupName = "X1"
        try await submitDeletion(model)
        try #require(model.accountDeletion.pending?.lastStatus?.status == .accepted)
        let receipt = try #require(model.accountDeletion.pending?.receipt)
        let readsBeforeRefresh = await api.requestCount
        #expect(model.session == nil)
        #expect(model.draft.items.isEmpty)
        #expect(model.groupName.isEmpty)
        #expect(!model.canRequestAppleLogin)
        #expect(model.canRefresh)

        await api.configureDeletion(state: .purging)
        await refreshDeletion(model, onActivation: onActivation)

        #expect(model.accountDeletion.pending?.lastStatus?.status == .purging)
        #expect(!model.canRequestAppleLogin)
        #expect(model.canRefresh)
        #expect(await api.deletionStatusRequests == 1)
        await api.configureDeletion(state: .completed)
        await refreshDeletion(model, onActivation: onActivation)

        #expect(model.accountDeletion.hasCompletedLocalDeletion)
        #expect(!model.isBusy)
        #expect(await api.deletionStatusRequests == 2)
        #expect(await api.deletionRequests == 1)
        #expect(await api.requestCount == readsBeforeRefresh)
        #expect(await credentials.loadAccountDeletion()?.receipt == receipt)
        #expect(await credentials.loadSession() == nil)
        await model.prepareAppleLogin()
        #expect(model.canRequestAppleLogin)
    }

    @Test(arguments: [false, true])
    func `An unavailable deletion status keeps its receipt and Settings can retry`(onActivation: Bool) async throws {
        let api = SharedFlowAPI()
        await api.configureDeletion(state: .prepared)
        let credentials = MemorySharedCredentialStore(session: api.session)
        let model = try makeModel(api: api, credentials: credentials)
        await model.load()
        try await submitDeletion(model)
        let receipt = try #require(await credentials.loadAccountDeletion())
        await api.configureDeletion(state: .completed, error: .transport)

        await refreshDeletion(model, onActivation: onActivation)

        #expect(await api.deletionStatusRequests == 1)
        #expect(model.accountDeletion.notice != nil)
        #expect(!model.canRequestAppleLogin)
        #expect(model.canRefresh)
        #expect(await credentials.loadAccountDeletion() == receipt)
        await api.configureDeletion(state: .completed)
        await refreshDeletion(model, onActivation: onActivation)

        #expect(await api.deletionStatusRequests == 2)
        #expect(await api.deletionRequests == 1)
        #expect(model.accountDeletion.notice == nil)
        #expect(model.accountDeletion.hasCompletedLocalDeletion)
        await model.prepareAppleLogin()
        #expect(model.canRequestAppleLogin)
    }

    @Test(.timeLimit(.minutes(1)))
    func `Manual and activation refresh cannot overlap a deletion status request`() async throws {
        let api = SharedFlowAPI()
        await api.configureDeletion(state: .prepared)
        let model = try makeModel(api: api, credentials: MemorySharedCredentialStore(session: api.session))
        await model.load()
        try await submitDeletion(model)
        let gate = SharedFlowGate()
        await api.configureDeletion(state: .purging, gate: gate)

        let checking = Task { await model.refresh() }
        await gate.waitUntilReached()
        #expect(!model.canRefresh)
        #expect(!model.canRequestAppleLogin)
        await model.refreshOnActivation()
        await model.refresh()
        #expect(await api.deletionStatusRequests == 1)
        await gate.open()
        await checking.value

        #expect(model.accountDeletion.pending?.lastStatus?.status == .purging)
        #expect(model.canRefresh)
        #expect(!model.canRequestAppleLogin)
        #expect(await api.deletionRequests == 1)
    }

    @Test
    func `Settings retries failed local deletion before allowing another Apple account`() async throws {
        let api = SharedFlowAPI()
        await api.configureDeletion(state: .prepared)
        let credentials = MemorySharedCredentialStore(session: api.session)
        let privateItem = ShoppingDraftItem(name: "Private draft")
        let persistence = DeletionDraftPersistence(snapshot: ShoppingDraftSnapshot(items: [privateItem]))
        let model = try makeModel(api: api, credentials: credentials, persistence: persistence)
        await model.load()
        await persistence.failWrites(true)
        try await submitDeletion(model)
        try #require(model.accountDeletion.pending?.localDataCleared == false)
        #expect(await persistence.load()?.items == [privateItem])
        #expect(!model.canRequestAppleLogin)
        #expect(model.canRefresh)
        await api.configureDeletion(state: .completed)

        await model.refresh()

        #expect(model.accountDeletion.pending?.lastStatus?.status == .completed)
        #expect(model.accountDeletion.pending?.localDataCleared == false)
        #expect(!model.accountDeletion.canDismissResult)
        #expect(!model.canRequestAppleLogin)
        #expect(model.canRefresh)
        await persistence.failWrites(false)
        await model.refresh()

        #expect(await persistence.load()?.items.isEmpty == true)
        #expect(model.accountDeletion.hasCompletedLocalDeletion)
        #expect(await credentials.loadAccountDeletion()?.localDataCleared == true)
        #expect(await api.deletionStatusRequests == 1)
        #expect(await api.deletionRequests == 1)
        await model.prepareAppleLogin()
        #expect(model.canRequestAppleLogin)
    }

    @Test
    func `A prepared deletion can refresh and cancel without changing the signed in account or draft`() async throws {
        let api = SharedFlowAPI()
        await api.configureDeletion(state: .prepared)
        let credentials = MemorySharedCredentialStore(session: api.session)
        let item = ShoppingDraftItem(name: "Keep this draft")
        let model = try makeModel(api: api, credentials: credentials, items: [item])
        await model.load()
        await model.prepareAccountDeletion()
        let receipt = try #require(await credentials.loadAccountDeletion())

        #expect(model.canDismissSettings)
        #expect(model.canRefresh)
        await model.refresh()

        #expect(await api.deletionChallengeRequests == 2)
        #expect(model.session?.user.id == api.session.user.id)
        #expect(model.draft.items == [item])
        #expect(model.accountDeletion.pending?.receipt == receipt.receipt)
        #expect(!model.canMutate)
        await model.cancelAccountDeletion()
        #expect(model.accountDeletion.pending == nil)
        #expect(await credentials.loadAccountDeletion() == nil)
        #expect(model.session?.user.id == api.session.user.id)
        #expect(model.draft.items == [item])
        #expect(model.canMutate)
        #expect(model.canDismissSettings)
        #expect(await api.deletionRequests == 0)
    }

    @Test
    func `Activation and deletion view reentry preserve the Apple verification being completed`() async throws {
        let api = SharedFlowAPI()
        await api.configureDeletion(state: .prepared)
        let model = try makeModel(api: api, credentials: MemorySharedCredentialStore(session: api.session))
        await model.load()
        await model.prepareAccountDeletion()
        let request = ASAuthorizationAppleIDProvider().createRequest()
        model.accountDeletion.configureAppleRequest(request)
        let state = try #require(request.state)
        #expect(!model.canDismissSettings)
        #expect(!model.canRefresh)

        await model.refreshOnActivation()
        await model.prepareAccountDeletion()
        await model.prepareAccountDeletion(forceRefresh: true)
        await model.refresh()
        model.accountDeletion.acceptAuthorization(token: "fresh-identity", code: "fresh-code", state: state)

        #expect(model.accountDeletion.hasAuthorization)
        #expect(model.canDismissSettings)
        #expect(await api.challengeRequests == 0)
        #expect(await api.deletionChallengeRequests == 1)
        await model.confirmAccountDeletion()
        #expect(await api.deletionRequests == 1)
        #expect(model.accountDeletion.pending?.lastStatus?.status == .accepted)
    }

    private func submitDeletion(_ model: SharedShoppingViewModel) async throws {
        await model.prepareAccountDeletion()
        let request = ASAuthorizationAppleIDProvider().createRequest()
        model.accountDeletion.configureAppleRequest(request)
        let state = try #require(request.state)
        model.accountDeletion.acceptAuthorization(token: "fresh-identity", code: "fresh-code", state: state)
        try #require(model.accountDeletion.hasAuthorization)
        await model.confirmAccountDeletion()
    }

    private func refreshDeletion(_ model: SharedShoppingViewModel, onActivation: Bool) async {
        if onActivation {
            await model.refreshOnActivation()
        } else {
            await model.refresh()
        }
    }

    @Test
    func `An existing session never prepares another Apple login`() async throws {
        let api = SharedFlowAPI()
        let model = try makeModel(api: api, credentials: MemorySharedCredentialStore(session: api.session))
        await model.load()
        await model.prepareAppleLogin()
        #expect(await api.challengeRequests == 0)
        #expect(model.challenge == nil)
        #expect(!model.shouldMaintainAppleLogin)
    }

    @Test(.timeLimit(.minutes(1)))
    func `A preparation failure waits for an explicit retry before requesting another challenge`() async throws {
        let api = SharedFlowAPI()
        await api.configureChallenge(error: .transport)
        let model = try makeModel(api: api, credentials: MemorySharedCredentialStore())
        await model.load()
        await model.maintainAppleLogin()
        try #require(model.appleLoginPreparationError != nil)
        #expect(!model.canRequestAppleLogin)
        #expect(!model.shouldMaintainAppleLogin)

        await api.configureChallenge()
        await model.maintainAppleLogin()
        #expect(await api.challengeRequests == 1)
        model.retryAppleLoginPreparation()
        #expect(model.shouldMaintainAppleLogin)
        await model.prepareAppleLogin()
        #expect(await api.challengeRequests == 2)
        #expect(model.appleLoginPreparationError == nil)
        #expect(model.canRequestAppleLogin)
    }

    @Test(.timeLimit(.minutes(1)), arguments: [false, true])
    func `A cancelled preparation cannot publish its late response or overwrite a newer challenge`(
        replaceBeforeOldCompletes: Bool
    ) async throws {
        let gate = SharedFlowGate()
        let api = SharedFlowAPI()
        let oldChallenge = SharedChallenge(id: UUID(), nonce: String(repeating: "A", count: 43), expiresAt: .distantFuture)
        let replacement = SharedChallenge(id: UUID(), nonce: String(repeating: "B", count: 43), expiresAt: .distantFuture)
        await api.configureChallenge(oldChallenge, gate: gate)
        let model = try makeModel(api: api, credentials: MemorySharedCredentialStore())
        await model.load()
        let preparing = Task {
            await model.prepareAppleLogin()
        }
        await gate.waitUntilReached()
        #expect(model.isPreparingAppleLogin)
        #expect(!model.canRequestAppleLogin)
        preparing.cancel()
        await api.configureChallenge(replacement)
        if replaceBeforeOldCompletes {
            await model.prepareAppleLogin()
        }
        await gate.open()
        await preparing.value

        if !replaceBeforeOldCompletes {
            #expect(model.challenge == nil)
            #expect(model.appleLoginPreparationError == nil)
            await model.prepareAppleLogin()
        }
        #expect(await api.challengeRequests == 2)
        #expect(model.challenge?.id == replacement.id)
        #expect(model.canRequestAppleLogin)
        #expect(!model.isPreparingAppleLogin)
    }

    @Test(.timeLimit(.minutes(1)))
    func `Preparing Apple login survives an invitation promotion while its button waits for that action`() async throws {
        let challengeGate = SharedFlowGate()
        let invitationGate = SharedFlowGate()
        let api = SharedFlowAPI()
        let challenge = SharedChallenge(id: UUID(), nonce: String(repeating: "A", count: 43), expiresAt: .distantFuture)
        await api.configureChallenge(challenge, gate: challengeGate)
        let credentials = ObservedSharedCredentials(invitationSaveGate: invitationGate)
        let model = try makeModel(api: api, credentials: credentials)
        await model.load()
        let preparing = Task {
            await model.prepareAppleLogin()
        }
        await challengeGate.waitUntilReached()
        let invitation = PendingInvitation(id: UUID(), token: String(repeating: "A", count: 43))
        let receiving = Task {
            await model.receiveInvitation(invitationURL(invitation))
        }
        await invitationGate.waitUntilReached()
        #expect(model.isBusy)
        #expect(model.shouldMaintainAppleLogin)

        await challengeGate.open()
        await preparing.value
        #expect(model.challenge?.id == challenge.id)
        #expect(!model.canRequestAppleLogin)
        #expect(model.shouldMaintainAppleLogin)

        await invitationGate.open()
        await receiving.value
        #expect(await api.challengeRequests == 1)
        #expect(model.canRequestAppleLogin)
        #expect(model.pendingInvitation == invitation)
        #expect(await credentials.loadInvitation() == invitation)
    }

    @Test
    func `The Apple sheet keeps its original challenge and an invalid completion preserves local work`() async throws {
        var now = Date(timeIntervalSince1970: 1_800_000_000)
        let api = SharedFlowAPI()
        let challenge = SharedChallenge(
            id: UUID(),
            nonce: String(repeating: "A", count: 43),
            expiresAt: now.addingTimeInterval(300)
        )
        await api.configureChallenge(challenge)
        let product = ShoppingDraftItem(name: "Leche", quantity: "2 litros", store: "Aldi")
        let invitation = PendingInvitation(id: UUID(), token: String(repeating: "A", count: 43))
        let credentials = MemorySharedCredentialStore(invitation: invitation)
        let model = try makeModel(
            api: api,
            credentials: credentials,
            items: [product],
            appleLoginDate: { now }
        )
        await model.load()
        await model.prepareAppleLogin()
        let request = ASAuthorizationAppleIDProvider().createRequest()
        model.configureAppleRequest(request)
        try #require(model.isBusy)
        #expect(request.nonce == challenge.nonce)

        now = challenge.expiresAt.addingTimeInterval(1)
        await model.prepareAppleLogin()
        #expect(await api.challengeRequests == 1)
        #expect(model.challenge?.id == challenge.id)
        await model.completeAppleLogin(
            token: "token",
            code: "code",
            returnedState: "wrong",
            displayName: nil
        )
        #expect(await api.loginRequests == 0)
        #expect(model.draft.items == [product])
        #expect(await credentials.loadInvitation() == invitation)
        #expect(model.challenge == nil)
        #expect(model.shouldMaintainAppleLogin)
    }

    @Test
    func appleCancellationKeepsInvitationAndAllowsAnotherAttempt() async throws {
        let api = SharedFlowAPI()
        let invitation = PendingInvitation(id: UUID(), token: String(repeating: "A", count: 43))
        let credentials = MemorySharedCredentialStore(invitation: invitation)
        let model = try makeModel(api: api, credentials: credentials)
        await model.load()
        await model.prepareAppleLogin()
        let request = ASAuthorizationAppleIDProvider().createRequest()
        model.configureAppleRequest(request)
        model.receiveAppleAuthorization(.failure(ASAuthorizationError(.canceled)))
        #expect(model.appleLoginFailure == nil)
        #expect(model.appleLoginPreparationError == nil)
        #expect(model.shouldMaintainAppleLogin)
        #expect(await credentials.loadInvitation() == invitation)
        #expect(await api.loginRequests == 0)
    }

    @Test("A mismatched Apple state never sends credentials and preserves the pending invitation")
    func wrongState() async throws {
        let api = SharedFlowAPI()
        let invitation = PendingInvitation(id: UUID(), token: String(repeating: "A", count: 43))
        let credentials = MemorySharedCredentialStore(invitation: invitation)
        let model = try makeModel(api: api, credentials: credentials)
        await model.load()
        await model.prepareAppleLogin()
        let request = ASAuthorizationAppleIDProvider().createRequest()
        model.configureAppleRequest(request)
        await model.completeAppleLogin(
            token: "token",
            code: "code",
            returnedState: "wrong",
            displayName: nil
        )
        #expect(await api.loginRequests == 0)
        #expect(await credentials.loadInvitation() == invitation)
        #expect(model.session == nil)
        #expect(model.appleLoginFailure != nil)
    }

    @Test func returningFromShortcutKeepsInvitationAndDoesNotReplayNavigation() async throws {
        let api = SharedFlowAPI()
        let credentials = MemorySharedCredentialStore()
        let model = try makeModel(api: api, credentials: credentials)
        let invitation = PendingInvitation(id: UUID(), token: String(repeating: "A", count: 43))
        let product = ShoppingDraftItem(name: "Pan", store: "Aldi")
        await model.receiveInvitation(invitationURL(invitation))
        await model.load()
        model.draft.text = "Falta leche"
        #expect(try await model.addDraftItemFromIntent(product))
        let id = try #require(model.draftIntentNavigationID)
        let scene = UUID()
        model.windows.activate(scene, locked: false)
        let destination = model.windows.destination(
            in: scene, shortcut: id, invitation: model.pendingInvitation?.id, ready: model.canPresentRootNotice
        )
        #expect(destination == .draft(id))
        model.acknowledgeDraftIntentNavigation(id: UUID())
        #expect(model.draftIntentNavigationID == id)
        model.acknowledgeDraftIntentNavigation(id: id)
        await model.refreshOnActivation()
        #expect(try await !model.addDraftItemFromIntent(product))
        #expect(model.draftIntentNavigationID == nil)
        #expect(model.windows.destination(in: scene, shortcut: nil, invitation: invitation.id, ready: true) == nil)
        #expect(model.draft.items == [product])
        #expect(model.draft.text == "Falta leche")
        #expect(await credentials.loadInvitation() == invitation)
        #expect(await api.acceptedInvitations == 0)
        #expect(await api.sentBatches.isEmpty)
    }

    @Test("Opening a trusted link before login persists it without accepting a group")
    func invitationBeforeLogin() async throws {
        let api = SharedFlowAPI()
        let credentials = MemorySharedCredentialStore()
        let model = try makeModel(api: api, credentials: credentials)
        await model.load()
        let id = UUID()
        let url = try #require(URL(string: "https://links.test/invite/\(id.uuidString.lowercased())#token=\(String(repeating: "A", count: 43))"))
        await model.receiveInvitation(url)
        #expect(await credentials.loadInvitation()?.id == id)
        #expect(await api.acceptedInvitations == 0)
        #expect(model.group == nil)
    }

    @Test("A link received during startup is persisted before loading completes", .timeLimit(.minutes(1)))
    func invitationDuringStartup() async throws {
        let gate = SharedFlowGate()
        let api = SharedFlowAPI(currentUserGate: gate)
        let credentials = ObservedSharedCredentials(session: api.session)
        let model = try makeModel(api: api, credentials: credentials)
        let loading = Task {
            await model.load()
        }
        await gate.waitUntilReached()
        let invitation = PendingInvitation(id: UUID(), token: String(repeating: "A", count: 43))
        await model.receiveInvitation(invitationURL(invitation))
        let receivedBeforeLoad = await credentials.loadIncomingInvitation()
        await gate.open()
        await loading.value
        try #require(receivedBeforeLoad == invitation)
        await credentials.waitForSavedInvitation(invitation.id)
        #expect(await credentials.loadInvitation() == invitation)
        #expect(model.hasLoaded)
        #expect(await api.acceptedInvitations == 0)
    }

    @Test("A link received while Apple's sheet is active survives login", .timeLimit(.minutes(1)))
    func invitationDuringAppleLogin() async throws {
        let api = SharedFlowAPI()
        let credentials = ObservedSharedCredentials()
        let model = try makeModel(api: api, credentials: credentials)
        await model.load()
        await model.prepareAppleLogin()
        let appleRequest = ASAuthorizationAppleIDProvider().createRequest()
        model.configureAppleRequest(appleRequest)
        let invitation = PendingInvitation(id: UUID(), token: String(repeating: "A", count: 43))
        await model.receiveInvitation(invitationURL(invitation))
        let receivedDuringApple = await credentials.loadIncomingInvitation()
        await model.completeAppleLogin(
            token: "native-fixture", code: "single-use-fixture", returnedState: appleRequest.state, displayName: nil
        )
        try #require(receivedDuringApple == invitation)
        await credentials.waitForSavedInvitation(invitation.id)
        #expect(await credentials.loadInvitation() == invitation)
        #expect(await api.loginRequests == 1)
        #expect(await api.acceptedInvitations == 0)
    }

    @Test("A failed acceptance retains its original link and a newly received link separately", .timeLimit(.minutes(1)))
    func incomingDoesNotReplaceUncertainAcceptance() async throws {
        let gate = SharedFlowGate()
        let api = SharedFlowAPI(acceptanceGate: gate, acceptanceError: .transport)
        let original = PendingInvitation(id: UUID(), token: String(repeating: "A", count: 43))
        let incoming = PendingInvitation(id: UUID(), token: String(repeating: "E", count: 43))
        let credentials = MemorySharedCredentialStore(session: api.session, invitation: original)
        let model = try makeModel(api: api, credentials: credentials)
        await model.load()
        let acceptance = Task {
            await model.acceptInvitation()
        }
        await gate.waitUntilReached()
        await model.receiveInvitation(invitationURL(incoming))
        await gate.open()
        await acceptance.value
        #expect(await credentials.loadInvitation() == original)
        #expect(await credentials.loadIncomingInvitation() == incoming)
        #expect(model.pendingInvitation == original)
        #expect(await api.acceptedInvitations == 1)
    }

    @Test("Promoting a link cannot erase a newer link received during its Keychain save", .timeLimit(.minutes(1)))
    func newerIncomingSurvivesPromotion() async throws {
        let gate = SharedFlowGate()
        let api = SharedFlowAPI()
        let credentials = ObservedSharedCredentials(invitationSaveGate: gate)
        let model = try makeModel(api: api, credentials: credentials)
        await model.load()
        let original = PendingInvitation(id: UUID(), token: String(repeating: "A", count: 43))
        let incoming = PendingInvitation(id: UUID(), token: String(repeating: "E", count: 43))
        let receiving = Task {
            await model.receiveInvitation(invitationURL(original))
        }
        await gate.waitUntilReached()
        await model.receiveInvitation(invitationURL(incoming))
        await gate.open()
        await receiving.value
        #expect(await credentials.loadInvitation() == original)
        #expect(await credentials.loadIncomingInvitation() == incoming)
    }

    @Test("Unknown error bodies retain the original batch intent", arguments: ["invalid_response", "unknown_gateway_error"])
    func unknownRejectionKeepsRetryEnvelope(_ code: String) async throws {
        let error = SharedAPIError.server(
            status: 409,
            code: code,
            requestID: nil,
            retryAfter: nil
        )
        let api = SharedFlowAPI(firstBatchError: error)
        let session = api.session
        let group = try #require(session.user.group)
        let request = AddItemsRequest(
            operationId: UUID(),
            items: [SharedNewItem(name: "Pan", quantity: nil, store: .newName("Día"))]
        )
        let operation = PendingSharedOperation.addItems(
            userID: session.user.id, groupID: group.id, request: request, sourceDraft: ShoppingDraftSnapshot()
        )
        let credentials = MemorySharedCredentialStore(session: session, operation: operation)
        let model = try makeModel(api: api, credentials: credentials)
        await model.load()
        await model.retryPendingOperation()
        try #require(model.pendingOperation == operation)
        #expect(await credentials.loadOperation() == operation)
        await model.retryPendingOperation()
        #expect(await api.sentBatches == [request, request])
        #expect(await credentials.loadOperation() == nil)
    }

    @Test("An unrecognized preview rejection preserves the saved invitation", arguments: [404, 410])
    func unknownPreviewKeepsInvitation(_ status: Int) async throws {
        let error = SharedAPIError.server(
            status: status,
            code: "invalid_response",
            requestID: nil,
            retryAfter: nil
        )
        let api = SharedFlowAPI(previewError: error)
        let invitation = PendingInvitation(id: UUID(), token: String(repeating: "A", count: 43))
        let credentials = MemorySharedCredentialStore(session: api.session, invitation: invitation)
        let model = try makeModel(api: api, credentials: credentials)
        await model.load()
        #expect(await credentials.loadInvitation() == invitation)
        #expect(model.pendingInvitation == invitation)
    }

    private func invitationURL(_ invitation: PendingInvitation) -> URL {
        URL(string: "https://links.test/invite/\(invitation.id.uuidString.lowercased())#token=\(invitation.token)")!
    }

    @Test
    func `A single Add submits the visible draft with exact existing stores without presenting review`() async throws {
        let api = SharedFlowAPI(firstBatchError: nil)
        let pending = try await api.preparePurchaseItems()
        let storeID = try #require(pending.first).storeId
        await api.nameStore(storeID, name: "Día Norte")
        let items = [
            ShoppingDraftItem(name: "Bread", store: "  DÍA   NORTE  "),
            ShoppingDraftItem(name: "Beer", quantity: "2", store: "Día Norte")
        ]
        let model = try makeModel(api: api, credentials: MemorySharedCredentialStore(session: api.session), items: items)
        await model.load()

        await model.addDraftItems()

        let batches = await api.sentBatches
        let request = try #require(batches.first)
        #expect(batches.count == 1)
        #expect(request.items.map(\.name) == ["Bread", "Beer"])
        #expect(request.items.map(\.store) == [.existing(storeID), .existing(storeID)])
        #expect(model.draft.items.isEmpty)
        #expect(model.pendingOperation == nil)
        #expect(!model.isReviewPresented)
        var confirmation = try #require(model.notice)
        confirmation.locale = Locale(identifier: "en")
        #expect(String(localized: confirmation) == "Added 2 products to the list for Día Norte.")
        confirmation.locale = Locale(identifier: "es")
        #expect(String(localized: confirmation) == "Se han añadido 2 productos a la lista de Día Norte.")
    }

    @Test
    func `Manual Add sends only its entered row and retries the same uncertain intent`() async throws {
        let api = SharedFlowAPI()
        let unrelated = ShoppingDraftItem(name: "Coffee", quantity: "1 bag", store: "Aldi")
        let credentials = MemorySharedCredentialStore(session: api.session)
        let model = try makeModel(api: api, credentials: credentials, items: [unrelated])
        await model.load()
        model.draft.beginAddingItem()
        model.draft.editorItem.name = "Bread"
        model.draft.editorItem.quantity = "2"
        model.draft.editorItem.store = "Mercadona"

        await model.addManualItem()

        let original = try #require(model.pendingOperation)
        let first = try #require(await api.sentBatches.first)
        #expect(first.items.map(\.name) == ["Bread"])
        #expect(first.items.map(\.store) == [.newName("Mercadona")])
        #expect(model.draft.items.map(\.name) == ["Coffee", "Bread"])
        #expect(!model.draft.isEditorPresented)
        #expect(await credentials.loadOperation() == original)
        let uncertainNotice = try #require(model.presentedNotice)
        #expect(model.alertNotice == nil)
        #expect(model.pendingAddition?.items.map(\.name) == ["Bread"])
        #expect(uncertainNotice.storeDestination == nil)
        #expect(!model.openNoticeStore(uncertainNotice))
        await model.addManualItem()
        #expect(await api.sentBatches.count == 1)
        #expect(model.pendingOperation == original)

        await model.retryPendingOperation()

        #expect(await api.sentBatches == [first, first])
        #expect(model.draft.items == [unrelated])
        #expect(model.pendingOperation == nil)
        var confirmation = try #require(model.notice)
        confirmation.locale = Locale(identifier: "en")
        #expect(String(localized: confirmation) == "Added 2 Bread to the list for Mercadona.")
        confirmation.locale = Locale(identifier: "es")
        #expect(String(localized: confirmation) == "Se ha añadido 2 Bread a la lista de Mercadona.")
    }

    @Test(arguments: [false, true])
    func `Adding without quantity offers the confirmed new list without opening it automatically`(openList: Bool) async throws {
        let api = SharedFlowAPI(firstBatchError: nil)
        let model = try makeModel(api: api, credentials: MemorySharedCredentialStore(session: api.session))
        await model.load()
        model.draft.beginAddingItem()
        model.draft.editorItem.name = "Hamburguesa"
        model.draft.editorItem.store = "Aldi"

        await model.addManualItem()

        let request = try #require(await api.sentBatches.first)
        #expect(request.items.map(\.quantity) == [nil])
        #expect(model.draft.items.isEmpty)
        #expect(model.pendingOperation == nil)
        var confirmation = try #require(model.notice)
        confirmation.locale = Locale(identifier: "en")
        #expect(String(localized: confirmation) == "Added Hamburguesa to the list for Aldi.")
        confirmation.locale = Locale(identifier: "es")
        #expect(String(localized: confirmation) == "Se ha añadido Hamburguesa a la lista de Aldi.")
        model.draft.editorPresentationDidDismiss()
        let notice = try #require(model.presentedNotice)
        let store = try #require(model.stores.first { $0.name == "Aldi" })
        #expect(model.selectedStoreID == nil)
        if openList {
            #expect(model.openNoticeStore(notice))
            #expect(model.selectedStoreID == store.id)
            await model.loadSelectedStore()
            #expect(model.items.map(\.name) == ["Hamburguesa"])
            #expect(model.items.map(\.storeId) == [store.id])
            #expect(model.storeItemsState == .loaded)
        } else {
            model.dismissPresentedNotice(notice)
            #expect(model.presentedNotice == nil)
            #expect(!model.openNoticeStore(notice))
            #expect(model.selectedStoreID == nil)
        }
        #expect(await api.sentBatches.count == 1)
        #expect(await api.sentPurchases.isEmpty)
    }

    @Test(arguments: [false, true])
    func `Adding a batch names each destination once using the notice language`(storeExists: Bool) async throws {
        let api = SharedFlowAPI(firstBatchError: nil)
        let pending = try await api.preparePurchaseItems()
        let storeID = try #require(pending.first).storeId
        if storeExists {
            await api.nameStore(storeID, name: "Aldi")
        }
        let items = [
            ShoppingDraftItem(name: "Pan", store: "Aldi"),
            ShoppingDraftItem(name: "Leche", quantity: "2 litros", store: "Mercadona"),
            ShoppingDraftItem(name: "Hamburguesa", quantity: "1", store: "ALDI")
        ]
        let model = try makeModel(api: api, credentials: MemorySharedCredentialStore(session: api.session), items: items)
        await model.load()

        await model.addDraftItems()

        let request = try #require(await api.sentBatches.first)
        if storeExists {
            #expect(request.items.map(\.store) == [.existing(storeID), .newName("Mercadona"), .existing(storeID)])
        } else {
            #expect(request.items.map(\.store) == [.newName("Aldi"), .newName("Mercadona"), .newName("ALDI")])
        }
        #expect(model.draft.items.isEmpty)
        #expect(model.pendingOperation == nil)
        var confirmation = try #require(model.notice)
        confirmation.locale = Locale(identifier: "en")
        #expect(String(localized: confirmation) == "Added 3 products to the lists for Aldi and Mercadona.")
        confirmation.locale = Locale(identifier: "es")
        #expect(String(localized: confirmation) == "Se han añadido 3 productos a las listas de Aldi y Mercadona.")
        let notice = try #require(model.presentedNotice)
        #expect(notice.storeDestination == nil)
        #expect(!model.openNoticeStore(notice))
        #expect(model.selectedStoreID == nil)
    }

    @Test
    func `An older identical confirmation and a signed-out confirmation cannot open a store`() async throws {
        let api = SharedFlowAPI(firstBatchError: nil)
        let model = try makeModel(api: api, credentials: MemorySharedCredentialStore(session: api.session))
        await model.load()
        model.draft.beginAddingItem()
        model.draft.editorItem.name = "Hamburguesa"
        model.draft.editorItem.store = "Aldi"
        await model.addManualItem()
        model.draft.editorPresentationDidDismiss()
        let first = try #require(model.presentedNotice)
        try #require(first.storeDestination != nil)
        model.dismissPresentedNotice(first)

        model.draft.beginAddingItem()
        model.draft.editorItem.name = "Hamburguesa"
        model.draft.editorItem.store = "Aldi"
        await model.addManualItem()
        model.draft.editorPresentationDidDismiss()
        let current = try #require(model.presentedNotice)
        try #require(current.message == first.message)
        try #require(current.storeDestination != nil)
        #expect(!model.openNoticeStore(first))
        #expect(model.selectedStoreID == nil)
        #expect(model.presentedNotice == current)

        await model.logout()

        #expect(!model.openNoticeStore(current))
        #expect(model.selectedStoreID == nil)
        #expect(model.session == nil)
        #expect(await api.sentBatches.count == 2)
        #expect(await api.sentPurchases.isEmpty)
    }

    @Test
    func `A confirmed addition does not offer a cached store when the refresh fails`() async throws {
        let api = SharedFlowAPI(firstBatchError: nil)
        let pending = try await api.preparePurchaseItems()
        let storeID = try #require(pending.first).storeId
        await api.nameStore(storeID, name: "Aldi")
        let model = try makeModel(api: api, credentials: MemorySharedCredentialStore(session: api.session))
        await model.load()
        try #require(model.stores.contains { $0.id == storeID })
        await api.setCurrentUserFailure(true)
        model.draft.beginAddingItem()
        model.draft.editorItem.name = "Hamburguesa"
        model.draft.editorItem.store = "Aldi"

        await model.addManualItem()

        #expect(await api.sentBatches.count == 1)
        #expect(model.pendingOperation == nil)
        #expect(model.draft.items.isEmpty)
        let notice = try #require(model.presentedNotice)
        #expect(notice.storeDestination == nil)
        #expect(!model.openNoticeStore(notice))
        #expect(model.selectedStoreID == nil)
    }

    @Test
    func `A restored batch identifies a destination by ID when only draft spellings remain`() async throws {
        let api = SharedFlowAPI(firstBatchError: nil)
        let groupID = try #require(api.session.user.group).id
        let storeID = UUID()
        let items = [
            ShoppingDraftItem(name: "Pan", store: "Aldi"),
            ShoppingDraftItem(name: "Leche", store: "ALDI")
        ]
        let request = AddItemsRequest(
            operationId: UUID(),
            items: items.map { SharedNewItem(name: $0.name, quantity: nil, store: .existing(storeID)) }
        )
        let operation = PendingSharedOperation.addItems(
            userID: api.session.user.id,
            groupID: groupID,
            request: request,
            sourceDraft: ShoppingDraftSnapshot(items: items)
        )
        let credentials = MemorySharedCredentialStore(session: api.session, operation: operation)
        let model = try makeModel(api: api, credentials: credentials, items: items)
        await model.load()
        try #require(model.stores.isEmpty)

        await model.retryPendingOperation()

        #expect(await api.sentBatches == [request])
        #expect(model.draft.items.isEmpty)
        #expect(await credentials.loadOperation() == nil)
        var confirmation = try #require(model.notice)
        confirmation.locale = Locale(identifier: "en")
        #expect(String(localized: confirmation) == "Added 2 products to the list for Aldi.")
        confirmation.locale = Locale(identifier: "es")
        #expect(String(localized: confirmation) == "Se han añadido 2 productos a la lista de Aldi.")
    }

    @Test
    func `An invalid manual Add retains editable fields without submitting another draft row`() async throws {
        let api = SharedFlowAPI(firstBatchError: nil)
        let other = ShoppingDraftItem(name: "Coffee", store: "Aldi")
        let model = try makeModel(api: api, credentials: MemorySharedCredentialStore(session: api.session), items: [other])
        await model.load()
        model.draft.beginAddingItem()
        model.draft.editorItem.name = "Bread"

        await model.addManualItem()

        #expect(await api.sentBatches.isEmpty)
        #expect(model.draft.items == [other])
        #expect(model.draft.isEditorPresented)
        #expect(model.draft.editorItem.name == "Bread")
        #expect(model.draft.editorError != nil)
    }

    @Test
    func `Ambiguous exact store names require one explicit choice before Add`() async throws {
        let api = SharedFlowAPI(firstBatchError: nil)
        let pending = try await api.preparePurchaseItems()
        let firstID = try #require(pending.first).storeId
        let secondID = try #require(pending.last).storeId
        await api.nameStore(firstID, name: "Aldi")
        await api.nameStore(secondID, name: "ALDI")
        let item = ShoppingDraftItem(name: "Bread", store: "aldi")
        let model = try makeModel(api: api, credentials: MemorySharedCredentialStore(session: api.session), items: [item])
        await model.load()

        await model.addDraftItems()

        #expect(await api.sentBatches.isEmpty)
        #expect(model.draft.items == [item])
        #expect(!model.isReviewPresented)
        try #require(model.storeChoices.count == 1)
        model.storeChoices[0].selection = secondID.uuidString
        await model.addDraftItems()

        let request = try #require(await api.sentBatches.first)
        #expect(request.items.map(\.store) == [.existing(secondID)])
        #expect(model.draft.items.isEmpty)
    }

    private func makeModel(
        api: SharedFlowAPI,
        credentials: any SharedCredentialStoring,
        items: [ShoppingDraftItem] = [],
        speech: any SpeechCapturing = UnavailableSpeechCapture(),
        interpreter: any DraftInterpreting = UnavailableDraftInterpreter(),
        persistence: any DraftPersisting = MemoryDraftPersistence(),
        appleLoginDate: @escaping @MainActor () -> Date = { Date() }
    ) throws -> SharedShoppingViewModel {
        SharedShoppingViewModel(
            api: api,
            configuration: try SharedAPIConfiguration(
                baseURL: "https://api.test",
                invitationOrigin: "https://links.test"
            ),
            credentials: credentials,
            draft: ShoppingDraftViewModel(
                interpreter: interpreter,
                speech: UnavailableSpeechCapture(),
                persistence: persistence,
                initialDraft: ShoppingDraftSnapshot(items: items)
            ),
            storeQuery: StoreQueryViewModel(speech: speech),
            appleLoginDate: appleLoginDate
        )
    }
}

extension SharedShoppingViewModelTests {
    @Test(arguments: [false, true])
    func `A cold shortcut restores the local draft without making API requests`(signedIn: Bool) async throws {
        let api = SharedFlowAPI()
        let credentials = MemorySharedCredentialStore(session: signedIn ? api.session : nil)
        let existing = ShoppingDraftItem(name: "pan corregido", quantity: "2 barras", store: "Día")
        let persistence = MemoryDraftPersistence()
        try await persistence.save(ShoppingDraftSnapshot(text: "falta café", items: [existing]))
        let model = try makeIntentModel(api: api, credentials: credentials, persistence: persistence)
        let request = ShoppingDraftItem(name: "leche", quantity: "1 litro", store: "Aldi")

        #expect(try await model.addDraftItemFromIntent(request))
        #expect(try await model.addDraftItemFromIntent(request) == false)

        #expect(model.draft.items == [existing, request])
        #expect(model.draft.text == "falta café")
        #expect(try await persistence.load()?.items == [existing, request])
        #expect(model.session == (signedIn ? api.session : nil))
        #expect(model.draftIntentNavigationID != nil)
        #expect(await api.requestCount == 0)
        #expect(await credentials.loadOperation() == nil)
    }

    @Test(.timeLimit(.minutes(1)))
    func `A shortcut persists while the initial session refresh is still waiting for the network`() async throws {
        let gate = SharedFlowGate()
        let api = SharedFlowAPI(currentUserGate: gate)
        let persistence = MemoryDraftPersistence()
        let model = try makeIntentModel(
            api: api,
            credentials: MemorySharedCredentialStore(session: api.session),
            persistence: persistence
        )
        let loading = Task { await model.load() }
        await gate.waitUntilReached()
        #expect(model.isBusy)
        #expect(!model.hasLoaded)
        let request = ShoppingDraftItem(name: "leche", store: "Aldi")

        #expect(try await model.addDraftItemFromIntent(request))

        #expect(try await persistence.load()?.items == [request])
        #expect(model.draft.items == [request])
        #expect(model.draftIntentNavigationID != nil)
        #expect(await api.requestCount == 1)
        #expect(model.isBusy)
        await gate.open()
        await loading.value
        #expect(model.draft.items == [request])
        #expect(await api.sentBatches.isEmpty)
    }

    @Test(arguments: [false, true])
    func `A restored pending batch blocks shortcut additions before any network request`(
        sharedAddition: Bool
    ) async throws {
        let api = SharedFlowAPI()
        let existing = ShoppingDraftItem(name: "pan", quantity: "2", store: "Aldi")
        let snapshot = ShoppingDraftSnapshot(text: "borrador pendiente", items: [existing])
        let operation = PendingSharedOperation.addItems(
            userID: api.session.user.id,
            groupID: try #require(api.session.user.group).id,
            request: AddItemsRequest(
                operationId: UUID(),
                items: [SharedNewItem(name: "pan", quantity: "2", store: .newName("Aldi"))]
            ),
            sourceDraft: snapshot
        )
        let credentials = MemorySharedCredentialStore(session: api.session, operation: operation)
        let persistence = MemoryDraftPersistence()
        try await persistence.save(snapshot)
        let model = try makeIntentModel(api: api, credentials: credentials, persistence: persistence)

        await #expect(throws: DraftIntentError.busy) {
            let product = ShoppingDraftItem(name: "leche", store: "Lidl")
            if sharedAddition {
                _ = try await model.addShoppingItemFromIntent(product)
            } else {
                try await model.addDraftItemFromIntent(product)
            }
        }

        #expect(model.pendingOperation == operation)
        #expect(await credentials.loadOperation() == operation)
        #expect(model.draft.items == [existing])
        #expect(model.draft.text == "borrador pendiente")
        #expect(try await persistence.load() == snapshot)
        #expect(model.draftIntentNavigationID == nil)
        #expect(await api.requestCount == 0)
    }

    @Test
    func `A credential restoration failure blocks shortcuts without changing saved draft or session`() async throws {
        let api = SharedFlowAPI()
        let credentials = ObservedSharedCredentials(session: api.session, failsLoading: true)
        let existing = ShoppingDraftItem(name: "pan", store: "Aldi")
        let snapshot = ShoppingDraftSnapshot(text: "compra sin terminar", items: [existing])
        let persistence = MemoryDraftPersistence()
        try await persistence.save(snapshot)
        let model = try makeIntentModel(api: api, credentials: credentials, persistence: persistence)

        await #expect(throws: DraftIntentError.storageUnavailable) {
            try await model.addDraftItemFromIntent(ShoppingDraftItem(name: "leche", store: "Lidl"))
        }

        #expect(model.draft.items == [existing])
        #expect(try await persistence.load() == snapshot)
        #expect(await credentials.base.loadSession() == api.session)
        #expect(model.draftIntentNavigationID == nil)
        #expect(await api.requestCount == 0)
    }

    private func makeIntentModel(
        api: SharedFlowAPI,
        credentials: any SharedCredentialStoring,
        persistence: any DraftPersisting
    ) throws -> SharedShoppingViewModel {
        SharedShoppingViewModel(
            api: api,
            configuration: try SharedAPIConfiguration(baseURL: "https://api.test", invitationOrigin: "https://links.test"),
            credentials: credentials,
            draft: ShoppingDraftViewModel(
                interpreter: UnavailableDraftInterpreter(),
                speech: UnavailableSpeechCapture(),
                persistence: persistence
            ),
            storeQuery: StoreQueryViewModel(speech: UnavailableSpeechCapture())
        )
    }
}

extension SharedShoppingViewModelTests {
    @Test
    func `An exact store shortcut adds only its product and offers the confirmed list`() async throws {
        let api = SharedFlowAPI(firstBatchError: nil)
        let storeID = try await prepareShortcutStores(api)
        let credentials = MemorySharedCredentialStore(session: api.session)
        let existing = ShoppingDraftItem(name: "pan corregido", quantity: "2 barras", store: "")
        let persistence = MemoryDraftPersistence()
        try await persistence.save(ShoppingDraftSnapshot(text: "  falta revisar el café\n", items: [existing]))
        let model = try makeIntentModel(api: api, credentials: credentials, persistence: persistence)
        let product = ShoppingDraftItem(name: "leche", quantity: "2 litros", store: " aldi ")

        #expect(try await model.addShoppingItemFromIntent(product) == .added(storeName: "Aldi"))

        let batches = await api.sentBatches
        try #require(batches.count == 1)
        #expect(batches[0].operationId == product.id)
        #expect(batches[0].items == [SharedNewItem(name: "leche", quantity: "2 litros", store: .existing(storeID))])
        #expect(model.draft.items == [existing])
        #expect(model.draft.text == "  falta revisar el café\n")
        let saved = try #require(try await persistence.load())
        #expect(saved.items == [existing])
        #expect(saved.text == "  falta revisar el café\n")
        #expect(model.pendingOperation == nil)
        #expect(await credentials.loadOperation() == nil)
        let notice = try #require(model.presentedNotice)
        #expect(notice.storeDestination?.storeID == storeID)
        #expect(model.openNoticeStore(notice))
        #expect(model.selectedStoreID == storeID)
        #expect(await api.sentBatches.count == 1)
    }

    @Test(arguments: [false, true])
    func `Unknown or ambiguous shortcut stores retain the product for review without submitting`(
        ambiguous: Bool
    ) async throws {
        let api = SharedFlowAPI(firstBatchError: nil)
        let firstStoreID = try await prepareShortcutStores(api, ambiguous: ambiguous)
        let persistence = MemoryDraftPersistence()
        let model = try makeIntentModel(
            api: api,
            credentials: MemorySharedCredentialStore(session: api.session),
            persistence: persistence
        )
        let product = ShoppingDraftItem(name: "leche", quantity: "2", store: ambiguous ? "ALDI" : "Al")

        #expect(try await model.addShoppingItemFromIntent(product) == .savedToDraft)

        #expect(model.draft.items == [product])
        #expect(try await persistence.load()?.items == [product])
        #expect(await api.sentBatches.isEmpty)
        #expect(model.pendingOperation == nil)
        #expect(model.presentedNotice?.storeDestination == nil)
        #expect(model.draftIntentNavigationID != nil)
        let secondStoreID = try #require(await api.purchaseItems.last).storeId
        await api.nameStore(secondStoreID, name: "Mercadona")
        await api.nameStore(firstStoreID, name: product.store)

        #expect(try await model.addShoppingItemFromIntent(product) == .alreadyProcessed)
        #expect(await api.sentBatches.isEmpty)
        #expect(model.draft.items == [product])
    }

    @Test(arguments: ShortcutConnectionFailure.allCases)
    func `Missing access or a failed lookup saves the shortcut without claiming a shared addition`(
        failure: ShortcutConnectionFailure
    ) async throws {
        let api = SharedFlowAPI(firstBatchError: nil)
        _ = try await prepareShortcutStores(api)
        if failure == .sessionLookup {
            await api.setCurrentUserFailure(true)
        }
        if failure == .storeLookup {
            await api.configureStores(error: .transport)
        }
        let credentials = MemorySharedCredentialStore(session: failure == .signedOut ? nil : api.session)
        let persistence = MemoryDraftPersistence()
        let model = try makeIntentModel(api: api, credentials: credentials, persistence: persistence)
        let product = ShoppingDraftItem(name: "leche", store: "Aldi")

        #expect(try await model.addShoppingItemFromIntent(product) == .savedToDraft)

        #expect(model.draft.items == [product])
        #expect(try await persistence.load()?.items == [product])
        #expect(await api.sentBatches.isEmpty)
        #expect(await credentials.loadOperation() == nil)
        #expect(model.presentedNotice?.storeDestination == nil)
        if failure == .signedOut {
            #expect(await api.requestCount == 0)
        }
    }

    @Test(.timeLimit(.minutes(1)))
    func `A shortcut overlapping cold UI loading creates one submission after session verification`() async throws {
        let gate = SharedFlowGate()
        let api = SharedFlowAPI(currentUserGate: gate, firstBatchError: nil)
        let storeID = try await prepareShortcutStores(api)
        let persistence = MemoryDraftPersistence()
        let model = try makeIntentModel(
            api: api,
            credentials: MemorySharedCredentialStore(session: api.session),
            persistence: persistence
        )
        let loading = Task { await model.load() }
        await gate.waitUntilReached()
        let product = ShoppingDraftItem(name: "leche", store: "Aldi")
        let adding = Task { try await model.addShoppingItemFromIntent(product) }
        for await ids in Observations({ model.draft.items.map(\.id) }) {
            if ids.contains(product.id) {
                break
            }
        }
        #expect(await api.sentBatches.isEmpty)
        await gate.open()
        await loading.value

        #expect(try await adding.value == .added(storeName: "Aldi"))

        let batches = await api.sentBatches
        try #require(batches.count == 1)
        #expect(batches[0].items == [SharedNewItem(name: "leche", quantity: nil, store: .existing(storeID))])
        #expect(model.draft.items.isEmpty)
        #expect(model.pendingOperation == nil)
        #expect(!model.isBusy)
    }

    @Test(arguments: [false, true])
    func `An uncertain shortcut result retries its original envelope and preserves unrelated work`(
        serverConfirmed: Bool
    ) async throws {
        let api = SharedFlowAPI(firstBatchError: serverConfirmed ? nil : .transport)
        let storeID = try await prepareShortcutStores(api)
        let credentials = ObservedSharedCredentials(session: api.session, failsClearingOperation: serverConfirmed)
        let existing = ShoppingDraftItem(name: "pan corregido", quantity: "3", store: "Mercadona")
        let persistence = MemoryDraftPersistence()
        try await persistence.save(ShoppingDraftSnapshot(text: "revisar fruta", items: [existing]))
        let model = try makeIntentModel(api: api, credentials: credentials, persistence: persistence)
        let product = ShoppingDraftItem(name: "leche", quantity: "2", store: "Aldi")

        await #expect(throws: ShoppingIntentError.needsReview) {
            try await model.addShoppingItemFromIntent(product)
        }

        let original = try #require(model.pendingOperation)
        let firstRequest = try #require(await api.sentBatches.first)
        #expect(firstRequest.operationId == product.id)
        #expect(firstRequest.items == [SharedNewItem(name: "leche", quantity: "2", store: .existing(storeID))])
        #expect(await credentials.loadOperation() == original)
        #expect(model.draft.items == (serverConfirmed ? [existing] : [existing, product]))
        #expect(model.presentedNotice?.storeDestination == nil)
        await credentials.allowOperationClearing()
        await model.retryPendingOperation()

        #expect(await api.sentBatches == [firstRequest, firstRequest])
        #expect(model.pendingOperation == nil)
        #expect(await credentials.loadOperation() == nil)
        #expect(model.draft.items == [existing])
        #expect(model.draft.text == "revisar fruta")
        #expect(try await persistence.load()?.items == [existing])
    }

    @Test
    func `A confirmed shortcut identity survives relaunch while a new identity may add the same product`() async throws {
        let api = SharedFlowAPI(firstBatchError: nil)
        _ = try await prepareShortcutStores(api)
        let credentials = MemorySharedCredentialStore(session: api.session)
        let persistence = MemoryDraftPersistence()
        let model = try makeIntentModel(api: api, credentials: credentials, persistence: persistence)
        let first = ShoppingDraftItem(name: "leche", quantity: "2", store: "Aldi")
        #expect(try await model.addShoppingItemFromIntent(first) == .added(storeName: "Aldi"))
        let reopened = try makeIntentModel(api: api, credentials: credentials, persistence: persistence)

        #expect(try await reopened.addShoppingItemFromIntent(first) == .alreadyProcessed)
        #expect(await api.sentBatches.count == 1)
        let second = ShoppingDraftItem(name: "leche", quantity: "2", store: "Aldi")
        #expect(try await reopened.addShoppingItemFromIntent(second) == .added(storeName: "Aldi"))

        let batches = await api.sentBatches
        try #require(batches.count == 2)
        #expect(batches[0].operationId != batches[1].operationId)
        #expect(batches[0].items == batches[1].items)
        #expect(reopened.draft.items.isEmpty)
        #expect(try await persistence.load()?.items.isEmpty == true)
    }

    @Test(.timeLimit(.minutes(1)))
    func `An in flight shortcut locks concurrent shortcut and UI submissions`() async throws {
        let api = SharedFlowAPI(firstBatchError: nil)
        _ = try await prepareShortcutStores(api)
        let gate = SharedFlowGate()
        await api.configureBatch(gate: gate)
        let model = try makeIntentModel(
            api: api,
            credentials: MemorySharedCredentialStore(session: api.session),
            persistence: MemoryDraftPersistence()
        )
        let first = ShoppingDraftItem(name: "leche", store: "Aldi")
        let adding = Task { try await model.addShoppingItemFromIntent(first) }
        await gate.waitUntilReached()

        #expect(model.draftIsLocked)
        #expect(!model.canMutate)
        await model.addDraftItems()
        await #expect(throws: DraftIntentError.busy) {
            try await model.addDraftItemFromIntent(ShoppingDraftItem(name: "arroz", store: "Aldi"))
        }
        await #expect(throws: DraftIntentError.busy) {
            try await model.addShoppingItemFromIntent(ShoppingDraftItem(name: "arroz", store: "Aldi"))
        }
        #expect(await api.sentBatches.count == 1)
        await gate.open()
        #expect(try await adding.value == .added(storeName: "Aldi"))

        #expect(await api.sentBatches.count == 1)
        #expect(model.draft.items.isEmpty)
        #expect(!model.draftIsLocked)
    }

    @Test(.timeLimit(.minutes(1)))
    func `Cancelling a shortcut during store lookup preserves its draft without submitting`() async throws {
        let api = SharedFlowAPI(firstBatchError: nil)
        _ = try await prepareShortcutStores(api)
        let credentials = MemorySharedCredentialStore(session: api.session)
        let persistence = MemoryDraftPersistence()
        let model = try makeIntentModel(api: api, credentials: credentials, persistence: persistence)
        await model.load()
        let gate = SharedFlowGate()
        await api.configureStores(gate: gate)
        let product = ShoppingDraftItem(name: "leche", store: "Aldi")
        let adding = Task { try await model.addShoppingItemFromIntent(product) }
        await gate.waitUntilReached()

        adding.cancel()
        await gate.open()
        await #expect(throws: CancellationError.self) {
            try await adding.value
        }

        #expect(await api.sentBatches.isEmpty)
        #expect(await credentials.loadOperation() == nil)
        #expect(model.pendingOperation == nil)
        #expect(model.draft.items == [product])
        #expect(try await persistence.load()?.items == [product])
        #expect(!model.isBusy)
        #expect(!model.draftIsLocked)
        #expect(model.presentedNotice?.storeDestination == nil)
    }

    private func prepareShortcutStores(_ api: SharedFlowAPI, ambiguous: Bool = false) async throws -> UUID {
        let pending = try await api.preparePurchaseItems()
        let first = try #require(pending.first).storeId
        let second = try #require(pending.last).storeId
        await api.nameStore(first, name: "Aldi")
        await api.nameStore(second, name: ambiguous ? "ALDI" : "Mercadona")
        return first
    }
}

enum ShortcutConnectionFailure: CaseIterable {
    case signedOut, sessionLookup, storeLookup
}

private actor SharedFlowAPI: SharedShoppingAPI, SharedAccountDeletionAPI {
    private var remotelyDeleted = false
    private var remoteDeletionCheckFails = false
    private var deletionState: SharedDeletionStatus.State?
    private var deletionStatusError: SharedAPIError?
    private var deletionStatusGate: SharedFlowGate?
    private(set) var deletionRequests = 0
    private(set) var deletionStatusRequests = 0
    private(set) var deletionChallengeRequests = 0

    func configureDeletion(
        state: SharedDeletionStatus.State,
        error: SharedAPIError? = nil,
        gate: SharedFlowGate? = nil
    ) {
        deletionState = state
        deletionStatusError = error
        deletionStatusGate = gate
    }
    func failRemoteDeletionCheck(_ fails: Bool) { remoteDeletionCheckFails = fails }
    func confirmRemoteDeletion() { remotelyDeleted = true }
    func deletionSessionStatus(token: String) throws -> Bool {
        if remoteDeletionCheckFails {
            throw SharedAPIError.transport
        }
        return remotelyDeleted
    }
    func deletionPreview(token: String) throws -> SharedDeletionPreview {
        guard deletionState != nil else { throw SharedAPIError.configuration }
        return SharedDeletionPreview(
            revision: "delete-current-account",
            groups: [],
            ownContentCount: 0,
            legacyContentCount: 0
        )
    }
    func deletionChallenge(_ request: SharedDeletionPreparation, token: String) throws -> SharedChallenge {
        guard deletionState != nil else { throw SharedAPIError.configuration }
        deletionChallengeRequests += 1
        return SharedChallenge(id: UUID(), nonce: "delete-current-account", expiresAt: .distantFuture)
    }
    func deleteAccount(_ request: SharedDeletionRequest, token: String) throws -> SharedDeletionStatus {
        guard deletionState != nil else { throw SharedAPIError.configuration }
        deletionRequests += 1
        deletionState = .accepted
        return SharedDeletionStatus(operationId: request.operationId, status: .accepted)
    }
    func deletionStatus(_ receipt: SharedDeletionReceipt) async throws -> SharedDeletionStatus {
        guard let deletionState else { throw SharedAPIError.configuration }
        deletionStatusRequests += 1
        await deletionStatusGate?.pause()
        if let deletionStatusError {
            throw deletionStatusError
        }
        return SharedDeletionStatus(operationId: receipt.operationId, status: deletionState)
    }
    func cancelDeletion(_ receipt: SharedDeletionReceipt) throws -> SharedDeletionStatus {
        guard let deletionState else { throw SharedAPIError.configuration }
        if deletionState == .prepared {
            self.deletionState = .cancelled
        }
        return SharedDeletionStatus(operationId: receipt.operationId, status: self.deletionState ?? deletionState)
    }
    func claimAdministration(_ request: ResolveGroupTransferRequest, groupID: UUID, token: String) throws -> SharedGroup {
        throw SharedAPIError.configuration
    }

    func groupMembers(groupID: UUID, token: String) async throws -> [SharedGroupMember] {
        throw SharedAPIError.configuration
    }
    func groupAdministration(groupID: UUID, token: String) async throws -> SharedGroupAdministration {
        throw SharedAPIError.configuration
    }
    func proposeTransfer(
        _ request: ProposeGroupTransferRequest,
        groupID: UUID,
        token: String
    ) async throws -> SharedGroupTransferResult {
        throw SharedAPIError.configuration
    }
    func resolveTransfer(
        _ request: ResolveGroupTransferRequest,
        groupID: UUID,
        transferID: UUID,
        action: SharedGroupTransferAction,
        token: String
    ) async throws -> SharedGroupTransferResult {
        throw SharedAPIError.configuration
    }
    func leaveGroup(_ request: LeaveGroupRequest, groupID: UUID, token: String) async throws -> SharedGroupDeparture {
        throw SharedAPIError.configuration
    }
    let session: SharedSession
    private(set) var requestCount = 0
    private(set) var sentBatches: [AddItemsRequest] = []
    private var batchResults: [UUID: [SharedItem]] = [:]
    private var batchGate: SharedFlowGate?
    private(set) var createdGroups = 0
    private(set) var loginRequests = 0
    private(set) var challengeRequests = 0
    private var challengeResult: SharedChallenge?
    private var challengeError: SharedAPIError?
    private var challengeGate: SharedFlowGate?
    private(set) var acceptedInvitations = 0
    let currentUserGate: SharedFlowGate?
    private(set) var sentItemChanges: [SharedItemChangeRequest] = []
    private var itemChangeResult: SharedItem?
    private var changeError: SharedAPIError? = .transport
    private var changeRefreshFails = false

    func configureBatch(gate: SharedFlowGate) {
        batchGate = gate
    }

    func configureItemChange(error: SharedAPIError?, refreshFails: Bool = false) {
        changeError = error
        changeRefreshFails = refreshFails
    }

    func changeItem(_ request: SharedItemChangeRequest, item: SharedItem, token: String) async throws -> SharedItem {
        requestCount += 1
        sentItemChanges.append(request)
        if case .server = changeError {
            if purchaseItems.contains(where: { $0.id == item.id }) {
                changeFirstPurchaseItem()
            }
            throw try #require(changeError)
        }
        if let itemChangeResult {
            return itemChangeResult
        }
        let replacement = request.replacement
        let store: UUID
        if case .existing(let id) = replacement?.store {
            store = id
        } else {
            store = item.storeId
        }
        let result = SharedItem(
            id: item.id,
            groupId: item.groupId,
            storeId: store,
            name: replacement?.name ?? item.name,
            quantity: replacement == nil ? item.quantity : replacement?.quantity,
            status: replacement == nil ? "cancelled" : "pending",
            version: item.version + 1,
            createdBy: item.createdBy,
            createdAt: item.createdAt,
            purchasedBy: nil,
            purchasedAt: nil
        )
        purchaseItems.removeAll { $0.id == item.id }
        if result.status == "pending" {
            purchaseItems.append(result)
        }
        itemChangeResult = result
        // Simulate loss AFTER committing the change. Retry returns the original receipt.
        if let changeError {
            throw changeError
        }
        return result
    }

    private(set) var sentPurchases: [FinalizePurchaseRequest] = []
    private(set) var purchaseItems: [SharedItem] = []
    var purchaseError: SharedAPIError? = .transport
    private var hideStoresAfterPurchaseConflict = false
    private var failRefreshAfterPurchase = false
    private var pendingItemsGate: SharedFlowGate?
    private var pendingItemsError: SharedAPIError?
    private var pendingItemsCancelled = false
    private var emptyPendingItems = false
    private var failCurrentUser = false
    private var readError: SharedAPIError?
    private var readsAreCancelled = false
    private var hasNoMemberships = false

    func setReadError(_ error: SharedAPIError?) {
        readError = error
    }

    func cancelReads() {
        readsAreCancelled = true
    }

    func configureEmptyMemberships() {
        hasNoMemberships = true
    }

    func configurePendingItems(
        gate: SharedFlowGate? = nil,
        error: SharedAPIError? = nil,
        empty: Bool = false,
        cancelled: Bool = false
    ) {
        pendingItemsGate = gate
        pendingItemsError = error
        emptyPendingItems = empty
        pendingItemsCancelled = cancelled
    }

    func setCurrentUserFailure(_ fails: Bool) {
        failCurrentUser = fails
    }

    private var retainedStores = Set<UUID>()

    func allowPurchase(keepingStores: Bool) {
        if keepingStores { retainedStores = Set(purchaseItems.map(\.storeId)) }
        purchaseError = nil
    }

    func allowPurchaseButFailRefresh() {
        purchaseError = nil
        failRefreshAfterPurchase = true
    }

    func preparePurchaseItems(count: Int = 5) throws -> [SharedItem] {
        let groupID = try #require(session.user.group).id
        let firstStore = UUID()
        let secondStore = UUID()
        purchaseItems = (0...count).map { index in
            SharedItem(
                id: UUID(),
                groupId: groupID,
                storeId: index < count ? firstStore : secondStore,
                name: "Producto \(index)",
                quantity: nil,
                status: "pending",
                version: 1,
                createdBy: session.user.id,
                createdAt: .distantPast,
                purchasedBy: nil,
                purchasedAt: nil
            )
        }
        return purchaseItems
    }

    func removeFirstPurchaseItem() {
        purchaseItems.removeFirst()
    }

    func rejectPurchaseWithRemovedResult() {
        purchaseError = .server(status: 410, code: "result_removed", requestID: UUID(), retryAfter: nil)
    }

    func rejectPurchaseWithConflict(removingStore: Bool = false) {
        hideStoresAfterPurchaseConflict = removingStore
        changeFirstPurchaseItem()
        purchaseError = .server(
            status: 409,
            code: "item_conflict",
            requestID: UUID(),
            retryAfter: nil
        )
    }

    func changeFirstPurchaseItem(quantity: String? = nil) {
        guard let item = purchaseItems.first else { return }
        purchaseItems[0] = SharedItem(
            id: item.id,
            groupId: item.groupId,
            storeId: item.storeId,
            name: "Editado por otra persona",
            quantity: quantity ?? item.quantity,
            status: "pending",
            version: 2,
            createdBy: item.createdBy,
            createdAt: item.createdAt,
            purchasedBy: nil,
            purchasedAt: nil
        )
    }

    func finalizePurchase(
        _ request: FinalizePurchaseRequest,
        groupID: UUID,
        token: String
    ) async throws -> PurchaseResult {
        requestCount += 1
        sentPurchases.append(request)
        if sentPurchases.count == 1, let purchaseError {
            throw purchaseError
        }
        let date = Date(timeIntervalSince1970: 1_800_000_000)
        let ids = Set(request.items.map(\.id))
        let bought = purchaseItems.filter { ids.contains($0.id) }.map { item in
            SharedItem(
                id: item.id,
                groupId: item.groupId,
                storeId: item.storeId,
                name: item.name,
                quantity: item.quantity,
                status: "purchased",
                version: item.version + 1,
                createdBy: item.createdBy,
                createdAt: item.createdAt,
                purchasedBy: session.user.id,
                purchasedAt: date
            )
        }
        purchaseItems.removeAll { ids.contains($0.id) }
        return PurchaseResult(items: bought, confirmedAt: date)
    }

    let acceptanceGate: SharedFlowGate?
    let acceptanceError: SharedAPIError?
    let firstBatchError: SharedAPIError?
    var failThirdBatch = false
    func interruptSecondPart() { failThirdBatch = true }
    let previewError: SharedAPIError

    init(
        currentUserGate: SharedFlowGate? = nil,
        acceptanceGate: SharedFlowGate? = nil,
        acceptanceError: SharedAPIError? = nil,
        firstBatchError: SharedAPIError? = .transport,
        previewError: SharedAPIError = .transport
    ) {
        self.currentUserGate = currentUserGate
        self.acceptanceGate = acceptanceGate
        self.acceptanceError = acceptanceError
        self.firstBatchError = firstBatchError
        self.previewError = previewError
        let userID = UUID()
        let group = SharedGroup(
            id: UUID(),
            name: "Casa",
            creatorUserId: userID,
            createdAt: .distantPast
        )
        session = SharedSession(
            accessToken: String(repeating: "A", count: 43),
            tokenType: "Bearer",
            expiresAt: .distantFuture,
            user: SharedUser(id: userID, displayName: nil, group: group)
        )
    }

    func configureChallenge(
        _ result: SharedChallenge? = nil,
        gate: SharedFlowGate? = nil,
        error: SharedAPIError? = nil
    ) {
        challengeResult = result
        challengeGate = gate
        challengeError = error
    }

    func createChallenge() async throws -> SharedChallenge {
        requestCount += 1
        challengeRequests += 1
        let result = challengeResult ?? SharedChallenge(
            id: UUID(),
            nonce: String(repeating: "A", count: 43),
            expiresAt: .distantFuture
        )
        let error = challengeError
        await challengeGate?.pause()
        if let error {
            throw error
        }
        return result
    }

    func loginWithApple(_ request: AppleLoginRequest) async throws -> SharedSession {
        requestCount += 1
        loginRequests += 1
        return session
    }

    func groups(token: String) async throws -> [SharedGroup] {
        hasNoMemberships ? [] : session.user.group.map { [$0] } ?? []
    }

    func currentUser(token: String) async throws -> SharedUser {
        requestCount += 1
        await currentUserGate?.pause()
        if readsAreCancelled {
            throw CancellationError()
        }
        if let readError {
            throw readError
        }
        if failCurrentUser || (changeRefreshFails && !sentItemChanges.isEmpty) || (failRefreshAfterPurchase && !sentPurchases.isEmpty) {
            throw SharedAPIError.transport
        }
        var user = session.user
        user.accountCapabilities = try SharedAccountCapabilities(
            membershipCount: hasNoMemberships || user.group == nil ? 0 : 1,
            canCreateGroup: true,
            canJoinGroup: true,
            limits: SharedAccountLimits(groupsPerAccount: SharedResourceLimit(maximum: 3, enforced: true))
        )
        return user
    }
    func logout(token: String) async throws {
        requestCount += 1
    }

    func createGroup(_ request: CreateGroupRequest, token: String) async throws -> SharedGroup {
        requestCount += 1
        createdGroups += 1
        return try #require(session.user.group)
    }

    private var storeNames: [UUID: String] = [:]
    private var storesGate: SharedFlowGate?
    private var storesError: SharedAPIError?

    func configureStores(gate: SharedFlowGate? = nil, error: SharedAPIError? = nil) {
        storesGate = gate
        storesError = error
    }

    func nameStore(_ id: UUID, name: String) {
        storeNames[id] = name
    }

    func stores(groupID: UUID, token: String) async throws -> [SharedStore] {
        requestCount += 1
        await storesGate?.pause()
        if let storesError {
            throw storesError
        }
        if hideStoresAfterPurchaseConflict, !sentPurchases.isEmpty {
            return []
        }
        return try Set(purchaseItems.map(\.storeId)).union(retainedStores).map { id in
            let count = purchaseItems.filter { $0.storeId == id && $0.status == "pending" }.count
            return SharedStore(
                id: id,
                groupId: groupID,
                name: storeNames[id] ?? "Tienda",
                state: try SharedStoreState(
                    archivedAt: nil,
                    pendingItemCount: count,
                    capabilities: SharedStoreCapabilities(canAddItems: count < 50, canArchive: false, canRestore: false)
                )
            )
        }
    }
    func archivedStores(groupID: UUID, token: String) async throws -> [SharedStore] { [] }
    func groupCapacity(groupID: UUID, token: String) async throws -> SharedGroupCapacity {
        let count = Set(purchaseItems.map(\.storeId)).union(retainedStores).count
        return try SharedGroupCapacity(
            groupId: groupID,
            capacityOwnerUserId: session.user.id,
            activeStoreCount: count,
            limits: SharedStoreLimits(
                storesPerGroup: SharedResourceLimit(maximum: 3, enforced: true),
                pendingItemsPerStore: SharedResourceLimit(maximum: 50, enforced: true)
            ),
            canCreateStore: count < 3
        )
    }
    func changeStoreState(
        _ request: ChangeStoreStateRequest,
        groupID: UUID,
        storeID: UUID,
        action: SharedStoreAction,
        token: String
    ) async throws -> SharedStore {
        throw SharedAPIError.configuration
    }
    func createInvitation(groupID: UUID, token: String) async throws -> CreatedInvitation {
        requestCount += 1
        throw SharedAPIError.transport
    }
    func invitations(groupID: UUID, token: String) async throws -> [SharedInvitation] {
        requestCount += 1
        return []
    }
    func revokeInvitation(groupID: UUID, invitationID: UUID, token: String) async throws {
        requestCount += 1
    }
    func previewInvitation(_ invitation: PendingInvitation, token: String) async throws -> InvitationPreview {
        requestCount += 1
        throw previewError
    }
    func acceptInvitation(_ invitation: PendingInvitation, token: String) async throws -> SharedGroup {
        requestCount += 1
        acceptedInvitations += 1
        await acceptanceGate?.pause()
        if let acceptanceError {
            throw acceptanceError
        }
        return try #require(session.user.group)
    }

    func addItems(_ request: AddItemsRequest, groupID: UUID, token: String) async throws -> [SharedItem] {
        requestCount += 1
        sentBatches.append(request)
        if failThirdBatch && sentBatches.count == 3 { throw SharedAPIError.transport }
        await batchGate?.pause()
        if sentBatches.count == 1, let firstBatchError {
            throw firstBatchError
        }
        if let result = batchResults[request.operationId] {
            return result
        }
        let result = request.items.map { item in
            let storeID: UUID
            switch item.store {
            case .existing(let id):
                storeID = id
            case .newName(let name):
                if let existing = storeNames.first(where: { $0.value.caseInsensitiveCompare(name) == .orderedSame }) {
                    storeID = existing.key
                } else {
                    storeID = UUID()
                    storeNames[storeID] = name
                }
            }
            return SharedItem(
                id: UUID(), groupId: groupID, storeId: storeID, name: item.name, quantity: item.quantity,
                status: "pending", version: 1, createdBy: session.user.id, createdAt: .distantPast,
                purchasedBy: nil, purchasedAt: nil
            )
        }
        batchResults[request.operationId] = result
        purchaseItems.append(contentsOf: result)
        return result
    }

    func pendingItems(groupID: UUID, storeID: UUID, token: String) async throws -> [SharedItem] {
        requestCount += 1
        let result = emptyPendingItems ? [] : purchaseItems.filter { $0.storeId == storeID }
        let error = pendingItemsError
        await pendingItemsGate?.pause()
        if pendingItemsCancelled {
            throw CancellationError()
        }
        if let error {
            throw error
        }
        return result
    }
}

private struct UnavailableDraftInterpreter: DraftInterpreting {
    var availability: DraftInterpretationAvailability { .unavailable }
    func interpret(_ text: String) async throws -> [SuggestedProduct] { throw SharedAPIError.transport }
}

private struct UnavailableSpeechCapture: SpeechCapturing {
    func start() async throws -> AsyncThrowingStream<SpeechCaptureEvent, any Error> { throw SharedAPIError.transport }
    func finish() async throws {}
    func cancel() async {}
}

/// A deterministic observation point; tests release it explicitly instead of sleeping or polling.
private actor SharedFlowGate {
    private var reached = false
    private var opened = false
    private var arrivals: [CheckedContinuation<Void, Never>] = []
    private var resumptions: [CheckedContinuation<Void, Never>] = []

    func pause() async {
        reached = true
        arrivals.forEach {
            $0.resume()
        }
        arrivals = []
        guard !opened else { return }
        await withCheckedContinuation {
            resumptions.append($0)
        }
    }

    func waitUntilReached() async {
        guard !reached else { return }
        await withCheckedContinuation {
            arrivals.append($0)
        }
    }

    func open() {
        opened = true
        resumptions.forEach {
            $0.resume()
        }
        resumptions = []
    }
}

private actor DeletionDraftPersistence: DraftPersisting {
    private var snapshot: ShoppingDraftSnapshot?
    private var writesFail = false

    init(snapshot: ShoppingDraftSnapshot) { self.snapshot = snapshot }
    func failWrites(_ fails: Bool) { writesFail = fails }
    func load() -> ShoppingDraftSnapshot? { snapshot }
    func save(_ draft: ShoppingDraftSnapshot) throws {
        guard !writesFail else { throw DraftPersistenceError.writeFailed }
        snapshot = draft
    }
}

/// Runs the production in-memory credential store, with an observable save boundary for startup and promotion races.
private actor ObservedSharedCredentials: SharedCredentialStoring {
    let base: MemorySharedCredentialStore
    let invitationSaveGate: SharedFlowGate?
    private let failsLoading: Bool
    private var failsClearingOperation: Bool
    private var savedInvitations: Set<UUID> = []
    private var saveObservers: [UUID: [CheckedContinuation<Void, Never>]] = [:]

    init(
        session: SharedSession? = nil,
        invitationSaveGate: SharedFlowGate? = nil,
        failsLoading: Bool = false,
        failsClearingOperation: Bool = false
    ) {
        base = MemorySharedCredentialStore(session: session)
        self.invitationSaveGate = invitationSaveGate
        self.failsLoading = failsLoading
        self.failsClearingOperation = failsClearingOperation
    }

    func loadSession() async throws -> SharedSession? {
        guard !failsLoading else { throw SharedCredentialError.unavailable(status: -25308) }
        return await base.loadSession()
    }
    func saveSession(_ session: SharedSession?) async {
        await base.saveSession(session)
    }
    func loadInvitation() async -> PendingInvitation? {
        await base.loadInvitation()
    }
    func loadIncomingInvitation() async -> PendingInvitation? {
        await base.loadIncomingInvitation()
    }
    func saveIncomingInvitation(_ invitation: PendingInvitation) async {
        await base.saveIncomingInvitation(invitation)
    }
    func clearIncomingInvitation(matching invitation: PendingInvitation) async -> Bool {
        await base.clearIncomingInvitation(matching: invitation)
    }
    func loadOperation() async -> PendingSharedOperation? {
        await base.loadOperation()
    }
    func saveOperation(_ operation: PendingSharedOperation?) async throws {
        guard operation != nil || !failsClearingOperation else {
            throw SharedCredentialError.unavailable(status: -25308)
        }
        await base.saveOperation(operation)
    }

    func allowOperationClearing() {
        failsClearingOperation = false
    }

    func saveInvitation(_ invitation: PendingInvitation?) async {
        await invitationSaveGate?.pause()
        await base.saveInvitation(invitation)
        guard let invitation else { return }
        savedInvitations.insert(invitation.id)
        saveObservers.removeValue(forKey: invitation.id)?.forEach {
            $0.resume()
        }
    }

    func waitForSavedInvitation(_ id: UUID) async {
        guard !savedInvitations.contains(id) else { return }
        await withCheckedContinuation {
            saveObservers[id, default: []].append($0)
        }
    }
}

extension SharedShoppingViewModelTests {
    @Test
    func `purchase checks are reversible and isolated per store without sending a mutation`() async throws {
        let api = SharedFlowAPI()
        let items = try await api.preparePurchaseItems()
        let model = try makeModel(api: api, credentials: MemorySharedCredentialStore(session: api.session))
        await model.load()
        model.selectedStoreID = items[0].storeId
        await model.loadSelectedStore()
        model.togglePurchaseItem(items[0])
        model.togglePurchaseItem(items[1])
        #expect(model.purchaseSelection.map(\.id) == [items[0].id, items[1].id])
        model.togglePurchaseItem(items[1])
        model.selectedStoreID = items[5].storeId
        await model.loadSelectedStore()
        #expect(model.purchaseSelection.isEmpty)
        model.togglePurchaseItem(items[5])
        model.selectedStoreID = items[0].storeId
        await model.loadSelectedStore()
        #expect(model.purchaseSelection.map(\.id) == [items[0].id])
        #expect(await api.sentPurchases.isEmpty)
    }

    @Test
    func `an uncertain purchase survives reopening and retries exactly the original selection`() async throws {
        let api = SharedFlowAPI()
        let items = try await api.preparePurchaseItems()
        let credentials = MemorySharedCredentialStore(session: api.session)
        let model = try makeModel(api: api, credentials: credentials)
        await model.load()
        model.selectedStoreID = items[0].storeId
        await model.loadSelectedStore()
        for item in items.prefix(3) {
            model.togglePurchaseItem(item)
        }
        await model.finalizePurchase()
        let original = try #require(model.pendingOperation)
        #expect(!model.canFinalizePurchase)
        #expect(model.purchaseSelection.count == 3)
        let reopened = try makeModel(api: api, credentials: credentials)
        await reopened.load()
        #expect(reopened.pendingOperation == original)
        #expect(reopened.purchaseSelection.count == 3)
        await reopened.retryPendingOperation()
        let requests = await api.sentPurchases
        try #require(requests.count == 2)
        #expect(requests[0] == requests[1])
        #expect(Set(requests[0].items.map(\.id)) == Set(items.prefix(3).map(\.id)))
        #expect(reopened.pendingOperation == nil)
        #expect(reopened.purchaseSelection.isEmpty)
        #expect(reopened.presentedNotice == nil)
        #expect(Set(reopened.items.map(\.id)) == Set(items[3...4].map(\.id)))
        #expect(await credentials.loadOperation() == nil)
    }

    @Test func homeStoreSwitchPreservesInputAndRestoresSelectionWithoutWriting() async throws {
        let api = SharedFlowAPI()
        let items = try await api.preparePurchaseItems()
        let model = try makeModel(api: api, credentials: MemorySharedCredentialStore(session: api.session))
        await model.load()
        let first = try #require(model.stores.first { $0.id == items[0].storeId })
        let second = try #require(model.stores.first { $0.id == items[5].storeId })
        model.draft.text = "Arroz y café"
        await model.chooseHomeStore(first)
        model.togglePurchaseItem(items[0])
        let reads = await api.requestCount
        await model.chooseHomeStore(first)
        #expect(await api.requestCount == reads)
        await model.chooseHomeStore(second)
        #expect(model.purchaseSelection.isEmpty)
        await model.chooseHomeStore(first)
        #expect(model.purchaseSelection == [items[0]])
        #expect(model.draft.text == "Arroz y café")
        #expect(model.homePendingCount == model.items.count)
        #expect(await api.sentPurchases.isEmpty)
        #expect(await api.sentBatches.isEmpty)
    }

    @Test func homeManualEntryUsesCurrentStoreWithoutDiscardingTheDraft() async throws {
        let api = SharedFlowAPI()
        _ = try await api.preparePurchaseItems()
        let saved = ShoppingDraftItem(name: "Pan", store: "Aldi")
        let model = try makeModel(api: api, credentials: MemorySharedCredentialStore(session: api.session), items: [saved])
        await model.load()
        let store = try #require(model.stores.first)
        await model.chooseHomeStore(store)
        model.beginHomeProduct()
        #expect(model.draft.isEditorPresented)
        #expect(model.draft.editorItem.store == store.name)
        #expect(model.draft.items == [saved])
        #expect(await api.sentBatches.isEmpty)
    }

    @Test("Reloading holds changed products for review and preserves other checks", arguments: [false, true])
    func reloadingReconcilesSelection(changingStore: Bool) async throws {
        let api = SharedFlowAPI()
        let items = try await api.preparePurchaseItems()
        let model = try makeModel(api: api, credentials: MemorySharedCredentialStore(session: api.session))
        await model.load()
        model.selectedStoreID = items[0].storeId
        await model.loadSelectedStore()
        model.togglePurchaseItem(items[0])
        model.togglePurchaseItem(items[1])
        await api.changeFirstPurchaseItem()
        if changingStore {
            model.selectedStoreID = items[5].storeId
            await model.loadSelectedStore()
            model.selectedStoreID = items[0].storeId
            await model.loadSelectedStore()
        } else {
            await model.refresh()
        }
        #expect(model.purchaseSelection == Array(items.prefix(2)))
        #expect(model.purchaseSelectionNeedsReview)
        #expect(!model.canFinalizePurchase)
        let changes = model.purchaseRevisions
        #expect(changes.map(\.id) == [items[0].id])
        await model.finalizePurchase()
        #expect(await api.sentPurchases.isEmpty)
        await model.refresh()
        #expect(model.purchaseRevisions == changes)
        #expect(model.applySelection(changes, including: [items[0].id]))
        #expect(model.canFinalizePurchase)
        #expect(await api.sentPurchases.isEmpty)
        await model.finalizePurchase()
        let request = try #require(await api.sentPurchases.first)
        #expect(request.items.first { $0.id == items[0].id }?.expectedVersion == 2)
    }
}


extension SharedShoppingViewModelTests {
    @Test("A terminal purchase conflict reconciles selection and always explains the rejection", arguments: [false, true])
    func purchaseConflictReconcilesSelection(removingStore: Bool) async throws {
        let api = SharedFlowAPI()
        let items = try await api.preparePurchaseItems()
        let credentials = MemorySharedCredentialStore(session: api.session)
        let model = try makeModel(api: api, credentials: credentials)
        await model.load()
        model.selectedStoreID = items[0].storeId
        await model.loadSelectedStore()
        model.togglePurchaseItem(items[0])
        model.togglePurchaseItem(items[1])
        await api.rejectPurchaseWithConflict(removingStore: removingStore)

        await model.finalizePurchase()

        #expect(model.pendingOperation == nil)
        #expect(await credentials.loadOperation() == nil)
        if removingStore {
            #expect(model.selectedStoreID == nil)
            #expect(model.notice != nil)
            #expect(!model.canFinalizePurchase)
            #expect(await api.sentPurchases.count == 1)
            return
        }
        #expect(model.purchaseRejected)
        #expect(!model.canFinalizePurchase)
        #expect(model.applySelection(model.purchaseRevisions, including: []))
        #expect(model.purchaseSelection == [items[1]])
        #expect(!model.purchaseSelectionNeedsReview)
        #expect(model.canFinalizePurchase)
        #expect(await api.sentPurchases.count == 1)
        await model.finalizePurchase()
        let requests = await api.sentPurchases
        try #require(requests.count == 2)
        #expect(requests[0].operationId != requests[1].operationId)
        #expect(requests[1].items.map(\.id) == [items[1].id])
        #expect(model.items.contains { $0.id == items[0].id && $0.version == 2 })
    }
}


extension SharedShoppingViewModelTests {
    @Test(arguments: [true, false])
    func completedPurchaseRequiresVerifiedEmptyStore(keepingStores: Bool) async throws {
        let api = SharedFlowAPI()
        let items = try await api.preparePurchaseItems()
        await api.allowPurchase(keepingStores: keepingStores)
        let model = try makeModel(api: api, credentials: MemorySharedCredentialStore(session: api.session))
        await model.load()
        model.selectedStoreID = items[0].storeId
        await model.loadSelectedStore()
        model.togglePurchaseItem(items[0])
        await model.finalizePurchase()
        #expect(!model.completedStorePurchase)
        for item in model.items { model.togglePurchaseItem(item) }
        await model.finalizePurchase()
        #expect(model.completedStorePurchase == keepingStores)
        #expect((model.selectedStoreID != nil) == keepingStores)
        await model.loadSelectedStore()
        #expect(!model.completedStorePurchase)
    }

    @Test
    func `a confirmed purchase does not reappear when refreshing the list fails`() async throws {
        let api = SharedFlowAPI()
        let items = try await api.preparePurchaseItems()
        let model = try makeModel(api: api, credentials: MemorySharedCredentialStore(session: api.session))
        await model.load()
        model.selectedStoreID = items[0].storeId
        await model.loadSelectedStore()
        model.togglePurchaseItem(items[0])
        await api.allowPurchaseButFailRefresh()

        await model.finalizePurchase()

        #expect(model.pendingOperation == nil)
        #expect(!model.items.contains { $0.id == items[0].id })
        #expect(model.items.count == 4)
        #expect(!model.canTogglePurchaseItem(items[1]))
        #expect(!model.canFinalizePurchase)
        var notice = try #require(model.notice)
        notice.locale = Locale(identifier: "es")
        #expect(String(localized: notice) == "La compra se ha confirmado, pero no se ha podido actualizar la lista. Actualiza antes de continuar.")
    }
}


extension SharedShoppingViewModelTests {
    @Test
    func `an empty store is confirmed only after its response arrives`() async throws {
        let api = SharedFlowAPI()
        let items = try await api.preparePurchaseItems()
        let model = try makeModel(api: api, credentials: MemorySharedCredentialStore(session: api.session))
        await model.load()
        model.selectedStoreID = items[0].storeId
        #expect(model.storeItemsState == .notLoaded)
        let gate = SharedFlowGate()
        await api.configurePendingItems(gate: gate, empty: true)
        async let loading: Void = model.loadSelectedStore()
        await gate.waitUntilReached()
        #expect(model.storeItemsState == .loading)
        #expect(!model.canFinalizePurchase)
        await gate.open()
        await loading
        #expect(model.storeItemsState == .loaded)
        #expect(model.items.isEmpty)
    }

    @Test
    func `dismissing a load error cannot turn it into a confirmed empty store`() async throws {
        let api = SharedFlowAPI()
        let items = try await api.preparePurchaseItems()
        let model = try makeModel(api: api, credentials: MemorySharedCredentialStore(session: api.session))
        await model.load()
        model.selectedStoreID = items[0].storeId
        await api.configurePendingItems(error: .transport)
        await model.loadSelectedStore()
        model.dismissNotice()
        #expect(model.storeItemsState == .failed)
        #expect(model.items.isEmpty)
        await api.configurePendingItems(empty: true)
        await model.refresh()
        #expect(model.storeItemsState == .loaded)
        #expect(model.items.isEmpty)
    }

    @Test(arguments: [true, false])
    func `a failed refresh preserves checks but blocks purchases until verified`(beforeItems: Bool) async throws {
        let api = SharedFlowAPI()
        let items = try await api.preparePurchaseItems()
        let model = try makeModel(api: api, credentials: MemorySharedCredentialStore(session: api.session))
        await model.load()
        model.selectedStoreID = items[0].storeId
        await model.loadSelectedStore()
        model.togglePurchaseItem(items[0])
        await api.setCurrentUserFailure(beforeItems)
        await api.configurePendingItems(error: beforeItems ? nil : .transport)
        await model.refresh()
        #expect(model.storeItemsState == .failed)
        #expect(model.items.map(\.id) == items.prefix(5).map(\.id))
        #expect(model.purchaseSelection.map(\.id) == [items[0].id])
        #expect(!model.canTogglePurchaseItem(items[0]))
        #expect(!model.canFinalizePurchase)
        await model.finalizePurchase()
        #expect(await api.sentPurchases.isEmpty)
        await api.setCurrentUserFailure(false)
        await api.configurePendingItems()
        await model.refresh()
        #expect(model.storeItemsState == .loaded)
        #expect(model.canFinalizePurchase)
    }

    @Test
    func `switching stores clears old rows and ignores their delayed response`() async throws {
        let api = SharedFlowAPI()
        let items = try await api.preparePurchaseItems()
        let model = try makeModel(api: api, credentials: MemorySharedCredentialStore(session: api.session))
        await model.load()
        model.selectedStoreID = items[0].storeId
        await model.loadSelectedStore()
        model.togglePurchaseItem(items[0])
        let gate = SharedFlowGate()
        await api.configurePendingItems(gate: gate)
        async let refreshing: Void = model.refresh()
        await gate.waitUntilReached()
        model.selectedStoreID = items[5].storeId
        #expect(model.items.isEmpty)
        #expect(model.storeItemsState == .notLoaded)
        await gate.open()
        await refreshing
        #expect(model.items.isEmpty)
        #expect(model.storeItemsState == .notLoaded)
        await api.configurePendingItems()
        await model.loadSelectedStore()
        #expect(model.items.map(\.id) == [items[5].id])
        #expect(model.storeItemsState == .loaded)
        model.selectedStoreID = items[0].storeId
        #expect(model.purchaseSelection.map(\.id) == [items[0].id])
    }
}


extension SharedShoppingViewModelTests {
    @Test("A lost item-change response survives reopening and retries the same committed intent", arguments: [false, true])
    func itemChangeLostResponse(cancelling: Bool) async throws {
        let api = SharedFlowAPI()
        let products = try await api.preparePurchaseItems()
        let item = products[0]
        let credentials = MemorySharedCredentialStore(session: api.session)
        let model = try makeModel(api: api, credentials: credentials)
        await model.load()
        model.selectedStoreID = item.storeId
        await model.loadSelectedStore()
        model.togglePurchaseItem(item)
        if cancelling {
            await model.cancelItem(item)
        } else {
            model.beginEditingItem(item)
            model.editName = "Pan integral"
            model.editQuantity = "2 barras"
            await model.saveItemEdit()
        }
        let original = try #require(await credentials.loadOperation())
        #expect(!model.canFinalizePurchase)
        #expect(!model.canMutate)
        let reopened = try makeModel(api: api, credentials: credentials)
        await reopened.load()
        #expect(reopened.pendingOperation == original)
        if !cancelling {
            #expect(reopened.editName == "Pan integral")
            #expect(reopened.editQuantity == "2 barras")
        }
        await reopened.retryPendingOperation()
        let requests = await api.sentItemChanges
        #expect(requests.count == 2)
        #expect(requests.first == requests.last)
        #expect(await credentials.loadOperation() == nil)
        let row = reopened.items.first { $0.id == item.id }
        if cancelling {
            #expect(row == nil)
        } else {
            #expect(row?.name == "Pan integral")
            #expect(row?.version == 2)
        }
        await model.refresh()
        #expect(model.purchaseSelectionNeedsReview)
        #expect(model.purchaseSelection.first?.version == 1)
    }

    @Test("Editing conflicts retain the proposal and require explicit review before a new intent")
    func itemEditConflict() async throws {
        let api = SharedFlowAPI()
        let products = try await api.preparePurchaseItems()
        await api.configureItemChange(error: .server(status: 409, code: "item_conflict", requestID: UUID(), retryAfter: nil))
        let model = try makeModel(api: api, credentials: MemorySharedCredentialStore(session: api.session))
        await model.load()
        model.selectedStoreID = products[0].storeId
        await model.loadSelectedStore()
        model.beginEditingItem(products[0])
        model.editName = "Mi propuesta"
        await model.saveItemEdit()
        #expect(model.editName == "Mi propuesta")
        #expect(model.editNeedsReview)
        #expect(!model.canSaveItemEdit)
        #expect(model.pendingOperation == nil)
        let first = try #require(await api.sentItemChanges.first)
        model.reviewLatestItem()
        #expect(model.canSaveItemEdit)
        await api.configureItemChange(error: nil)
        await model.saveItemEdit()
        let last = try #require(await api.sentItemChanges.last)
        #expect(last.operationId != first.operationId)
        #expect(last.expectedVersion == 2)
    }

    @Test("A confirmed item change with failed refresh blocks stale purchase selections")
    func itemChangeRefreshFailure() async throws {
        let api = SharedFlowAPI()
        let products = try await api.preparePurchaseItems()
        await api.configureItemChange(error: nil, refreshFails: true)
        let model = try makeModel(api: api, credentials: MemorySharedCredentialStore(session: api.session))
        await model.load()
        model.selectedStoreID = products[0].storeId
        await model.loadSelectedStore()
        model.togglePurchaseItem(products[0])
        await model.cancelItem(products[0])
        #expect(model.pendingOperation == nil)
        #expect(model.storeItemsState == .failed)
        #expect(!model.canFinalizePurchase)
        #expect(!model.items.contains(products[0]))
        #expect(model.purchaseSelection.isEmpty)
    }
}


extension SharedShoppingViewModelTests {
    @Test("Invalid visible fields block edits while an abandoned new-store field does not")
    func editValidationUsesVisibleFields() async throws {
        let api = SharedFlowAPI()
        let products = try await api.preparePurchaseItems()
        let model = try makeModel(api: api, credentials: MemorySharedCredentialStore(session: api.session))
        await model.load()
        model.selectedStoreID = products[0].storeId
        await model.loadSelectedStore()
        model.beginEditingItem(products[0])
        model.editName = ""
        #expect(!model.canSaveItemEdit)
        #expect(model.editValidationMessage != nil)
        model.editName = String(repeating: "\u{0344}", count: 30) + "a"
        #expect(!model.canSaveItemEdit)
        #expect(model.editValidationMessage != nil)
        #expect(model.editLengthMessage(for: .name) != nil)
        model.editName = "Pan"
        model.editStoreID = nil
        model.editNewStore = "\u{0001}"
        #expect(!model.canSaveItemEdit)
        model.editStoreID = products[0].storeId
        #expect(model.editValidationMessage == nil)
        #expect(model.canSaveItemEdit)
        await api.configureItemChange(error: nil)
        await model.saveItemEdit()
        #expect(model.items.first { $0.id == products[0].id }?.name == "Pan")
    }

    @Test(arguments: [(DraftField.name, 60), (.quantity, 80), (.store, 40)])
    func `Shared product edits block excess length and send the complete corrected field`(
        field: DraftField,
        limit: Int
    ) async throws {
        let api = SharedFlowAPI()
        let products = try await api.preparePurchaseItems()
        let model = try makeModel(api: api, credentials: MemorySharedCredentialStore(session: api.session))
        await model.load()
        model.selectedStoreID = products[0].storeId
        await model.loadSelectedStore()
        model.beginEditingItem(products[0])
        let accepted = String(repeating: "a", count: limit)
        switch field {
        case .name: model.editName = accepted + "a"
        case .quantity: model.editQuantity = accepted + "a"
        case .store:
            model.editStoreID = nil
            model.editNewStore = accepted + "a"
        }
        #expect(!model.canSaveItemEdit)
        #expect(model.editLengthMessage(for: field) != nil)

        await model.saveItemEdit()

        #expect(await api.sentItemChanges.isEmpty)
        #expect(model.presentedNotice == nil)
        switch field {
        case .name: model.editName = accepted
        case .quantity: model.editQuantity = accepted
        case .store: model.editNewStore = accepted
        }
        #expect(model.editLengthMessage(for: field) == nil)
        #expect(model.canSaveItemEdit)
        await api.configureItemChange(error: nil)

        await model.saveItemEdit()

        let request = try #require(await api.sentItemChanges.first)
        let replacement = try #require(request.replacement)
        switch field {
        case .name: #expect(replacement.name == accepted)
        case .quantity: #expect(replacement.quantity == accepted)
        case .store: #expect(replacement.store == .newName(accepted))
        }
        #expect(model.pendingOperation == nil)
    }
}


extension SharedShoppingViewModelTests {
    @Test("Confirmed item edits and cancellations refresh the list without requiring an OK", arguments: [false, true])
    func confirmedItemChangeNeedsNoAlert(cancelling: Bool) async throws {
        let api = SharedFlowAPI()
        let products = try await api.preparePurchaseItems()
        await api.configureItemChange(error: nil)
        let model = try makeModel(api: api, credentials: MemorySharedCredentialStore(session: api.session))
        await model.load()
        model.selectedStoreID = products[0].storeId
        await model.loadSelectedStore()
        if cancelling {
            await model.cancelItem(products[0])
        } else {
            model.beginEditingItem(products[0])
            model.editName = "Pan actualizado"
            await model.saveItemEdit()
        }
        #expect(model.pendingOperation == nil)
        #expect(model.storeItemsState == .loaded)
        #expect(model.presentedNotice == nil)
        let current = model.items.first { $0.id == products[0].id }
        if cancelling {
            #expect(current == nil)
        } else {
            #expect(current?.name == "Pan actualizado")
            #expect(!model.isItemEditorPresented)
        }
    }
}


extension SharedShoppingViewModelTests {
    @Test("Reloading removes unavailable products without clearing other checks")
    func unavailableSelectionIsRemoved() async throws {
        let api = SharedFlowAPI()
        let products = try await api.preparePurchaseItems()
        let model = try makeModel(api: api, credentials: MemorySharedCredentialStore(session: api.session))
        await model.load()
        model.selectedStoreID = products[0].storeId
        await model.loadSelectedStore()
        model.togglePurchaseItem(products[0])
        model.togglePurchaseItem(products[1])
        await api.removeFirstPurchaseItem()
        await model.refresh()
        #expect(model.purchaseSelection == [products[1]])
        #expect(model.canFinalizePurchase)
        #expect(model.departures.map(\.reason) == [.unavailable])
        #expect(model.departures.first?.id == products[0].id)
        #expect(await api.sentPurchases.isEmpty)
    }

    @Test("Refreshing an uncertain purchase cannot rewrite its original selection or retry")
    func uncertainPurchaseSelectionStaysFrozen() async throws {
        let api = SharedFlowAPI()
        let products = try await api.preparePurchaseItems()
        let credentials = MemorySharedCredentialStore(session: api.session)
        let model = try makeModel(api: api, credentials: credentials)
        await model.load()
        model.selectedStoreID = products[0].storeId
        await model.loadSelectedStore()
        model.togglePurchaseItem(products[0])
        await model.finalizePurchase()
        let original = try #require(model.pendingOperation)
        await api.changeFirstPurchaseItem()
        await model.refresh()
        #expect(model.purchaseSelection == [products[0]])
        #expect(model.pendingOperation == original)
        #expect(await credentials.loadOperation() == original)
        #expect(!model.canFinalizePurchase)
        await model.retryPendingOperation()
        let requests = await api.sentPurchases
        try #require(requests.count == 2)
        #expect(requests[0] == requests[1])
    }
}


extension SharedShoppingViewModelTests {
    @Test("An unavailable product can only be reused after a successful reload", arguments: [false, true])
    func unavailableEditConflict(refreshFails: Bool) async throws {
        let api = SharedFlowAPI()
        let products = try await api.preparePurchaseItems()
        let credentials = MemorySharedCredentialStore(session: api.session)
        await api.configureItemChange(
            error: .server(status: 409, code: "item_conflict", requestID: UUID(), retryAfter: nil),
            refreshFails: refreshFails
        )
        let model = try makeModel(api: api, credentials: credentials)
        await model.load()
        model.selectedStoreID = products[0].storeId
        await model.loadSelectedStore()
        model.beginEditingItem(products[0])
        model.editName = "Mi propuesta sin guardar"
        await api.removeFirstPurchaseItem()
        await model.saveItemEdit()
        #expect(model.pendingOperation == nil)
        #expect(await credentials.loadOperation() == nil)
        #expect(model.editName == "Mi propuesta sin guardar")
        #expect(!model.canSaveItemEdit)
        #expect(await api.sentItemChanges.count == 1)
        #expect(model.isItemEditorPresented)
        #expect(model.editingItem?.id == products[0].id)
        #expect(model.editItemMissing == !refreshFails)
        model.closeItemEdit(asNew: true)
        if refreshFails {
            #expect(model.storeItemsState == .failed)
            #expect(model.isItemEditorPresented)
        } else {
            #expect(model.presentedNotice == nil)
            #expect(!model.isItemEditorPresented)
            #expect(!model.draft.isEditorPresented)
            model.itemEditorPresentationDidDismiss()
            #expect(model.draft.isEditorPresented)
            #expect(model.draft.editorItem.name == "Mi propuesta sin guardar")
            #expect(await api.sentItemChanges.count == 1)
        }
    }
}


extension SharedShoppingViewModelTests {
    @Test(arguments: [false, true])
    func `Choosing a queried store loads real pending rows without changing purchase intent`(uncertain: Bool) async throws {
        let api = SharedFlowAPI()
        let items = try await api.preparePurchaseItems()
        let credentials = MemorySharedCredentialStore(session: api.session)
        let model = try makeModel(api: api, credentials: credentials)
        await model.load()
        model.selectedStoreID = items[0].storeId
        await model.loadSelectedStore()
        model.togglePurchaseItem(items[0])
        if uncertain {
            await model.finalizePurchase()
        }
        let original = model.pendingOperation
        let requests = await api.sentPurchases
        model.openStoreQuery()
        try #require(model.isStoreQueryVisible)
        model.storeQuery.text = "Tienda"
        model.storeQuery.search()
        let destination = try #require(model.storeQuery.matches.first { $0.id == items[5].storeId })
        await model.chooseQueriedStore(destination)
        #expect(!model.isStoreQueryVisible)
        #expect(model.canPresentRootNotice)
        #expect(model.selectedStoreID == items[5].storeId)
        #expect(model.items.map(\.id) == [items[5].id])
        #expect(model.pendingOperation == original)
        #expect(await credentials.loadOperation() == original)
        #expect(await api.sentPurchases == requests)
        model.selectedStoreID = items[0].storeId
        await model.loadSelectedStore()
        #expect(model.purchaseSelection.map(\.id) == [items[0].id])
    }

    @Test
    func `Editing the transcript prevents selection of a previous match`() async throws {
        let api = SharedFlowAPI()
        _ = try await api.preparePurchaseItems()
        let model = try makeModel(api: api, credentials: MemorySharedCredentialStore(session: api.session))
        await model.load()
        model.openStoreQuery()
        model.storeQuery.text = "Tienda"
        model.storeQuery.search()
        let previous = try #require(model.storeQuery.matches.first)
        model.storeQuery.text = "Another store"
        await model.chooseQueriedStore(previous)
        #expect(model.selectedStoreID == nil)
        #expect(model.isStoreQueryVisible)
        #expect(await api.sentPurchases.isEmpty)
    }
}


extension SharedShoppingViewModelTests {
    @Test(.timeLimit(.minutes(1)), arguments: ["Aldi Norte", "Aldi", "Unknown store"])
    func `Finishing inline dictation opens only a unique store automatically`(query: String) async throws {
        let api = SharedFlowAPI()
        let items = try await api.preparePurchaseItems()
        await api.nameStore(items[0].storeId, name: "Aldi Norte")
        await api.nameStore(items[5].storeId, name: "Aldi Sur")
        let speech = ControlledDraftSpeech()
        let model = try makeModel(api: api, credentials: MemorySharedCredentialStore(session: api.session), speech: speech)
        await model.load()
        let capture = model.startStoreDictation()
        #expect(model.isStoreQueryVisible)
        await waitForStoreRecording(model)
        try await speech.transcribe(query, capture: 1)
        let finish = Task { await model.finishStoreDictation() }
        await speech.waitForFinishCalls(1)
        try await speech.completeFinish(call: 1)
        await finish.value
        await capture.value
        if query == "Aldi Norte" {
            #expect(model.selectedStoreID == items[0].storeId)
            #expect(Set(model.items.map(\.id)) == Set(items.prefix(5).map(\.id)))
            #expect(!model.isStoreQueryVisible)
        } else {
            #expect(model.selectedStoreID == nil)
            #expect(model.isStoreQueryVisible)
            #expect(model.storeQuery.matches.count == (query == "Aldi" ? 2 : 0))
            #expect(model.storeQuery.message != nil)
        }
        #expect(await api.sentPurchases.isEmpty)
    }

    @Test(.timeLimit(.minutes(1)))
    func `Cancelling while finishing prevents late navigation`() async throws {
        let api = SharedFlowAPI()
        let items = try await api.preparePurchaseItems()
        await api.nameStore(items[0].storeId, name: "Aldi")
        let speech = ControlledDraftSpeech()
        let model = try makeModel(api: api, credentials: MemorySharedCredentialStore(session: api.session), speech: speech)
        await model.load()
        let capture = model.startStoreDictation()
        await waitForStoreRecording(model)
        try await speech.transcribe("Aldi", capture: 1)
        let finish = Task { await model.finishStoreDictation() }
        await speech.waitForFinishCalls(1)
        model.closeStoreQuery()
        await capture.value
        try await speech.completeFinish(call: 1)
        await finish.value
        #expect(model.selectedStoreID == nil)
        #expect(!model.isStoreQueryVisible)
    }

    @Test(.timeLimit(.minutes(1)))
    func `Signing out stops inline capture and removes its transcript`() async throws {
        let api = SharedFlowAPI()
        let items = try await api.preparePurchaseItems()
        let speech = ControlledDraftSpeech()
        let model = try makeModel(api: api, credentials: MemorySharedCredentialStore(session: api.session), speech: speech)
        await model.load()
        model.selectedStoreID = items[0].storeId
        await model.loadSelectedStore()
        let capture = model.startStoreDictation()
        await waitForStoreRecording(model)
        try await speech.transcribe("Aldi", capture: 1)
        #expect(!model.canChangeItem(items[0]))
        #expect(!model.canMutate)
        await model.openInvitations()
        #expect(!model.isInvitationsPresented)
        await model.logout()
        await capture.value
        #expect(model.session == nil)
        #expect(!model.isStoreQueryVisible)
        #expect(model.storeQuery.text.isEmpty)
        #expect(model.storeQuery.matches.isEmpty)
    }

    @Test(.timeLimit(.minutes(1)), arguments: [true, false])
    func `Reopening a sheet interrupts inline capture even through recovery actions`(editing: Bool) async throws {
        let api = SharedFlowAPI()
        _ = try await api.preparePurchaseItems()
        let speech = ControlledDraftSpeech()
        let model = try makeModel(api: api, credentials: MemorySharedCredentialStore(session: api.session), speech: speech)
        await model.load()
        let capture = model.startStoreDictation()
        await waitForStoreRecording(model)
        if editing {
            model.isItemEditorPresented = true
        } else {
            model.isInvitationsPresented = true
        }
        await capture.value
        #expect(!model.isStoreQueryVisible)
        #expect(model.storeQuery.activity != .recording)
        #expect(model.selectedStoreID == nil)
    }

    private func waitForStoreRecording(_ model: SharedShoppingViewModel) async {
        for await activity in Observations({ model.storeQuery.activity }) {
            if activity == .recording {
                return
            }
        }
    }
}


extension SharedShoppingViewModelTests {
    @Test(arguments: [false, true])
    func `Confirming an interpretation adds only its new products and offers the resulting list`(storeExists: Bool) async throws {
        let api = SharedFlowAPI(firstBatchError: nil)
        var existingStoreID: UUID?
        if storeExists {
            let pending = try await api.preparePurchaseItems()
            let storeID = try #require(pending.first).storeId
            await api.nameStore(storeID, name: "Aldi")
            existingStoreID = storeID
        }
        let unrelated = ShoppingDraftItem(name: "Coffee", quantity: "1 bag", store: "Lidl")
        let credentials = MemorySharedCredentialStore(session: api.session)
        let model = try makeModel(
            api: api,
            credentials: credentials,
            items: [unrelated],
            interpreter: ProposalDraftInterpreter()
        )
        await model.load()
        model.draft.text = "Add bread and milk to Aldi"
        await model.draft.interpretText().value
        let proposal = try #require(model.draftConfirmationNotice)
        #expect(await api.sentBatches.isEmpty)
        #expect(await credentials.loadOperation() == nil)

        await model.confirmInterpretationProposal(proposal)

        let requests = await api.sentBatches
        let request = try #require(requests.first)
        #expect(requests.count == 1)
        #expect(request.items.map(\.name) == ["Bread", "Milk"])
        #expect(request.items.map(\.quantity) == [nil, "2 litres"])
        let expectedStore: SharedStoreReference = existingStoreID.map { .existing($0) } ?? .newName("Aldi")
        #expect(request.items.map(\.store) == [expectedStore, expectedStore])
        #expect(model.draft.items == [unrelated])
        #expect(model.draftConfirmationNotice == nil)
        #expect(model.pendingOperation == nil)
        #expect(await credentials.loadOperation() == nil)
        #expect(!model.isReviewPresented)
        let success = try #require(model.presentedNotice)
        let destination = try #require(success.storeDestination)
        #expect(model.openNoticeStore(success))
        #expect(model.selectedStoreID == destination.storeID)
        await model.loadSelectedStore()
        #expect(model.items.contains { $0.name == "Bread" })
        #expect(model.items.contains { $0.name == "Milk" && $0.quantity == "2 litres" })
        #expect(!model.items.contains { $0.name == "Coffee" })
    }

    @Test
    func `Editing an interpretation keeps its products local without sending them`() async throws {
        let api = SharedFlowAPI(firstBatchError: nil)
        let model = try makeModel(
            api: api,
            credentials: MemorySharedCredentialStore(session: api.session),
            interpreter: ProposalDraftInterpreter()
        )
        await model.load()
        model.draft.text = "Add bread and milk to Aldi"
        await model.draft.interpretText().value
        let proposal = try #require(model.draftConfirmationNotice)
        let originalRows = model.draft.items

        model.editInterpretationProposal(proposal)

        #expect(model.draftConfirmationNotice == nil)
        #expect(model.draft.items == originalRows)
        #expect(await api.sentBatches.isEmpty)
        #expect(model.pendingOperation == nil)
        let bread = try #require(model.draft.items.first)
        model.draft.beginEditingItem(bread)
        model.draft.editorItem.name = "Wholemeal bread"
        let saved = try #require(model.draft.saveEditor())
        #expect(saved.name == "Wholemeal bread")
        #expect(model.draft.items.first?.name == "Wholemeal bread")
        #expect(await api.sentBatches.isEmpty)
    }

    @Test(arguments: ["text change", "new proposal", "sign out"])
    func `Stale interpretation callbacks cannot send or dismiss a newer proposal`(change: String) async throws {
        let api = SharedFlowAPI(firstBatchError: nil)
        let model = try makeModel(
            api: api,
            credentials: MemorySharedCredentialStore(session: api.session),
            interpreter: ProposalDraftInterpreter()
        )
        await model.load()
        model.draft.text = "Add bread and milk to Aldi"
        await model.draft.interpretText().value
        let oldProposal = try #require(model.draftConfirmationNotice)
        if change == "sign out" {
            await model.logout()
        } else {
            model.draft.text = "Add another bread and milk to Aldi"
            if change == "new proposal" {
                await model.draft.interpretText().value
            }
        }
        let currentProposal = model.draftConfirmationNotice
        if change == "new proposal" {
            try #require(currentProposal != nil && currentProposal != oldProposal)
        }
        let remainingRows = model.draft.items

        await model.confirmInterpretationProposal(oldProposal)
        model.editInterpretationProposal(oldProposal)

        #expect(await api.sentBatches.isEmpty)
        #expect(model.pendingOperation == nil)
        #expect(model.draft.items == remainingRows)
        #expect(model.draftConfirmationNotice == currentProposal)
    }

    @Test(.timeLimit(.minutes(1)))
    func `Two confirmation callbacks during store loading create one operation`() async throws {
        let api = SharedFlowAPI(firstBatchError: nil)
        let model = try makeModel(
            api: api,
            credentials: MemorySharedCredentialStore(session: api.session),
            interpreter: ProposalDraftInterpreter()
        )
        await model.load()
        model.draft.text = "Add bread and milk to Aldi"
        await model.draft.interpretText().value
        let proposal = try #require(model.draftConfirmationNotice)
        let gate = SharedFlowGate()
        await api.configureStores(gate: gate)
        let first = Task { await model.confirmInterpretationProposal(proposal) }
        await gate.waitUntilReached()

        await model.confirmInterpretationProposal(proposal)

        await gate.open()
        await first.value
        #expect(await api.sentBatches.count == 1)
        #expect(model.pendingOperation == nil)
        #expect(model.draft.items.isEmpty)
    }

    @Test(.timeLimit(.minutes(1)))
    func `An unrelated refresh does not consume an interpretation confirmation`() async throws {
        let api = SharedFlowAPI(firstBatchError: nil)
        let model = try makeModel(
            api: api,
            credentials: MemorySharedCredentialStore(session: api.session),
            interpreter: ProposalDraftInterpreter()
        )
        await model.load()
        model.draft.text = "Add bread and milk to Aldi"
        await model.draft.interpretText().value
        let proposal = try #require(model.draftConfirmationNotice)
        let rows = model.draft.items
        let gate = SharedFlowGate()
        await api.configureStores(gate: gate)
        let refresh = Task { await model.refresh() }
        await gate.waitUntilReached()

        await model.confirmInterpretationProposal(proposal)

        await gate.open()
        await refresh.value
        #expect(await api.sentBatches.isEmpty)
        #expect(model.draft.items == rows)
        #expect(model.draftConfirmationNotice == proposal)
    }

    @Test
    func `An ambiguous interpretation reviews only its proposed products before sharing`() async throws {
        let api = SharedFlowAPI(firstBatchError: nil)
        let pending = try await api.preparePurchaseItems()
        let firstID = try #require(pending.first).storeId
        let secondID = try #require(pending.last).storeId
        await api.nameStore(firstID, name: "Aldi")
        await api.nameStore(secondID, name: "ALDI")
        let unrelated = ShoppingDraftItem(name: "Coffee", store: "Lidl")
        let model = try makeModel(
            api: api,
            credentials: MemorySharedCredentialStore(session: api.session),
            items: [unrelated],
            interpreter: ProposalDraftInterpreter()
        )
        await model.load()
        model.draft.text = "Add bread and milk to Aldi"
        await model.draft.interpretText().value
        let proposal = try #require(model.draftConfirmationNotice)

        await model.confirmInterpretationProposal(proposal)

        #expect(await api.sentBatches.isEmpty)
        #expect(model.isReviewPresented)
        #expect(model.reviewedItems.map(\.name) == ["Bread", "Milk"])
        try #require(model.storeChoices.count == 1)
        model.storeChoices[0].selection = secondID.uuidString
        await model.confirmReviewedBatch()
        let requests = await api.sentBatches
        let request = try #require(requests.first)
        #expect(requests.count == 1)
        #expect(request.items.map(\.name) == ["Bread", "Milk"])
        #expect(request.items.map(\.store) == [.existing(secondID), .existing(secondID)])
        #expect(model.draft.items == [unrelated])
    }

    @Test
    func `A failed store lookup keeps interpreted products without preparing a write`() async throws {
        let api = SharedFlowAPI(firstBatchError: nil)
        let credentials = MemorySharedCredentialStore(session: api.session)
        let model = try makeModel(api: api, credentials: credentials, interpreter: ProposalDraftInterpreter())
        await model.load()
        model.draft.text = "Add bread and milk to Aldi"
        await model.draft.interpretText().value
        let proposal = try #require(model.draftConfirmationNotice)
        let rows = model.draft.items
        await api.configureStores(error: .transport)

        await model.confirmInterpretationProposal(proposal)

        #expect(await api.sentBatches.isEmpty)
        #expect(await credentials.loadOperation() == nil)
        #expect(model.pendingOperation == nil)
        #expect(model.draft.items == rows)
        #expect(model.notice != nil)
        #expect(!model.isReviewPresented)
    }
}

private struct ProposalDraftInterpreter: DraftInterpreting {
    var availability: DraftInterpretationAvailability { .available }

    func interpret(_ text: String) async throws -> [SuggestedProduct] {
        [
            SuggestedProduct(name: "Bread", quantity: nil, store: "Aldi"),
            SuggestedProduct(name: "Milk", quantity: "2 litres", store: "Aldi")
        ]
    }
}


extension SharedShoppingViewModelTests {
    @Test(arguments: [false, true])
    func `Only confirmed remote deletion removes the original account's pending operation`(deleted: Bool) async throws {
        let api = SharedFlowAPI()
        await api.setReadError(.server(status: 401, code: "invalid_session", requestID: nil, retryAfter: nil))
        if deleted {
            await api.confirmRemoteDeletion()
        }
        let operation = PendingSharedOperation.createGroup(
            userID: api.session.user.id, request: CreateGroupRequest(operationId: UUID(), name: "Pending original group")
        )
        let credentials = MemorySharedCredentialStore(session: api.session, operation: operation)
        let draft = ShoppingDraftItem(name: "Local guest product", store: "Aldi")
        let model = try makeModel(api: api, credentials: credentials, items: [draft])

        await model.load()

        #expect(model.session == nil)
        #expect(await credentials.loadSession() == nil)
        #expect(await credentials.loadOperation() == (deleted ? nil : operation))
        #expect(model.draft.items == [draft])
        #expect(await credentials.loadDeletedAccountUserID() == nil)
    }

    @Test
    func `A confirmed remote cleanup resumes after the original bearer has already been removed`() async throws {
        let api = SharedFlowAPI()
        let operation = PendingSharedOperation.createGroup(
            userID: api.session.user.id, request: CreateGroupRequest(operationId: UUID(), name: "Pending original group")
        )
        let credentials = MemorySharedCredentialStore(operation: operation)
        await credentials.saveDeletedAccountUserID(api.session.user.id)
        let draft = ShoppingDraftItem(name: "Unattributed local draft")
        let model = try makeModel(api: api, credentials: credentials, items: [draft])

        await model.load()

        #expect(await credentials.loadOperation() == nil)
        #expect(await credentials.loadDeletedAccountUserID() == nil)
        #expect(model.draft.items == [draft])
        #expect(!model.requiresDeletedAccountCleanup)
        #expect(!model.isBusy)
    }
}


extension SharedShoppingViewModelTests {
    @Test
    func `A removed purchase receipt clears the retry without repeating the historical purchase`() async throws {
        let api = SharedFlowAPI()
        let items = try await api.preparePurchaseItems()
        let credentials = MemorySharedCredentialStore(session: api.session)
        let model = try makeModel(api: api, credentials: credentials)
        await model.load()
        model.selectedStoreID = items[0].storeId
        await model.loadSelectedStore()
        model.togglePurchaseItem(items[0])
        await api.rejectPurchaseWithRemovedResult()

        await model.finalizePurchase()
        await model.retryPendingOperation()

        #expect(model.pendingOperation == nil)
        #expect(await credentials.loadOperation() == nil)
        #expect(await api.sentPurchases.count == 1)
        #expect(model.notice != nil)
    }
}


extension SharedShoppingViewModelTests {
    @Test
    func `An unavailable remote deletion check preserves verification access across relaunch`() async throws {
        let api = SharedFlowAPI()
        await api.setReadError(.server(status: 401, code: "invalid_session", requestID: nil, retryAfter: nil))
        await api.confirmRemoteDeletion()
        await api.failRemoteDeletionCheck(true)
        let operation = PendingSharedOperation.createGroup(
            userID: api.session.user.id, request: CreateGroupRequest(operationId: UUID(), name: "Pending old group")
        )
        let credentials = MemorySharedCredentialStore(session: api.session, operation: operation)
        let draft = ShoppingDraftItem(name: "Local guest product")
        let model = try makeModel(api: api, credentials: credentials, items: [draft])

        await model.load()

        #expect(await credentials.loadSession()?.accessToken == api.session.accessToken)
        #expect(await credentials.loadOperation() == operation)
        #expect(!model.sessionIsVerified)
        #expect(!model.canMutate)
        await api.failRemoteDeletionCheck(false)
        let relaunched = try makeModel(api: api, credentials: credentials, items: [draft])
        await relaunched.load()
        #expect(await credentials.loadSession() == nil)
        #expect(await credentials.loadOperation() == nil)
        #expect(relaunched.draft.items == [draft])
    }
}

extension SharedShoppingViewModelTests {
    @Test
    func reviewEachRemoteFieldBeforeUpdatingTheVersion() async throws {
        let api = SharedFlowAPI()
        let items = try await api.preparePurchaseItems()
        let model = try makeModel(api: api, credentials: MemorySharedCredentialStore(session: api.session))
        await model.load()
        model.selectedStoreID = items[0].storeId
        await model.loadSelectedStore()
        model.beginEditingItem(items[0])
        #expect(!model.canSaveItemEdit)
        model.editName = "Mi producto"
        model.editQuantity = "2 paquetes"
        await api.changeFirstPurchaseItem(quantity: "3 kg")
        await model.refresh()
        let latest = try #require(model.latestEditingItem)
        #expect(model.editConflicts == [.name, .quantity])
        model.resolveEdit(.name, using: items[0], keepMine: false)
        #expect(model.editName == "Mi producto")
        model.resolveEdit(.name, using: latest, keepMine: true)
        #expect(model.editConflicts == [.quantity])
        #expect(!model.canSaveItemEdit)
        model.resolveEdit(.quantity, using: latest, keepMine: false)
        #expect(model.editName == "Mi producto")
        #expect(model.editQuantity == "3 kg")
        #expect(model.canSaveItemEdit)
        #expect(model.editingItem?.version == latest.version)
        model.closeItemEdit()
        #expect(model.editingItem == nil)
        #expect(await api.sentItemChanges.isEmpty)
    }
}

extension SharedShoppingViewModelTests {
    @Test
    func oversizedAdditionRequiresConsentAndResumesOnlyRemainingParts() async throws {
        let api = SharedFlowAPI(firstBatchError: .server(
            status: 413, code: "body_too_large", requestID: UUID(), retryAfter: nil
        ))
        await api.interruptSecondPart()
        let credentials = MemorySharedCredentialStore(session: api.session)
        let rows = ["A", "B", "C"].map { ShoppingDraftItem(name: "Pan " + $0, store: $0) }
        let model = try makeModel(api: api, credentials: credentials, items: rows)
        await model.load()
        await model.addDraftItems()
        let review = try #require(model.delivery)
        #expect(review.needsApproval)
        #expect(review.total == 3)
        await model.retryPendingOperation()
        #expect(await api.sentBatches.count == 1)
        await model.reviewDelivery(confirm: true)
        #expect(model.delivery?.confirmed == 1)
        #expect(model.draft.items == Array(rows.dropFirst()))
        let reopened = try makeModel(api: api, credentials: credentials, items: model.draft.items)
        await reopened.load()
        #expect(reopened.delivery?.confirmed == 1)
        await reopened.retryPendingOperation()
        let sent = await api.sentBatches
        try #require(sent.count == 5)
        #expect(sent[1] == review.remaining[0].request)
        #expect(sent[2] == sent[3])
        #expect(sent[4] == review.remaining[2].request)
        #expect(reopened.draft.items.isEmpty)
        #expect(await credentials.loadOperation() == nil)
    }
}

extension SharedShoppingViewModelTests {
    @Test
    func legacyPendingAdditionConsumesOnlyMatchingDeviceRows() async throws {
        let directory = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        defer { try? FileManager.default.removeItem(at: directory) }
        let disk = FileDraftPersistence(fileURL: directory.appendingPathComponent("draft-v1.json"))
        let api = SharedFlowAPI(firstBatchError: nil)
        let session = api.session
        let group = try #require(session.user.group)
        let home = disk.scoped(DraftScope(user: session.user.id, group: group.id))
        let sent = ShoppingDraftItem(name: "Pan", store: "A")
        let kept = ShoppingDraftItem(name: "Arroz", store: "B")
        try await disk.save(ShoppingDraftSnapshot(text: "Otra entrada", items: [sent, kept]))
        try await home.save(ShoppingDraftSnapshot(items: [sent]))
        let operation = PendingSharedOperation.addItems(
            userID: session.user.id, groupID: group.id,
            request: AddItemsRequest(operationId: UUID(), items: [
                SharedNewItem(name: sent.name, quantity: nil, store: .newName(sent.store))
            ]),
            sourceDraft: ShoppingDraftSnapshot(items: [sent])
        )
        let credentials = MemorySharedCredentialStore(session: session, operation: operation)
        let model = try makeIntentModel(api: api, credentials: credentials, persistence: disk)
        await model.load()
        await model.retryPendingOperation()
        #expect(model.pendingOperation == nil)
        #expect(model.draft.items == [sent])
        #expect(try await home.load()?.items == [sent])
        #expect(try await disk.load()?.items == [kept])
        #expect(try await disk.load()?.text == "Otra entrada")
        await model.addDraftItems()
        #expect(try await home.load()?.items.isEmpty == true)
        #expect(try await disk.load()?.items == [kept])
    }
}

extension SharedFlowAPI {
    func rejectMixedPurchase() {
        let destination = purchaseItems[5].storeId
        let changed = ["purchased", "cancelled", "pending"].map { status in
            let row = purchaseItems.removeFirst()
            return SharedItem(
                id: row.id, groupId: row.groupId, storeId: status == "pending" ? destination : row.storeId,
                name: row.name, quantity: row.quantity, status: status, version: 2,
                createdBy: row.createdBy, createdAt: row.createdAt, purchasedBy: nil, purchasedAt: nil
            )
        }
        purchaseItems.append(changed[2])
        changeFirstPurchaseItem(quantity: "12 kg")
        purchaseError = .server(status: 409, code: "item_conflict", requestID: UUID(),
                                retryAfter: nil, conflicts: changed + [purchaseItems[0]])
    }

    func throttlePurchase() {
        purchaseError = .server(status: 429, code: "rate_limited", requestID: UUID(), retryAfter: 60)
    }
}

extension SharedShoppingViewModelTests {
    @Test
    func mixedConflictSeparatesVerifiedReasonsAndRequiresExplicitSelection() async throws {
        let api = SharedFlowAPI()
        let rows = try await api.preparePurchaseItems()
        let model = try makeModel(api: api, credentials: MemorySharedCredentialStore(session: api.session))
        await model.load()
        model.selectedStoreID = rows[0].storeId
        await model.loadSelectedStore()
        for row in rows.prefix(5) { model.togglePurchaseItem(row) }
        await api.rejectMixedPurchase()
        await model.finalizePurchase()
        #expect(model.departures.map(\.reason) == [.bought, .removed, .moved(rows[5].storeId)])
        #expect(model.purchaseSelection == Array(rows[3...4]))
        #expect(model.purchaseRevisions.first?.current.quantity == "12 kg")
        #expect(model.highlights?.quantities == [rows[3].id])
        #expect(!model.canFinalizePurchase)
        model.acknowledgeDepartures()
        #expect(model.applySelection(model.purchaseRevisions, including: [rows[3].id]))
        #expect(await api.sentPurchases.count == 1)
        await model.finalizePurchase()
        #expect(await api.sentPurchases.last?.items.map(\.expectedVersion) == [2, 1])
        #expect(model.purchaseSelection.isEmpty)
        #expect(model.completedStorePurchase == false)
        model.selectedStoreID = rows[5].storeId
        await model.loadSelectedStore()
        #expect(model.purchaseSelection.isEmpty)
        #expect(model.items.contains { $0.id == rows[2].id })
    }

    @Test
    func staleRevisionAndEmptySelectionCannotAuthorizePurchase() async throws {
        let api = SharedFlowAPI()
        let rows = try await api.preparePurchaseItems()
        let model = try makeModel(api: api, credentials: MemorySharedCredentialStore(session: api.session))
        await model.load()
        model.selectedStoreID = rows[0].storeId
        await model.loadSelectedStore()
        model.togglePurchaseItem(rows[0])
        await api.changeFirstPurchaseItem()
        await model.refresh()
        let stale = model.purchaseRevisions
        #expect(!model.applySelection(stale, including: []))
        await api.configurePendingItems(error: .transport)
        await model.refresh()
        #expect(model.purchaseRevisions == stale)
        #expect(!model.applySelection(stale, including: [rows[0].id]))
        await api.configurePendingItems()
        await api.removeFirstPurchaseItem()
        await model.refresh()
        #expect(!model.applySelection(stale, including: [rows[0].id]))
        #expect(model.purchaseSelection.isEmpty)
        #expect(model.departures.count == 1)
        await model.finalizePurchase()
        #expect(await api.sentPurchases.isEmpty)
    }

    @Test
    func selectionLimitAndThrottledRetryPreserveOriginalPurchase() async throws {
        let api = SharedFlowAPI()
        let rows = try await api.preparePurchaseItems(count: 51)
        let model = try makeModel(api: api, credentials: MemorySharedCredentialStore(session: api.session))
        await model.load()
        model.selectedStoreID = rows[0].storeId
        await model.loadSelectedStore()
        for row in rows.prefix(51) { model.togglePurchaseItem(row) }
        #expect(model.purchaseSelection == Array(rows.prefix(50)))
        await api.throttlePurchase()
        await model.finalizePurchase()
        #expect(model.hasPendingPurchase)
        #expect(model.retryNotBefore != nil)
        await model.retryPendingOperation()
        #expect(await api.sentPurchases.count == 1)
        #expect(model.purchaseSelection.count == 50)
    }
}
