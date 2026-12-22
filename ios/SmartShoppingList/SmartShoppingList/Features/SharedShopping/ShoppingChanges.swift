import Foundation

struct PurchaseRevision: Identifiable, Equatable {
    let original: SharedItem
    let current: SharedItem
    var id: UUID { original.id }
}

struct DepartedProduct: Identifiable, Equatable {
    enum Reason: Hashable {
        case bought, removed, moved(UUID), unavailable
    }

    let product: SharedItem
    let reason: Reason
    var id: UUID { product.id }

    init(_ original: SharedItem, evidence: SharedItem?, stores: [SharedStore]) {
        guard let evidence, evidence.id == original.id, evidence.groupId == original.groupId,
              evidence.version > original.version else {
            product = original
            reason = .unavailable
            return
        }
        product = evidence
        switch evidence.status {
        case "purchased": reason = .bought
        case "cancelled": reason = .removed
        case "pending" where evidence.storeId != original.storeId && stores.contains(where: {
            $0.id == evidence.storeId && $0.groupId == original.groupId
        }): reason = .moved(evidence.storeId)
        default: reason = .unavailable
        }
    }
}

struct ShoppingHighlights {
    let id = UUID()
    var added = Set<UUID>()
    var names = Set<UUID>()
    var quantities = Set<UUID>()

    init(previous: [SharedItem], current: [SharedItem]) {
        let old = Dictionary(previous.map { ($0.id, $0) }, uniquingKeysWith: { first, _ in first })
        for item in current {
            guard let before = old[item.id] else {
                added.insert(item.id)
                continue
            }
            if before.name != item.name { names.insert(item.id) }
            if before.quantity != item.quantity { quantities.insert(item.id) }
        }
    }
}
