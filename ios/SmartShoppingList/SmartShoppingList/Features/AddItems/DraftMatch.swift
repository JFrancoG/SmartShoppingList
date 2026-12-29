import Foundation

struct DraftMatch: Identifiable {
    let original: ShoppingDraftItem
    let new: ShoppingDraftItem
    var id: UUID { new.id }
    var sameUnit: Bool {
        func unit(_ value: String) -> String {
            String(value.lowercased().filter(\.isLetter))
        }
        return !original.quantity.isEmpty && !new.quantity.isEmpty && unit(original.quantity) == unit(new.quantity)
    }

    @MainActor static func pairs(_ draft: ShoppingDraftViewModel) -> [Self] {
        guard !draft.recoveredIDs.isEmpty else { return [] }
        let rows = draft.items + draft.overflow
        let originals = rows.filter { draft.recoveredIDs.contains($0.id) }
        return rows.compactMap { item in
            guard !draft.recoveredIDs.contains(item.id), let match = originals.first(where: {
                $0.name.localizedCaseInsensitiveCompare(item.name) == .orderedSame &&
                $0.store.localizedCaseInsensitiveCompare(item.store) == .orderedSame
            }) else { return nil }
            return Self(original: match, new: item)
        }
    }
}
