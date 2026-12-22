import SwiftUI

/// The store archive has its own confirmation and receipt. Creating a destination
/// or restoring a store always requires a separate user action until D2 is available.
struct StoreCapacitySheet: View {
    let model: SharedShoppingViewModel
    var restoring: SharedStore?
    @Environment(\.dismiss) private var dismiss
    @State private var candidate: SharedStore?
    @State private var confirming = false
    @State private var premium = false
    @State private var managing: SharedStore?

    private var available: [SharedStore] {
        model.stores.filter { model.canChangeStoreState($0, action: .archive) }
    }

    var body: some View {
        ShoppingSheet(title: managing.map { LocalizedStringKey("\($0.name)") } ?? "Free up a slot") {
            if let managing {
                CapacityPendingProducts(model: model, store: managing) { freed in
                    self.managing = nil
                    candidate = freed
                }
            } else {
                options
            }
        }
        .interactiveDismissDisabled(model.isBusy)
        .task { if model.storeManagementState != .loaded { await model.loadStoreManagement() } }
        .onChange(of: model.pendingOperation != nil && !model.isBusy) { _, uncertain in
            if uncertain { dismiss() }
        }
        .onChange(of: model.group?.id) { _, _ in dismiss() }
        .sheet(isPresented: $premium) {
            NavigationStack {
                SharedPremiumView(viewModel: model)
                    .toolbar { Button("Close", systemImage: "xmark") { premium = false } }
            }
        }
        .shoppingAlert(Text("Archive store?"), isPresented: $confirming, presenting: candidate) { store in
            ShoppingAlertActions(primaryTitle: Text("Archive")) {
                Task {
                    await model.changeStoreState(store, action: .archive)
                    if model.archivedStores.contains(where: { $0.id == store.id }) || model.notice != nil {
                        dismiss()
                    }
                }
            } cancel: {}
        } message: { store in
            Text("Archive \(store.name)? It will stop appearing in shopping lists and will keep its history.")
        }
    }

    private var options: some View {
        VStack(alignment: .leading, spacing: 12) {
            if let restoring {
                Text("To restore \(restoring.name), archive an empty store first.")
            } else {
                Text("To create \(model.editNewStore), archive an empty store first. Your product will remain unsaved.")
            }
            if let message = model.storeManagementMessage, !model.isBusy {
                Text(message).foregroundStyle(.warning)
                Button("Retry") { Task { await model.loadStoreManagement() } }
            } else if model.isBusy {
                ProgressView()
            } else if !model.isAdministrator {
                Text("Only the current group administrator can archive or restore stores.")
            } else if model.groupCapacity?.canCreateStore == true {
                Button("Close") { dismiss() }
            } else if available.isEmpty {
                ForEach(model.stores.filter { ($0.pendingItemCount ?? 0) > 0 }) { store in
                    Button {
                        managing = store
                    } label: {
                        HStack {
                            Text(verbatim: store.name)
                            Spacer()
                            Text(store.pendingItemCount ?? 0, format: .number)
                            Image(systemName: "chevron.right")
                        }.frame(minHeight: 44)
                    }.disabled(!model.canPerformShopping)
                }
            } else {
                ForEach(available) { store in
                    Button {
                        candidate = store
                    } label: {
                        HStack {
                            Text(verbatim: store.name)
                            Spacer()
                            Image(systemName: candidate == store ? "checkmark.circle.fill" : "circle")
                        }.frame(minHeight: 44)
                    }
                    .accessibilityAddTraits(candidate == store ? .isSelected : [])
                }
            }
            ShoppingSheetActions {
                ShoppingProgressButton(title: "View Premium", outlined: true) { premium = true }
            } primary: {
                ShoppingProgressButton(title: "Archive", busy: model.isBusy) { confirming = true }
                    .disabled(model.groupCapacity?.canCreateStore != false || !available.contains { $0 == candidate })
            }
            .dynamicTypeSize(...DynamicTypeSize.accessibility4)
        }
    }
}

private struct CapacityPendingProducts: View {
    let model: SharedShoppingViewModel
    let store: SharedStore
    let back: (SharedStore?) -> Void
    @State private var inventory: SharedShoppingViewModel.CapacityInventory?
    @State private var selected: Set<UUID> = []
    @State private var removal: SharedItem?
    @State private var confirming = false
    @State private var failure: LocalizedStringResource?
    @State private var working = false

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            Button("Back", systemImage: "chevron.left") { back(nil) }
                .frame(minHeight: 44)
            if let failure {
                Text(failure).foregroundStyle(.warning)
                Button("Retry") { Task { await reload(refresh: true) } }
            } else if let inventory {
                ForEach(inventory.products) { item in
                    HStack {
                        ShoppingProductRow(
                            name: item.name, quantity: item.quantity, selected: selected.contains(item.id),
                            readOnly: model.editingItem?.id == item.id, canEdit: false
                        ) {
                            if !selected.insert(item.id).inserted { selected.remove(item.id) }
                        } edit: {}
                        if model.editingItem?.id != item.id {
                            Button("Remove", systemImage: "trash", role: .destructive) {
                                removal = item
                                confirming = true
                            }.labelStyle(.iconOnly).buttonStyle(ShoppingIconButtonStyle())
                        }
                    }
                }
                if !selected.isEmpty {
                    ShoppingProgressButton(title: "Mark as bought · \(selected.count)", busy: working) {
                        submit(selected, cancelling: false)
                    }
                }
            } else {
                ProgressView()
            }
        }
        .disabled(working || model.isBusy)
        .task { await reload(refresh: false) }
        .shoppingAlert(Text("Cancel pending product?"), isPresented: $confirming, presenting: removal) { item in
            ShoppingAlertActions(primaryTitle: Text("No longer needed"), primaryRole: .destructive,
                                 secondaryTitle: Text("Keep product")) {
                submit([item.id], cancelling: true)
            } cancel: {}
        } message: { item in
            Text("Remove \(item.name) from the group’s pending list without recording a purchase?")
        }
    }

    private func submit(_ ids: Set<UUID>, cancelling: Bool) {
        guard let inventory, !working else { return }
        working = true
        Task {
            await model.resolveCapacityItems(inventory, ids: ids, cancelling: cancelling)
            if model.pendingOperation == nil { await reload(refresh: true) }
            working = false
        }
    }

    private func reload(refresh: Bool) async {
        failure = nil
        inventory = nil
        selected = []
        if refresh { await model.loadStoreManagement() }
        guard !Task.isCancelled else { return }
        guard let current = model.stores.first(where: { $0.id == store.id }), model.isAdministrator else {
            back(nil)
            return
        }
        if model.canChangeStoreState(current, action: .archive) {
            back(current)
            return
        }
        do {
            let result = try await model.capacityInventory(for: current)
            if result.products.isEmpty {
                failure = "Store availability could not be verified."
            } else {
                inventory = result
            }
        } catch {
            failure = SharedErrorMessage.message(for: error)
        }
    }
}
