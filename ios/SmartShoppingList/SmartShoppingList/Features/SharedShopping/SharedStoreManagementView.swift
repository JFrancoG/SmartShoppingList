import SwiftUI

struct SharedStoreManagementView: View {
    @Environment(\.dismiss) private var dismiss
    @Bindable var viewModel: SharedShoppingViewModel
    var refreshesOnAppear = true
    @State private var expanded = false
    @State private var information = false
    @State private var previousCapacity: SharedGroupCapacity?
    @State private var showsProgress = false
    @State private var revealedStore: UUID?

    // Display only. The model still invalidates permissions immediately on activation.
    private var displayedCapacity: SharedGroupCapacity? {
        if let capacity = viewModel.groupCapacity { return capacity }
        guard viewModel.isBusy, viewModel.readFailure == nil,
              let previousCapacity, previousCapacity.groupId == viewModel.group?.id,
              previousCapacity.capacityOwnerUserId == viewModel.group?.administratorUserId else { return nil }
        return previousCapacity
    }

    @ViewBuilder private var usage: some View {
        if let capacity = displayedCapacity {
            if let limit = capacity.limits.storesPerGroup.maximum {
                Text("\(capacity.activeStoreCount) of \(limit)")
            } else {
                Text(capacity.activeStoreCount, format: .number)
            }
        }
    }

    private var info: some View {
        Button("Store capacity", systemImage: "info.circle") { information = true }
            .buttonStyle(.borderless).labelStyle(.iconOnly)
            .frame(minWidth: 44, minHeight: 44)
            .accessibilityIdentifier("stores.info")
    }

    @ViewBuilder private var submissionFooter: some View {
        if viewModel.pendingAddition != nil && viewModel.readFailure == nil {
            Text("Resolve the pending submission in Home before archiving or restoring stores.")
                .font(.footnote).foregroundStyle(.textSecondary)
        }
    }

    var body: some View {
        Form {
            Section {
                ViewThatFits(in: .horizontal) {
                    HStack {
                        Text(viewModel.group?.name ?? "").font(.headline).fixedSize()
                        Spacer(minLength: 8)
                        usage.fixedSize()
                        info
                    }
                    VStack(alignment: .leading) {
                        Text(viewModel.group?.name ?? "").font(.headline)
                        HStack { usage; Spacer(); info }
                    }
                }
                ForEach(viewModel.stores) { store in
                    SharedStoreManagementRow(viewModel: viewModel, store: store, action: .archive, revealedStore: $revealedStore)
                }
                if viewModel.stores.isEmpty, viewModel.storeManagementState == .loaded {
                    Text("No stores yet").foregroundStyle(.textSecondary)
                }
            } footer: {
                if viewModel.archivedStores.isEmpty { submissionFooter }
            }
            .listRowBackground(Color.surface)
            if !viewModel.archivedStores.isEmpty {
                Section {
                    DisclosureGroup(isExpanded: $expanded) {
                        ForEach(viewModel.archivedStores) { store in
                            SharedStoreManagementRow(viewModel: viewModel, store: store, action: .restore, revealedStore: $revealedStore)
                        }
                    } label: {
                        ViewThatFits(in: .horizontal) {
                            Text("Archived stores · \(viewModel.archivedStores.count)").fixedSize()
                            VStack(alignment: .leading, spacing: 4) {
                                Text("Archived stores")
                                Text(viewModel.archivedStores.count, format: .number)
                                    .foregroundStyle(.textSecondary)
                            }
                        }
                        .frame(minHeight: 44)
                        .accessibilityElement(children: .combine)
                    }
                } footer: {
                    submissionFooter
                }
                .listRowBackground(Color.surface)
            }
            if (viewModel.pendingOperation != nil && viewModel.pendingAddition == nil) || viewModel.readFailure != nil {
                SharedOperationSection(viewModel: viewModel)
            } else if showsProgress && viewModel.storeManagementState == .loading {
                ProgressView("Loading stores and capacity…")
            } else if let message = viewModel.storeManagementMessage, !viewModel.isBusy {
                Text(message).foregroundStyle(.warning)
                Button("Retry") { Task { await viewModel.loadStoreManagement() } }
            }
        }
        .modifier(ShoppingFormStyle())
        .onChange(of: viewModel.groupCapacity, initial: true) { _, value in
            if let value { previousCapacity = value }
        }
        .task(id: viewModel.storeManagementState) {
            showsProgress = false
            if !viewModel.refreshingList && viewModel.storeManagementState != .loaded {
                revealedStore = nil
            }
            guard viewModel.storeManagementState == .loading else { return }
            do { try await Task.sleep(for: .milliseconds(300)) } catch { return }
            showsProgress = true
        }
        .contentMargins(.bottom, ShoppingGeometry.margin, for: .scrollContent)
        .navigationTitle("Stores")
        .sensoryFeedback(ShoppingSignal.storeChange.feedback, trigger: viewModel.storeChangeSuccess)
        .navigationBarTitleDisplayMode(.inline)
        .sheet(isPresented: $information) {
            ShoppingSheet(title: "Store capacity") {
                VStack(alignment: .leading, spacing: 16) {
                    if let limits = displayedCapacity?.limits {
                        if let stores = limits.storesPerGroup.maximum {
                            Label("Up to \(stores) active stores", systemImage: "storefront")
                        }
                        if let items = limits.pendingItemsPerStore.maximum {
                            Label("Up to \(items) pending products per store", systemImage: "cart")
                        }
                    }
                    Text("Capacity is shared by the group and follows its current administrator’s plan. Existing stores and products are kept if usage exceeds a limit.")
                    Text("An archived store keeps its identity and history. Restore it before adding products to it again.")
                }
            }
        }
        .onAppear {
            if refreshesOnAppear { viewModel.visibleStoreManagementGroupID = viewModel.group?.id }
        }
        .onDisappear {
            if refreshesOnAppear { viewModel.visibleStoreManagementGroupID = nil }
        }
        .task {
            guard refreshesOnAppear else { return }
            await viewModel.load()
            await viewModel.loadStoreManagement()
        }
        .refreshable { await viewModel.loadStoreManagement() }
        .accessibilityAction(named: "Refresh stores and capacity") {
            Task { await viewModel.loadStoreManagement() }
        }
        .onChange(of: viewModel.group?.id) { _, _ in dismiss() }
    }
}

#Preview("Stores · ES · Large", traits: .sharedShopping(.storeManagement)) {
    @Previewable @Environment(SharedShoppingViewModel.self) var viewModel
    NavigationStack {
        SharedStoreManagementView(viewModel: viewModel, refreshesOnAppear: false)
    }
    .environment(\.locale, Locale(identifier: "es"))
    .environment(\.dynamicTypeSize, .large)
}

#Preview("Stores · ES · XXXL", traits: .sharedShopping(.storeManagement)) {
    @Previewable @Environment(SharedShoppingViewModel.self) var viewModel
    NavigationStack {
        SharedStoreManagementView(viewModel: viewModel, refreshesOnAppear: false)
    }
    .environment(\.locale, Locale(identifier: "es"))
    .environment(\.dynamicTypeSize, .xxxLarge)
}

#Preview("Stores · ES · AX5", traits: .sharedShopping(.storeManagement)) {
    @Previewable @Environment(SharedShoppingViewModel.self) var viewModel
    NavigationStack {
        SharedStoreManagementView(viewModel: viewModel, refreshesOnAppear: false)
    }
    .environment(\.locale, Locale(identifier: "es"))
    .environment(\.dynamicTypeSize, .accessibility5)
}

#Preview("Stores · EN · Large", traits: .sharedShopping(.storeManagement)) {
    @Previewable @Environment(SharedShoppingViewModel.self) var viewModel
    NavigationStack {
        SharedStoreManagementView(viewModel: viewModel, refreshesOnAppear: false)
    }
    .environment(\.locale, Locale(identifier: "en"))
    .environment(\.dynamicTypeSize, .large)
}

#Preview("Stores · EN · XXXL", traits: .sharedShopping(.storeManagement)) {
    @Previewable @Environment(SharedShoppingViewModel.self) var viewModel
    NavigationStack {
        SharedStoreManagementView(viewModel: viewModel, refreshesOnAppear: false)
    }
    .environment(\.locale, Locale(identifier: "en"))
    .environment(\.dynamicTypeSize, .xxxLarge)
}

#Preview("Stores · EN · AX5", traits: .sharedShopping(.storeManagement)) {
    @Previewable @Environment(SharedShoppingViewModel.self) var viewModel
    NavigationStack {
        SharedStoreManagementView(viewModel: viewModel, refreshesOnAppear: false)
    }
    .environment(\.locale, Locale(identifier: "en"))
    .environment(\.dynamicTypeSize, .accessibility5)
}
