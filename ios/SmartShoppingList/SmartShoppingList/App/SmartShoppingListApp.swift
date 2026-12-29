import AppIntents
import SwiftUI
import UIKit

#if DEBUG
/// Remember only the local scenario for this installed Debug bundle. Never persist its data.
struct LocalDictationScenario {
    let defaults: UserDefaults
    let installation: String
    private let key = "debug.localDictation.installation"

    static var current: Self { .init(defaults: .standard, installation: Bundle.main.bundlePath) }
    var isRemembered: Bool { defaults.string(forKey: key) == installation }

    func resolve(arguments: [String]) -> Bool {
        if arguments.contains("-shopping-ai-validation") && arguments.contains("-real-dictation") {
            defaults.set(installation, forKey: key)
            return true
        }
        if arguments.contains("-end-local-dictation") ||
            arguments.contains(where: { $0.hasPrefix("-shopping-") && $0.hasSuffix("-validation") }) {
            end()
            return false
        }
        return isRemembered
    }

    func end() { defaults.removeObject(forKey: key) }
}
#endif

@main
struct SmartShoppingListApp: App {
    @Environment(\.scenePhase) private var scenePhase
    @State private var iconController = AppIconController()
    @State private var bootstrap: AppBootstrap

    init() {
        // Scope the adaptive selection tint to tab bars; alerts use the global NativeAccent.
        let tabAppearance = UITabBarAppearance()
        for itemAppearance in [
            tabAppearance.stackedLayoutAppearance,
            tabAppearance.inlineLayoutAppearance,
            tabAppearance.compactInlineLayoutAppearance
        ] {
            itemAppearance.selected.iconColor = UIColor(resource: .appPrimary)
            itemAppearance.selected.titleTextAttributes = [.foregroundColor: UIColor(resource: .appPrimary)]
        }
        UITabBar.appearance().standardAppearance = tabAppearance
        UITabBar.appearance().scrollEdgeAppearance = tabAppearance
        let bootstrap = AppBootstrap(makeShopping: Self.makeShopping)
        _bootstrap = State(initialValue: bootstrap)
        AppDependencyManager.shared.add(dependency: bootstrap)
        ShoppingAppShortcuts.updateAppShortcutParameters()
    }

    private static func makeShopping(environment: AppEnvironment) throws -> SharedShoppingViewModel {
        #if DEBUG
        if environment == .sandbox, LocalDictationScenario.current.resolve(arguments: ProcessInfo.processInfo.arguments) {
            return try SharedPreviewSupport.aiValidationViewModel(emptyInterpretation: false, realDictation: true)
        }
        if ProcessInfo.processInfo.arguments.contains("-shopping-voiceover-validation") {
            return try SharedPreviewSupport.aiValidationViewModel(emptyInterpretation: false, fullCapacity: true, review: true)
        }
        if ProcessInfo.processInfo.arguments.contains("-shopping-capacity-validation") {
            return try SharedPreviewSupport.aiValidationViewModel(emptyInterpretation: false, fullCapacity: true)
        }
        if ProcessInfo.processInfo.arguments.contains("-shopping-ai-validation")
            || ProcessInfo.processInfo.arguments.contains("-shopping-ai-empty-validation") {
            return try SharedPreviewSupport.aiValidationViewModel(
                emptyInterpretation: ProcessInfo.processInfo.arguments.contains("-shopping-ai-empty-validation")
            )
        }
        #if targetEnvironment(simulator)
        if ProcessInfo.processInfo.arguments.contains("-shopping-web-validation") {
            return SharedPreviewSupport.viewModel(fixture: try SharedPreviewFixture.sample(), state: .signInUnavailable)
        }
        #endif
        if ProcessInfo.processInfo.arguments.contains("-shopping-premium-validation") {
            return SharedPreviewSupport.viewModel(fixture: try SharedPreviewFixture.sample(), state: .premiumFree)
        }
        let recoverPurchase = ProcessInfo.processInfo.arguments.contains("-shopping-recovery-validation")
        if recoverPurchase || ProcessInfo.processInfo.arguments.contains("-shopping-ui-validation")
            || ProcessInfo.processInfo.arguments.contains("-shopping-conflict-validation") {
            let fixture = try SharedPreviewFixture.sample()
            return SharedPreviewSupport.viewModel(
                fixture: fixture, state: .group,
                simulateConflict: ProcessInfo.processInfo.arguments.contains("-shopping-conflict-validation"),
                simulateRecovery: recoverPurchase
            )
        }
        #endif
        return try SharedAppFactory.make(environment: environment)
    }

    var body: some Scene {
        WindowGroup {
            Group {
                #if DEBUG
                if ProcessInfo.processInfo.arguments.contains("-shopping-account-deletion-validation") {
                    ShoppingAccountDeletionValidationView()
                } else if ProcessInfo.processInfo.arguments.contains("-shopping-notice-validation") {
                    ShoppingNoticeValidationView()
                } else {
                    AppBootstrapView(bootstrap: bootstrap)
                }
                #else
                AppBootstrapView(bootstrap: bootstrap)
                #endif
            }
            .background {
                ShoppingWindowAccent()
                    .allowsHitTesting(false)
                    .accessibilityHidden(true)
            }
        }
        .onChange(of: scenePhase, initial: true) { _, phase in
            Task { await iconController.sceneDidChange(to: phase) }
        }
    }
}
