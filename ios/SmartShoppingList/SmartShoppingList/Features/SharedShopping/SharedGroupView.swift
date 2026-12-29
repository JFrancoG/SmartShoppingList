import SwiftUI

struct SharedGroupView: View {
    @Environment(\.scenePhase) private var scenePhase
    @Environment(\.dynamicTypeSize) private var dynamicTypeSize
    @State private var cancellationItem: SharedItem?
    @State private var confirmsCancellation = false
    @AccessibilityFocusState private var storeIsFocused: Bool
    @Bindable var viewModel: SharedShoppingViewModel
    var onOpenSettings: () -> Void = {}

    private var storeControlsLayout: AnyLayout {
        dynamicTypeSize.isAccessibilitySize
            ? AnyLayout(VStackLayout(alignment: .leading, spacing: 8))
            : AnyLayout(HStackLayout(alignment: .center, spacing: 8))
    }

    var body: some View {
        NavigationStack {
            Form {
                SharedOperationSection(viewModel: viewModel)
                SharedGroupSelector(viewModel: viewModel)

                if viewModel.group != nil {
                    Section("Shopping list") {
                        storeControlsLayout {
                            Picker("Store", selection: $viewModel.selectedStoreID) {
                                Text("Select a store").tag(Optional<UUID>.none)
                                ForEach(viewModel.stores) { store in
                                    Text(store.name).tag(Optional(store.id))
                                }
                            }
                            .pickerStyle(.navigationLink)
                            .tint(.appPrimary)
                            .disabled(viewModel.isBusy || !viewModel.sessionIsVerified || viewModel.storeQuery.activity != .idle)
                            .accessibilityFocused($storeIsFocused)
                            if viewModel.storeQuery.activity == .idle {
                                Button("Find store by voice", systemImage: "mic") {
                                    viewModel.startStoreDictation()
                                }
                                .labelStyle(.iconOnly)
                                .buttonStyle(ShoppingIconButtonStyle())
                                .disabled(!viewModel.canQueryStore)
                            }
                        }
                        StoreQueryView(viewModel: viewModel.storeQuery, shared: viewModel, showsMicrophone: false)
                        if viewModel.storesAreVerified && viewModel.groupsAreVerified
                            && !viewModel.isBusy && viewModel.stores.isEmpty {
                            Text("Add products to start your first shopping list.")
                                .foregroundStyle(.textSecondary)
                                .fixedSize(horizontal: false, vertical: true)
                        }
                    }
                    .listRowBackground(Color.surface)
                    if viewModel.selectedStoreID != nil {
                        SharedPurchaseSection(viewModel: viewModel) { item in
                            cancellationItem = item
                            confirmsCancellation = true
                        }
                        SharedEmptyStoreArchiveSection(viewModel: viewModel)
                    }
                } else if viewModel.hasLoaded && !viewModel.isBusy {
                    if viewModel.hasUnverifiedGroups, viewModel.readFailure == nil {
                        Section {
                            Text("Your groups haven’t been checked yet. Connect and refresh to see your shopping lists.")
                                .foregroundStyle(.textSecondary)
                                .fixedSize(horizontal: false, vertical: true)
                        }
                        .listRowBackground(Color.surface)
                    } else if viewModel.needsGroupSetup {
                        Section {
                            Text("Set up your group in Settings to share a shopping list.")
                                .foregroundStyle(.textSecondary)
                                .fixedSize(horizontal: false, vertical: true)
                            Button("Open Settings", action: onOpenSettings)
                                .buttonStyle(ShoppingActionButtonStyle())
                                .listRowBackground(Color.clear)
                                .listRowSeparator(.hidden)
                        }
                        .listRowBackground(Color.surface)
                    }
                }
            }
            .modifier(ShoppingFormStyle())
            .shoppingAlert(
                Text("Cancel pending product?"),
                isPresented: $confirmsCancellation,
                presenting: cancellationItem
            ) { item in
                ShoppingAlertActions(
                    primaryTitle: Text("No longer needed"),
                    primaryRole: .destructive,
                    secondaryTitle: Text("Keep product")
                ) {
                    Task {
                        await viewModel.cancelItem(item)
                    }
                } cancel: {}
            } message: { item in
                Text("Remove \(item.name) from the group’s pending list without recording a purchase?")
            }
            .navigationTitle(viewModel.group.map { Text($0.name) } ?? Text("Shop"))
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .topBarLeading) {
                    Button("Settings", systemImage: "gearshape", action: onOpenSettings)
                        .labelStyle(.iconOnly)
                }
                ToolbarItem(placement: .topBarTrailing) {
                    Button("Refresh", systemImage: "arrow.clockwise") {
                        Task {
                            await viewModel.refresh()
                        }
                    }
                    .labelStyle(.iconOnly)
                    .disabled(!viewModel.hasLoaded || viewModel.isBusy || !viewModel.isConfigured)
                }
            }
            .refreshable {
                await viewModel.refresh()
            }
            .task(id: viewModel.selectedStoreID) {
                await viewModel.loadSelectedStore()
            }
            .onChange(of: scenePhase) { _, phase in
                if phase == .background {
                    viewModel.interruptStoreDictation()
                }
            }
            .onDisappear {
                viewModel.interruptStoreDictation()
            }
            .onChange(of: viewModel.group?.id) { _, _ in
                viewModel.closeStoreQuery()
            }
            .onChange(of: viewModel.isStoreQueryVisible) { wasVisible, isVisible in
                if wasVisible && !isVisible {
                    storeIsFocused = true
                }
            }
        }
    }
}

#Preview("Shopping list", traits: .sharedShopping) {
    @Previewable @Environment(SharedShoppingViewModel.self) var viewModel
    SharedGroupView(viewModel: viewModel)
}

#Preview("Signed out", traits: .sharedShopping(.signedOut)) {
    @Previewable @Environment(SharedShoppingViewModel.self) var viewModel
    SharedGroupView(viewModel: viewModel)
}

#Preview("Offline · ES", traits: .sharedShopping(.offline)) {
    @Previewable @Environment(SharedShoppingViewModel.self) var viewModel
    SharedGroupView(viewModel: viewModel)
        .environment(\.locale, Locale(identifier: "es"))
}

#Preview("Shopping list, large text", traits: .sharedShopping) {
    @Previewable @Environment(SharedShoppingViewModel.self) var viewModel
    SharedGroupView(viewModel: viewModel)
        .environment(\.dynamicTypeSize, .accessibility5)
}
