import SwiftUI

struct AppBootstrapView: View {
    @State private var windowID = UUID()
    @State private var isTestDataNoticePresented = false
    #if DEBUG
    @State private var explainScenario = false
    #endif
    @Bindable var bootstrap: AppBootstrap

    var body: some View {
        Group {
            if let shopping = bootstrap.shopping {
                VStack(spacing: 0) {
                    if bootstrap.environment == .sandbox {
                        dataBanner(shopping)
                            .font(.footnote)
                            .background(.bar, ignoresSafeAreaEdges: [])
                    }
                    if shopping.windows.presenter == windowID, let message = bootstrap.invitationNotice {
                        HStack {
                            Text(message)
                                .font(.subheadline)
                                .fixedSize(horizontal: false, vertical: true)
                            Button {
                                bootstrap.invitationNotice = nil
                            } label: {
                                Label("Close", systemImage: "xmark").labelStyle(.iconOnly).shoppingSymbol()
                            }
                        }
                        .padding(.horizontal, ShoppingGeometry.margin)
                        .accessibilityElement(children: .contain)
                    }
                    AppRootView(viewModel: shopping.draft, shared: shopping)
                        .environment(\.shoppingWindowID, windowID)
                }
            } else {
                AppPreparationView(state: bootstrap.state) {
                    Task {
                        await bootstrap.retry()
                    }
                } cancel: {
                    bootstrap.cancelPreparation()
                }
            }
        }
        .task {
            await bootstrap.prepare()
        }
        .onOpenURL { url in
            if let shopping = bootstrap.shopping {
                shopping.windows.focus(windowID, locked: shopping.hasSharedSheet)
            }
            Task {
                await bootstrap.receiveInvitation(url)
            }
        }
        .alert("Test data", isPresented: $isTestDataNoticePresented) {
            Button("OK", role: .cancel) {}
        } message: {
            Text("Test data. Lists and purchases stay separate from the App Store version.")
        }
    }

    @ViewBuilder private func dataBanner(_ shopping: SharedShoppingViewModel) -> some View {
        #if DEBUG
        if let scenario = shopping.localScenario {
            Button { explainScenario = true } label: {
                bannerLabel(scenario == .realDictation ? "Local simulation · Live dictation" : "Local simulation")
            }
            .accessibilityIdentifier("debug.localScenario")
            .alert("Local simulation", isPresented: $explainScenario) {
                if scenario == .realDictation {
                    Button("Exit simulation on next launch") { LocalDictationScenario.current.end() }
                }
                Button("OK", role: .cancel) {}
            } message: {
                Text("This list is in memory. Restarting resets the draft. Your test account is separate.")
            }
        } else {
            testBanner
        }
        #else
        testBanner
        #endif
    }

    private var testBanner: some View {
        Button { isTestDataNoticePresented = true } label: { bannerLabel("Test data") }
            .accessibilityHint("Learn how this version keeps test data separate.")
    }

    private func bannerLabel(_ title: LocalizedStringResource) -> some View {
        Label { Text(title) } icon: { Image(systemName: "info.circle") }
            .padding(.horizontal, 16)
            .padding(.vertical, 8)
            .frame(maxWidth: .infinity, minHeight: 44, alignment: .leading)
            .contentShape(.rect)
    }
}

#if DEBUG
#Preview("Sandbox", traits: .sharedShopping) {
    @Previewable @Environment(SharedShoppingViewModel.self) var shopping
    AppBootstrapView(bootstrap: AppBootstrap(previewShopping: shopping, environment: .sandbox))
}
#endif
