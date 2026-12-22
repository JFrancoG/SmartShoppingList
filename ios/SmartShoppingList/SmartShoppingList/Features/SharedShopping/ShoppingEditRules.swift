import Foundation

enum EditStoreIssue: Equatable {
    case unverified, full, unavailable, limit, ambiguous, archived

    var message: LocalizedStringResource {
        switch self {
        case .unverified: "Store availability could not be verified."
        case .full: "Store full. Choose another or finish pending products."
        case .unavailable: "Store unavailable. Choose another store."
        case .limit: "Active store limit reached."
        case .ambiguous: "Choose the matching store from the menu."
        case .archived: "Store archived. Restore it in Settings or choose another."
        }
    }
}

extension SharedShoppingViewModel {
    var editMatch: SharedStore? {
        guard editStoreID == nil else { return nil }
        let matches = storeCandidates(for: editNewStore)
        return matches.count == 1 ? matches.first : nil
    }

    var editAdministratorName: String? {
        groupMembers.first { $0.id == group?.administratorUserId }?.visibleName
    }

    var editStoreIssue: EditStoreIssue? {
        guard let original = editingItem else { return nil }
        guard groupsAreVerified, storesAreVerified, storeItemsState == .loaded else { return .unverified }
        if let id = editStoreID ?? editMatch?.id {
            guard let store = stores.first(where: { $0.id == id && $0.groupId == original.groupId }) else {
                return archivedStores.contains { $0.id == id } ? .archived : .unavailable
            }
            if id == original.storeId { return nil }
            guard let capabilities = store.capabilities else { return .unverified }
            return capabilities.canAddItems ? nil : .full
        }
        guard editFieldError(.store, required: true) == nil else { return nil }
        if !storeCandidates(for: editNewStore).isEmpty { return .ambiguous }
        if storeManagementState == .loaded, archivedStores.contains(where: {
            Self.storeNameKey($0.name) == Self.storeNameKey(editNewStore)
        }) { return .archived }
        guard let groupCapacity else { return .unverified }
        return groupCapacity.canCreateStore ? nil : .limit
    }

    func editFieldError(_ field: DraftField, required: Bool) -> LocalizedStringResource? {
        let value: String
        switch field {
        case .name: value = editName
        case .quantity: value = editQuantity
        case .store:
            guard editStoreID == nil else { return nil }
            value = editNewStore
        }
        guard let clean = ShoppingDraftRules.normalized(value),
              !value.unicodeScalars.contains(where: { $0.properties.generalCategory == .control && !$0.properties.isWhitespace })
        else { return "Remove unsupported characters." }
        let extra = max(value.unicodeScalars.count, clean.unicodeScalars.count) - ShoppingDraftRules.maximumLength(for: field)
        if extra > 0 { return extra == 1 ? "1 character over" : "\(extra) characters over" }
        if required && clean.isEmpty && field != .quantity {
            return field == .name ? "Enter a product name." : "Enter a store name."
        }
        return nil
    }

    var editHasChanges: Bool {
        guard let item = editingItem else { return false }
        return editName != item.name || editQuantity != (item.quantity ?? "") || editStoreID != item.storeId
    }

    var editItemMissing: Bool {
        editingItem != nil && groupsAreVerified && storeItemsState == .loaded && latestEditingItem == nil
    }
}
