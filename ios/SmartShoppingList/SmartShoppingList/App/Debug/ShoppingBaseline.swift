#if DEBUG
import SwiftUI

/// Run the existing presentation with the same five products as ShoppingGallery.
struct ShoppingBaseline: PreviewModifier {
    let count: Int

    static func makeSharedContext() async throws -> [Int: SharedShoppingViewModel] {
        let products = ShoppingGallery.products(5).map { item in
            ShoppingDraftItem(name: item.name, quantity: item.amount ?? "", store: "Mercadona Centro")
        }
        let fixture = try SharedPreviewFixture.sample(products: products)
        var models: [Int: SharedShoppingViewModel] = [:]
        for selection in [0, 4] {
            let model = SharedPreviewSupport.viewModel(fixture: fixture, state: .group)
            await SharedPreviewSupport.prepare(model, fixture: fixture, state: .group)
            for (index, item) in model.items.enumerated() where model.isPurchaseSelected(item) != (index < selection) {
                model.togglePurchaseItem(item)
            }
            models[selection] = model
        }
        return models
    }

    func body(content: Content, context: [Int: SharedShoppingViewModel]) -> some View {
        content.environment(context[count])
            .environment(\.usesPreparedShoppingPreview, true)
    }
}

#Preview("Antes · 0", traits: .modifier(ShoppingBaseline(count: 0))) {
    @Previewable @Environment(SharedShoppingViewModel.self) var model
    SharedGroupView(viewModel: model)
}

#Preview("Antes · 4", traits: .modifier(ShoppingBaseline(count: 4))) {
    @Previewable @Environment(SharedShoppingViewModel.self) var model
    SharedGroupView(viewModel: model)
}

#Preview("Antes · Sin conexión", traits: .sharedShopping(.offline)) {
    @Previewable @Environment(SharedShoppingViewModel.self) var model
    SharedGroupView(viewModel: model)
}

#Preview("Antes · Vacío", traits: .sharedShopping(.emptyStore)) {
    @Previewable @Environment(SharedShoppingViewModel.self) var model
    SharedGroupView(viewModel: model)
}
#endif
