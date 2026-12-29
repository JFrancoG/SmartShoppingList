#if DEBUG
import SwiftUI

private struct ReviewExample: View {
    let model: SharedShoppingViewModel
    let recovery: Bool
    @State private var draft: ShoppingDraftViewModel

    init(model: SharedShoppingViewModel, recovery: Bool = false) {
        self.model = model
        self.recovery = recovery
        let first = ShoppingDraftItem(name: "Leche sin lactosa", quantity: "2 briks", store: "Mercadona Centro")
        let rows = [
            first,
            ShoppingDraftItem(name: "Manzanas", quantity: "1 kg", store: first.store),
            ShoppingDraftItem(name: "Pan integral", store: "Día Norte"),
            ShoppingDraftItem(name: "Yogures", quantity: "6", store: "Día Norte"),
            ShoppingDraftItem(name: "Leche sin lactosa", quantity: "3 litros", store: first.store)
        ]
        let snapshot = ShoppingDraftSnapshot(items: rows, lastInputIDs: recovery ? nil : rows.dropLast().map(\.id),
                                             recoveredIDs: recovery ? [first.id] : nil)
        _draft = State(initialValue: DraftPreviewSupport.viewModel(snapshot: snapshot, state: .content))
    }

    var body: some View {
        ShoppingDraftSheet(model: model, draft: draft)
    }
}

#Preview("Revisar · Tiendas", traits: .sharedShopping(.group)) {
    @Previewable @Environment(SharedShoppingViewModel.self) var model
    ReviewExample(model: model)
}

#Preview("Revisar · Recuperación", traits: .sharedShopping(.group)) {
    @Previewable @Environment(SharedShoppingViewModel.self) var model
    ReviewExample(model: model, recovery: true).preferredColorScheme(.dark)
}

#Preview("Revisar · AX5", traits: .sharedShopping(.group)) {
    @Previewable @Environment(SharedShoppingViewModel.self) var model
    ReviewExample(model: model).dynamicTypeSize(.accessibility5)
}
#endif
