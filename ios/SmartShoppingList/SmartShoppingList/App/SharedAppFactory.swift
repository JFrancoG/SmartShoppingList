import Foundation

#if SMART_LIST_FREE && SMART_LIST_PREMIUM
#error("Select one Smart List edition")
#endif

@MainActor
enum SharedAppFactory {
    static func make(environment: AppEnvironment) throws -> SharedShoppingViewModel {
        let storage = SharedAppStorage(configuration: try environment.configuration)
        return try make(
            environment: environment,
            credentials: SharedKeychainStore(service: storage.keychainService),
            persistence: FileDraftPersistence(fileURL: storage.draftFileURL),
            transport: URLSessionSharedTransport()
        )
    }

    static func make(
        environment: AppEnvironment,
        credentials: any SharedCredentialStoring,
        persistence: any DraftPersisting,
        transport: any SharedHTTPTransport
    ) throws -> SharedShoppingViewModel {
        let language = AppLanguage.current
        let configuration = try environment.configuration
        let draft = ShoppingDraftViewModel(
            interpreter: FoundationModelsDraftInterpreter(appLocale: language.locale),
            speech: SpeechCaptureService(localeIdentifier: language.locale.identifier),
            persistence: persistence
        )
        let api = makeAPI(configuration: configuration, transport: transport)
        return SharedShoppingViewModel(
            api: api,
            configuration: configuration,
            credentials: credentials,
            draft: draft,
            storeQuery: StoreQueryViewModel(speech: SpeechCaptureService(localeIdentifier: language.locale.identifier)),
            subscriptionStore: subscriptionStore(for: environment)
        )
    }

    static func subscriptionStore(for environment: AppEnvironment) -> (any SharedSubscriptionStore)? {
        #if SMART_LIST_PREMIUM
        StoreKitSubscriptionStore(expectedEnvironment: environment.subscriptionEnvironment)
        #else
        nil
        #endif
    }

    static func makeAPI(configuration: SharedAPIConfiguration, transport: any SharedHTTPTransport) -> SharedHTTPAPI {
        #if SMART_LIST_PREMIUM
        SharedHTTPAPI(configuration: configuration, transport: transport)
        #else
        SharedHTTPAPI(configuration: configuration, transport: FreeLaunchTransport(base: transport))
        #endif
    }
}
