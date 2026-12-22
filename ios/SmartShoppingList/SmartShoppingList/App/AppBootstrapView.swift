import SwiftUI

struct AppBootstrapView: View {
    @State private var windowID = UUID()
    @State private var isTestDataNoticePresented = false
    @Bindable var bootstrap: AppBootstrap

    var body: some View {
        Group {
            if let shopping = bootstrap.shopping {
                VStack(spacing: 0) {
                    if bootstrap.environment == .sandbox {
                        Button {
                            isTestDataNoticePresented = true
                        } label: {
                            Label("Test data", systemImage: "info.circle")
                                .font(.footnote)
                                .padding(.horizontal, 16)
                                .padding(.vertical, 8)
                                .frame(maxWidth: .infinity, minHeight: 44, alignment: .leading)
                                .contentShape(.rect)
                        }
                        .background(.bar, ignoresSafeAreaEdges: [])
                        .accessibilityHint("Learn how this version keeps test data separate.")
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
}

#if DEBUG
#Preview("Sandbox", traits: .sharedShopping) {
    @Previewable @Environment(SharedShoppingViewModel.self) var shopping
    AppBootstrapView(bootstrap: AppBootstrap(previewShopping: shopping, environment: .sandbox))
}
#endif
