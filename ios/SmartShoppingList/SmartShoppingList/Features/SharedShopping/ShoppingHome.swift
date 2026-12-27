import Network
import SwiftUI

struct ShoppingHome: View {
    let model: SharedShoppingViewModel
    @Binding var composing: Bool
    @Binding var selection: TextSelection?
    @FocusState.Binding var writing: Bool
    let open: (ShoppingPanel) -> Void
    @Environment(\.dynamicTypeSize) private var size
    @Environment(\.horizontalSizeClass) private var horizontalSize
    @Environment(\.shoppingWindowID) private var windowID
    @SceneStorage("shopping.sidebar") private var sidebar = ShoppingSidebar.automatic
    @State private var feedback: ShoppingFeedbackEvent?
    @State private var limitReached = false

    var body: some View {
        GeometryReader { geometry in layout(geometry) }
            .background(.canvas)
            .tint(.appPrimary)
            .shoppingFeedback(feedback)
            .onChange(of: model.recentAddition?.id) { _, id in
                if let id, model.windows.presenter == windowID {
                    feedback = .init(id: id, signal: .addition)
                }
            }
            .onChange(of: model.purchaseFeedbackID) { _, id in
                if let id, model.windows.presenter == windowID { feedback = .init(id: id, signal: .purchase) }
            }
            .task(id: model.selectedStoreID) {
                await model.loadHomeStoreIfNeeded()
            }
            .task(id: model.highlights?.id) {
                guard let id = model.highlights?.id else { return }
                do {
                    try await Task.sleep(for: .seconds(3))
                    if model.highlights?.id == id { model.highlights = nil }
                } catch { return }
            }
            .task(id: model.accountDeletion.needsStatusRefresh) {
                guard model.accountDeletion.needsStatusRefresh else { return }
                let monitor = NWPathMonitor()
                defer { monitor.cancel() }
                var offline = false
                for await path in monitor {
                    guard !Task.isCancelled else { break }
                    if path.status == .satisfied && offline && model.windows.presenter == windowID &&
                        model.accountDeletion.canRefreshStatus && model.canRefresh {
                        await model.checkAccountDeletion()
                    }
                    offline = path.status != .satisfied
                }
            }
            .task(id: model.group?.id) {
                guard model.group != nil else { return }
                let monitor = NWPathMonitor()
                defer { monitor.cancel() }
                var offline = false
                for await path in monitor {
                    guard !Task.isCancelled else { break }
                    if path.status == .satisfied && offline && model.windows.presenter == windowID &&
                        model.canRefresh && !model.accountDeletion.blocksAccountUse && !model.isItemEditorPresented {
                        await model.refresh()
                    }
                    offline = path.status != .satisfied
                }
            }
            .task(id: limitReached) {
                guard limitReached else { return }
                do {
                    try await Task.sleep(for: .seconds(3))
                    limitReached = false
                } catch { return }
            }
            .onChange(of: model.submissionFailureID) { _, id in
                if let id, model.windows.presenter == windowID { feedback = .init(id: id, signal: .failedWrite) }
            }
            .onChange(of: selectionCount) { _, count in
                if count < 50 { limitReached = false }
                if count == 0 { composing = false }
            }
            .onChange(of: model.group?.id) { _, _ in
                model.closeStoreQuery()
                limitReached = false
            }
    }

    private func layout(_ geometry: GeometryProxy) -> some View {
        let wide = horizontalSize == .regular && geometry.size.width >= 820
        let split = wide && sidebar.visible(width: geometry.size.width, largestText: size == .accessibility5)
        let landscape = geometry.size.width > geometry.size.height
        let toggleSidebar: (() -> Void)? = wide ? { showSidebar() } : nil
        return HStack(spacing: 0) {
            if split {
                sidebarContent
                    .frame(width: 280)
                    .background(.surface)
                    .gesture(DragGesture(minimumDistance: 40).onEnded { value in
                        if value.translation.width < -abs(value.translation.height) { sidebar = .hidden }
                    })
                Divider()
            }
            VStack(spacing: 0) {
                if !split {
                    ShoppingHomeHeader(
                        model: model, open: open, sidebar: toggleSidebar,
                        compactStore: writing && horizontalSize == .compact
                    )
                    .padding(.horizontal, ShoppingGeometry.margin)
                }
                ShoppingHomeList(
                    model: model, showsSelector: !split && !(writing && horizontalSize == .compact),
                    open: open, toggle: toggle, writing: writing || composing
                )
                .safeAreaInset(edge: .bottom, spacing: 8) {
                    if model.draft.hasLoaded && !model.accountDeletion.blocksAccountUse && !model.requiresDeletedAccountCleanup {
                        ShoppingHomeControls(
                            model: model, draft: model.draft, composing: $composing, selection: $selection,
                            writing: $writing, limitReached: limitReached, compact: geometry.size.height < 350,
                            open: open
                        )
                        .padding(.horizontal, ShoppingGeometry.margin)
                        .padding(.bottom, 4)
                    }
                }
            }
            .frame(maxWidth: landscape && size == .accessibility5 ? 882 : 696)
            .frame(maxWidth: .infinity)
        }
    }

    private var selectionCount: Int { model.purchaseSelection.count }

    private func showSidebar() { sidebar = .shown }

    private var sidebarContent: some View {
        VStack {
            ShoppingHomeHeader(model: model, open: open, sidebar: { sidebar = .hidden })
                .padding(.horizontal, 12)
            List {
                if !model.stores.isEmpty {
                    Button("Find store", systemImage: "magnifyingglass") { open(.stores) }
                        .disabled(!model.canQueryStore || model.draft.activity != .idle)
                }
                ForEach(model.stores) { store in
                    Button {
                        Task { await model.chooseHomeStore(store) }
                    } label: {
                        HStack {
                            Text(verbatim: store.name).foregroundStyle(.textPrimary)
                            Spacer()
                            let count = store.id == model.selectedStoreID ? model.homePendingCount : store.pendingItemCount ?? 0
                            if count > 0 { Text(count, format: .number).font(.subheadline.weight(.semibold)) }
                        }.frame(minHeight: ShoppingGeometry.target)
                    }
                    .listRowBackground(store.id == model.selectedStoreID ? Color.selectedProduct : .surface)
                    .accessibilityAddTraits(store.id == model.selectedStoreID ? .isSelected : [])
                    .disabled(!model.canQueryStore)
                }
            }.listStyle(.plain)
        }
    }

    private func toggle(_ item: SharedItem) {
        guard model.canTogglePurchaseItem(item) else {
            if model.purchaseSelection.count == 50 && !limitReached && model.canPerformShopping {
                limitReached = true
                feedback = .init(id: UUID(), signal: .blockedAction)
            }
            return
        }
        writing = false
        composing = false
        let wasSelected = model.isPurchaseSelected(item)
        model.togglePurchaseItem(item)
        if wasSelected != model.isPurchaseSelected(item) {
            feedback = .init(id: UUID(), signal: wasSelected ? .deselection : .selection)
        }
    }
}
