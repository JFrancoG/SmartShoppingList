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

    // Keep the last verified layout during activation. Actions always use live permissions.
    private struct Options: Equatable {
        let stores: [SharedStore]
        let available: [SharedStore]
        let administrator: Bool
        let hasRoom: Bool
        let canShop: Bool
    }

    @State private var previous: Options?
    private var verified: Options? {
        guard !model.isBusy, model.storeManagementState == .loaded else { return nil }
        return Options(stores: model.stores,
                       available: model.stores.filter { model.canChangeStoreState($0, action: .archive) },
                       administrator: model.isAdministrator, hasRoom: model.groupCapacity?.canCreateStore == true,
                       canShop: model.canPerformShopping)
    }

    var body: some View {
        ShoppingSheet(title: managing.map { LocalizedStringKey("\($0.name)") } ?? "Free up a slot", closeOnLeadingEdge: true) {
            if let managing {
                CapacityPendingProducts(model: model, store: managing) { freed in
                    self.managing = nil
                    candidate = freed
                }
            } else {
                options
                    .allowsHitTesting(!model.refreshingList)
                    .accessibilityHidden(model.refreshingList)
            }
        }
        .onChange(of: verified, initial: true) { _, value in
            if let value { previous = value }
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
        .shoppingAlert(Text("Archive \(candidate?.name ?? "")?"), isPresented: $confirming, presenting: candidate) { store in
            ShoppingAlertActions(primaryTitle: Text("Archive")) {
                guard !model.refreshingList, model.canChangeStoreState(store, action: .archive) else { return }
                // Remove the sheet with the alert, before the store reload changes its height.
                var transaction = Transaction()
                transaction.disablesAnimations = true
                withTransaction(transaction) { dismiss() }
                Task { [model] in await model.changeStoreState(store, action: .archive) }
            } cancel: {}
        } message: { _ in
            Text("It will disappear from shopping lists. Its history will be kept.")
        }
    }

    private var options: some View {
        let display = verified ?? (model.refreshingList ? previous : nil)
        let available = display?.available ?? []
        return VStack(alignment: .leading, spacing: 12) {
            if let restoring, display?.administrator == true, display?.hasRoom == false, available.isEmpty {
                Text("To restore \(restoring.name), archive another store. Buy or remove all its pending products first.")
            } else if let restoring {
                Text("To restore \(restoring.name), archive an empty store first.")
            } else {
                Text("To create \(model.editNewStore), archive an empty store first. Your product will remain unsaved.")
            }
            if let message = model.storeManagementMessage, !model.isBusy {
                Text(message).foregroundStyle(.warning)
                Button("Retry") { Task { await model.loadStoreManagement() } }
            } else if display == nil {
                ProgressView()
            } else if display?.administrator == false {
                Text("Only the current group administrator can archive or restore stores.")
            } else if display?.hasRoom == true {
                Button("Close") { dismiss() }
            } else if available.isEmpty {
                if restoring == nil {
                    Text("Choose a store to buy or remove its pending products.")
                        .foregroundStyle(.textSecondary)
                }
                ForEach((display?.stores ?? []).filter { ($0.pendingItemCount ?? 0) > 0 }) { store in
                    Button {
                        guard model.canPerformShopping else { return }
                        managing = store
                    } label: {
                        HStack {
                            Text(verbatim: store.name)
                            Spacer()
                            Text(store.pendingItemCount ?? 0, format: .number)
                            Image(systemName: "chevron.right")
                        }.frame(minHeight: 44)
                    }.disabled(display?.canShop != true)
                    .accessibilityIdentifier("capacity.manage.\(store.name)")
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
            ShoppingSheetActions(equalWidth: true) {
                ShoppingProgressButton(title: "View Premium", outlined: true) { premium = true }
            } primary: {
                ShoppingProgressButton(title: "Archive", busy: model.isBusy && !model.refreshingList) {
                    guard let candidate, model.canChangeStoreState(candidate, action: .archive) else { return }
                    confirming = true
                }
                    .disabled(display?.hasRoom != false || !available.contains { $0 == candidate })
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
    @State private var feedback: ShoppingFeedbackEvent?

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
                            feedback = .init(id: UUID(), signal: .selection)
                            if !selected.insert(item.id).inserted { selected.remove(item.id) }
                        } edit: {}
                        .clipShape(RoundedRectangle(cornerRadius: ShoppingGeometry.radius))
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
        .shoppingFeedback(feedback)
        .disabled(working || (model.isBusy && !model.refreshingList))
        .allowsHitTesting(!model.refreshingList)
        .accessibilityHidden(model.refreshingList)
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
        guard let inventory, model.canPerformShopping, !working else { return }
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
