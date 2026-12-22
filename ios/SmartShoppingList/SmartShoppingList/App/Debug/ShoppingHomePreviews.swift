#if DEBUG
import SwiftUI

#Preview("Comprar · Sin selección", traits: .modifier(ShoppingBaseline(count: 0))) {
    @Previewable @Environment(SharedShoppingViewModel.self) var model
    SharedRootView(viewModel: model)
}

#Preview("Comprar · Selección", traits: .modifier(ShoppingBaseline(count: 4))) {
    @Previewable @Environment(SharedShoppingViewModel.self) var model
    SharedRootView(viewModel: model)
}

#Preview("Comprar · AX5", traits: .modifier(ShoppingBaseline(count: 4))) {
    @Previewable @Environment(SharedShoppingViewModel.self) var model
    SharedRootView(viewModel: model).dynamicTypeSize(.accessibility5).preferredColorScheme(.dark)
}

#Preview("Comprar · Sin sesión", traits: .sharedShopping(.signedOut)) {
    @Previewable @Environment(SharedShoppingViewModel.self) var model
    SharedRootView(viewModel: model)
}

#Preview("Comprar · Vacío", traits: .sharedShopping(.emptyStore)) {
    @Previewable @Environment(SharedShoppingViewModel.self) var model
    SharedRootView(viewModel: model)
}

#Preview("Comprar · Consulta", traits: .sharedShopping(.premiumRestricted)) {
    @Previewable @Environment(SharedShoppingViewModel.self) var model
    SharedRootView(viewModel: model)
}

private struct ShoppingLongList: PreviewModifier {
    static func makeSharedContext() async throws -> SharedShoppingViewModel {
        let products = ShoppingGallery.products(50).map {
            ShoppingDraftItem(name: $0.name, quantity: $0.amount ?? "", store: "Mercadona Centro")
        }
        let fixture = try SharedPreviewFixture.sample(products: products)
        let model = SharedPreviewSupport.viewModel(fixture: fixture, state: .group)
        await SharedPreviewSupport.prepare(model, fixture: fixture, state: .group)
        for item in model.items where !model.isPurchaseSelected(item) {
            model.togglePurchaseItem(item)
        }
        return model
    }

    func body(content: Content, context: SharedShoppingViewModel) -> some View {
        content.environment(context).environment(\.usesPreparedShoppingPreview, true)
    }
}

#Preview("Comprar · Límite", traits: .modifier(ShoppingLongList())) {
    @Previewable @Environment(SharedShoppingViewModel.self) var model
    SharedRootView(viewModel: model)
}

#Preview("Comprar · 375 pt", traits: .fixedLayout(width: 375, height: 812), .modifier(ShoppingBaseline(count: 4))) {
    @Previewable @Environment(SharedShoppingViewModel.self) var model
    SharedRootView(viewModel: model).environment(\.horizontalSizeClass, .compact)
}

#Preview("Comprar · 520 pt", traits: .fixedLayout(width: 520, height: 900), .modifier(ShoppingBaseline(count: 4))) {
    @Previewable @Environment(SharedShoppingViewModel.self) var model
    SharedRootView(viewModel: model).environment(\.horizontalSizeClass, .compact)
}

#Preview("Comprar · 820 pt", traits: .fixedLayout(width: 820, height: 900), .modifier(ShoppingBaseline(count: 4))) {
    @Previewable @Environment(SharedShoppingViewModel.self) var model
    SharedRootView(viewModel: model).environment(\.horizontalSizeClass, .regular)
}
#endif
