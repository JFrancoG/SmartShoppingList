import Foundation

/// Local metadata in the pending credential. Never encoded into an HTTP request.
struct DraftDelivery: Codable, Equatable {
    struct Part: Codable, Equatable, Identifiable {
        let request: AddItemsRequest
        let rows: [ShoppingDraftItem]
        var id: UUID { request.operationId }
    }

    var remaining: [Part]
    var confirmed = 0
    var needsApproval = true
    var receipt: [SharedItem]?
    var origin: DraftScope?
    var total: Int { confirmed + remaining.count }

    init?(request: AddItemsRequest, rows: [ShoppingDraftItem], origin: DraftScope?) {
        self.origin = origin
        guard rows.count == request.items.count, (2...50).contains(rows.count) else { return nil }
        var groups: [[Int]] = []
        for i in rows.indices {
            if let index = groups.firstIndex(where: { request.items[$0[0]].store == request.items[i].store }) {
                groups[index].append(i)
            } else {
                groups.append([i])
            }
        }
        if groups.count == 1 {
            let middle = rows.count / 2
            groups = [Array(0..<middle), Array(middle..<rows.count)]
        }
        remaining = groups.map { indices in
            Part(request: AddItemsRequest(operationId: UUID(), items: indices.map { request.items[$0] }),
                 rows: indices.map { rows[$0] })
        }
    }
}
