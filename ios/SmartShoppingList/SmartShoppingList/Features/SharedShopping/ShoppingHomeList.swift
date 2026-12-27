import SwiftUI

struct ShoppingHomeList: View {
    @Bindable var model: SharedShoppingViewModel
    let showsSelector: Bool
    @Environment(\.homeFocus) private var homeFocus
    let open: (ShoppingPanel) -> Void
    let toggle: (SharedItem) -> Void
    var writing = false
    @State private var groups = false
    @State private var removal: SharedItem?
    @State private var confirmingRemoval = false
    @State private var editedID: UUID?
    @AccessibilityFocusState private var focused: UUID?
    @Environment(\.shoppingWindowID) private var windowID

    var body: some View {
        ScrollViewReader { proxy in
            list.onChange(of: model.revealItemID) { _, id in
                guard let id else { return }
                proxy.scrollTo(id, anchor: .center)
                focused = id
                model.revealItemID = nil
            }
        }
    }

    private var list: some View {
        List {
            if showsSelector && !model.stores.isEmpty {
                ShoppingStoreSelector(
                    name: model.homeStore?.name ?? String(localized: "Select a store"),
                    count: model.homeStore == nil ? nil : model.homePendingCount,
                    refreshing: model.refreshingList
                ) { open(.stores) }
                .accessibilityIdentifier("home.store")
                .homeFocusTarget(.store, binding: homeFocus)
                .disabled(!model.canQueryStore || model.draft.activity != .idle)
                .listRowInsets(EdgeInsets(top: 0, leading: 0, bottom: 24, trailing: 0))
                .listRowBackground(Color.clear)
                .listRowSeparator(.hidden)
            }
            SharedOperationSection(viewModel: model, onHome: true)
            if let lost = model.lostGroupID, model.groupsAreVerified {
                VStack(alignment: .leading, spacing: 8) {
                    Text("Group access lost").font(.headline)
                    if model.savedDraftSources.contains(where: { $0.id.group == lost }) {
                        Button("Recover draft") { groups = true }
                    }
                    Button("Close") { model.acknowledgeLostGroup() }
                }.buttonStyle(.borderless).padding(16).shoppingCard()
                    .listRowBackground(Color.clear)
            }
            if model.group == nil {
                ShoppingStartSection(model: model, open: open)
            } else {
                if model.editingItem != nil && !model.isItemEditorPresented {
                    Button("Review product edit") {
                        focusWindow()
                        model.isItemEditorPresented = true
                    }
                }
                if model.hasRestrictedGroup {
                    Label("View only", systemImage: "eye").foregroundStyle(.textSecondary)
                }
                if !model.items.isEmpty {
                    products
                } else if model.readFailure == nil && !model.isBusy && model.storesAreVerified {
                    emptyState
                        .listRowBackground(Color.clear)
                        .listRowSeparator(.hidden)
                }
            }
        }
        .sheet(isPresented: $groups) {
            NavigationStack {
                ShoppingGroupsView(model: model).toolbar {
                    ToolbarItem(placement: .cancellationAction) {
                        Button("Close", systemImage: "xmark") { groups = false }
                    }
                }
            }
        }
        .listStyle(.plain)
        .listRowSeparator(.hidden)
        .scrollContentBackground(.hidden)
        .contentMargins(.horizontal, ShoppingGeometry.margin, for: .scrollContent)
        .contentMargins(.top, ShoppingGeometry.margin, for: .scrollContent)
        .environment(\.defaultMinListRowHeight, 0)
        .scrollDismissesKeyboard(.interactively)
        .onChange(of: model.isItemEditorPresentationActive) { _, active in
            if !active { focused = editedID }
        }
        .shoppingAlert(
            Text("Cancel pending product?"), isPresented: $confirmingRemoval, presenting: removal
        ) { item in
            ShoppingAlertActions(
                primaryTitle: Text("No longer needed"), primaryRole: .destructive,
                secondaryTitle: Text("Keep product")
            ) {
                Task { await model.cancelItem(item) }
            } cancel: {}
        } message: { item in
            Text("Remove \(item.name) from the group’s pending list without recording a purchase?")
        }
    }

    @ViewBuilder private var emptyState: some View {
        if let store = model.closedHomeStore {
            VStack(spacing: 8) {
                Text(verbatim: store.name).font(.headline)
                if model.isAdministrator {
                    Text("Store archived. Restore it in Settings or choose another.")
                } else {
                    Text("Store archived. Ask the administrator to restore it.")
                }
                if !model.stores.isEmpty {
                    Button("Change store") { open(.stores) }.frame(minHeight: 44)
                } else if model.isAdministrator {
                    Button("Settings") { open(.settings) }.frame(minHeight: 44)
                }
            }
            .multilineTextAlignment(.center)
            .frame(maxWidth: .infinity).padding(16).shoppingCard()
        } else if model.stores.isEmpty {
            ContentUnavailableView("No stores yet", systemImage: "cart")
        } else if model.selectedStoreID == nil {
            if !showsSelector { Text("Select a store").foregroundStyle(.textSecondary) }
        } else if model.storeItemsState == .loaded {
            if model.completedStorePurchase {
                VStack(spacing: 12) {
                    Image(systemName: "checkmark.circle").font(.largeTitle).foregroundStyle(.appPrimary)
                        .accessibilityHidden(true)
                    Text("Purchase completed").font(.title2.bold())
                }
                .frame(maxWidth: .infinity).padding(.vertical, 32)
            } else {
                ContentUnavailableView("No pending products", systemImage: "cart")
                if !writing && model.canPerformShopping { SharedEmptyStoreArchiveSection(viewModel: model) }
            }
        } else if let message = model.storeItemsMessage {
            Text(message).foregroundStyle(.textSecondary)
        }
    }

    private var products: some View {
        let items = model.items
        let revised = Set(model.purchaseRevisions.map(\.id))
        return ForEach(items.enumerated(), id: \.element.id) { index, item in
            let marked = model.isPurchaseSelected(item)
            let first = index == 0
            let last = index == items.count - 1
            let radius = ShoppingGeometry.radius
            let shape = UnevenRoundedRectangle(
                topLeadingRadius: first ? radius : 0, bottomLeadingRadius: last ? radius : 0,
                bottomTrailingRadius: last ? radius : 0, topTrailingRadius: first ? radius : 0
            )
            ShoppingProductRow(
                name: item.name, quantity: item.quantity, selected: marked,
                modified: revised.contains(item.id),
                nameChanged: model.highlights?.names.contains(item.id) == true,
                quantityChanged: model.highlights?.quantities.contains(item.id) == true,
                readOnly: model.hasRestrictedGroup,
                canEdit: false,
                refreshing: model.refreshingList
            ) {
                toggle(item)
            } edit: {
                edit(item)
            }
            .disabled(!model.hasRestrictedGroup && (!model.canPerformShopping || model.storeItemsState != .loaded))
            .accessibilityFocused($focused, equals: item.id)
            .overlay(alignment: .bottom) {
                if !last && marked == model.isPurchaseSelected(items[index + 1]) {
                    Divider().padding(.leading, model.hasRestrictedGroup ? ShoppingGeometry.margin : 50)
                }
            }
            .id(item.id)
            .overlay(alignment: .leading) {
                if model.highlights?.added.contains(item.id) == true || model.recentAddition?.rows.contains(where: { $0.id == item.id }) == true {
                    Capsule().fill(.appPrimary).frame(width: 4).padding(.vertical, 8)
                }
            }
            .clipShape(shape)
            .listRowInsets(EdgeInsets())
            .listRowBackground(Color.clear)
            .listRowSeparator(.hidden)
            .modifier(HomeProductActions(
                canEdit: model.canChangeItem(item), canRemove: model.canCancelItem(item),
                edit: { edit(item) },
                remove: {
                    removal = item
                    confirmingRemoval = true
                }
            ))
        }
    }

    private func focusWindow() {
        if let windowID { model.windows.focus(windowID, locked: model.hasSharedSheet) }
    }

    private func edit(_ item: SharedItem) {
        focusWindow()
        editedID = item.id
        model.beginEditingItem(item)
    }
}

/// Use one action source at a time. List can synthesize rotor entries from swipe actions.
private struct HomeProductActions: ViewModifier {
    @Environment(\.accessibilityVoiceOverEnabled) private var voiceOver
    let canEdit: Bool
    let canRemove: Bool
    let edit: () -> Void
    let remove: () -> Void

    func body(content: Content) -> some View {
        if voiceOver {
            content.accessibilityActions {
                if canEdit { Button("Edit", action: edit) }
                if canRemove { Button("Remove", role: .destructive, action: remove) }
            }
        } else {
            content.swipeActions(edge: .trailing, allowsFullSwipe: false) {
                if canRemove {
                    Button("Remove", systemImage: "trash", role: .destructive, action: remove)
                        .labelStyle(.iconOnly)
                }
                if canEdit {
                    Button("Edit", systemImage: "pencil", action: edit)
                        .labelStyle(.iconOnly).tint(.appPrimary).accessibilityIdentifier("home.edit")
                }
            }
        }
    }
}
