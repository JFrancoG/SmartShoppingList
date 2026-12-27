import Foundation

enum ShoppingPanel: String, Identifiable {
    case settings, draft, newInput, pendingAddition, stores, createGroup
    var id: String { rawValue }
}

enum ShoppingSidebar: String {
    case automatic, shown, hidden

    func visible(width: CGFloat, largestText: Bool) -> Bool {
        guard width >= 820, self != .hidden else { return false }
        return self == .shown || !largestText || width >= 1_080
    }
}

extension SharedShoppingViewModel {
    var homeStore: SharedStore? {
        stores.first { $0.id == selectedStoreID && $0.groupId == group?.id }
    }

    var homePendingCount: Int {
        storeItemsState == .loaded ? items.count : homeStore?.pendingItemCount ?? 0
    }

    func chooseHomeStore(_ store: SharedStore) async {
        guard canQueryStore, storeQuery.activity == .idle, store.groupId == group?.id,
              stores.contains(where: { $0.id == store.id }) else { return }
        closeStoreQuery()
        guard selectedStoreID != store.id || storeItemsState != .loaded else { return }
        selectedStoreID = store.id
        await loadSelectedStore()
    }

    func beginHomeProduct() {
        guard !draftIsLocked, draft.canAddItem, draft.activity == .idle else { return }
        draft.beginAddingItem()
        if let store = homeStore { draft.editorItem.store = store.name }
    }

    func loadHomeStoreIfNeeded() async {
        guard selectedStoreID != nil, storeItemsState == .notLoaded else { return }
        await loadSelectedStore()
    }
}
