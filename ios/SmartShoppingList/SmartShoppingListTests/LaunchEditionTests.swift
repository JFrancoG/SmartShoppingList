import Foundation
import Testing
@testable import SmartShoppingList

@Suite(.tags(.fast))
@MainActor
struct LaunchEditionTests {
    @Test(arguments: [AppEnvironment.sandbox, .production])
    func editionControlsCommercialTrafficWithoutChangingAccountAccess(_ environment: AppEnvironment) async throws {
        let transport = LaunchTransport()
        let api = SharedAppFactory.makeAPI(configuration: try environment.configuration, transport: transport)
        let store = SharedAppFactory.subscriptionStore(for: environment)
        let token = String(repeating: "A", count: 43)
        let verification = VerifySharedSubscriptionRequest(signedTransaction: "synthetic")
        let challenge = SharedRecoveryChallengeRequest(signedTransaction: "synthetic", keyId: "test")
        let recovery = SharedRecoveryRequest(
            challengeId: UUID(),
            keyId: "test",
            attestation: "synthetic",
            signedTransaction: "synthetic"
        )

        // Each attempt fails locally or at the stub. Only the internal edition may reach the transport.
        await #expect(throws: SharedAPIError.transport) { try await api.subscription(token: token) }
        await #expect(throws: SharedAPIError.transport) { try await api.verifySubscription(verification, token: token) }
        await #expect(throws: SharedAPIError.transport) {
            try await api.subscriptionRecoveryChallenge(challenge, token: token)
        }
        await #expect(throws: SharedAPIError.transport) { try await api.recoverSubscription(recovery, token: token) }
        #expect(try await api.deletionSessionStatus(token: token) == false)
        let calls = await transport.paths
        #if SMART_LIST_PREMIUM
        #expect(store?.expectedEnvironment == (environment == .sandbox ? .sandbox : .production))
        #expect(calls == [
            "/v1/account/subscription",
            "/v1/account/subscription/transactions",
            "/v1/account/subscription/recovery-challenges",
            "/v1/account/subscription/recovery",
            "/v1/account/deletion-session-status"
        ])
        #else
        #expect(store == nil)
        #expect(calls == ["/v1/account/deletion-session-status"])
        #endif
    }
}

private actor LaunchTransport: SharedHTTPTransport {
    private(set) var paths: [String] = []

    func response(to request: URLRequest) throws -> (Data, HTTPURLResponse) {
        let url = try #require(request.url)
        paths.append(url.path)
        guard url.path == "/v1/account/deletion-session-status" else { throw URLError(.notConnectedToInternet) }
        let response = try #require(HTTPURLResponse(
            url: url,
            statusCode: 200,
            httpVersion: nil,
            headerFields: ["Content-Type": "application/json"]
        ))
        return (Data(#"{"deletionAccepted":false}"#.utf8), response)
    }
}

#if !SMART_LIST_PREMIUM
extension LaunchEditionTests {
    @Test
    func freeLaunchKeepsUnfinishedPurchasesAcrossActivationAndRelaunch() async throws {
        let id = UUID()
        let session = SharedSession(
            accessToken: String(repeating: "A", count: 43),
            tokenType: "Bearer",
            expiresAt: .distantFuture,
            user: SharedUser(id: id, displayName: nil, group: nil)
        )
        let verification = PendingSubscriptionVerification(
            userID: id,
            transactionID: "previous",
            request: VerifySharedSubscriptionRequest(signedTransaction: "pending"),
            environment: .sandbox
        )
        let proof = PendingSubscriptionRecovery(
            userID: id,
            transactionID: "recovery",
            environment: .sandbox,
            keyID: "key",
            signedTransaction: "proof"
        )
        let credentials = MemorySharedCredentialStore(session: session, subscriptionVerification: verification)
        await credentials.saveSubscriptionRecovery(proof)
        for _ in 0..<2 {
            let transport = LaunchAccountTransport(userID: id)
            let model = try SharedAppFactory.make(
                environment: .sandbox,
                credentials: credentials,
                persistence: MemoryDraftPersistence(),
                transport: transport
            )
            await model.load()
            try #require(model.sessionIsVerified && model.groupsAreVerified)
            await model.refreshOnActivation()
            await model.refresh()
            await model.loadPremium()
            await model.purchasePremium(productID: "synthetic")
            await model.restorePremium()
            #expect(model.session?.user.id == id)
            #expect(model.premium.status == nil)
            #expect(model.premium.notice == nil)
            #expect(await credentials.loadSubscriptionVerification() == verification)
            #expect(await credentials.loadSubscriptionRecovery() == proof)
            #expect(await transport.accountReads >= 2)
        }
    }
}

private actor LaunchAccountTransport: SharedHTTPTransport {
    let userID: UUID
    private(set) var accountReads = 0

    init(userID: UUID) {
        self.userID = userID
    }

    func response(to request: URLRequest) throws -> (Data, HTTPURLResponse) {
        let url = try #require(request.url)
        let body: String
        switch url.path {
        case "/v1/me":
            accountReads += 1
            body = """
            {"id":"\(userID.uuidString)","displayName":null,"group":null,"accountCapabilities":{
             "membershipCount":0,"canCreateGroup":true,"canJoinGroup":true,
             "limits":{"groupsPerAccount":{"maximum":1,"enforced":true}}}}
            """
        case "/v1/groups":
            body = #"{"data":[],"nextCursor":null}"#
        default:
            Issue.record("Unexpected request during free activation")
            throw URLError(.unsupportedURL)
        }
        let response = try #require(HTTPURLResponse(
            url: url,
            statusCode: 200,
            httpVersion: nil,
            headerFields: ["Content-Type": "application/json"]
        ))
        return (Data(body.utf8), response)
    }
}
#endif
