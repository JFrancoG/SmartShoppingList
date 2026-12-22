#if DEBUG
import SwiftUI

private struct ShoppingConflictPreview: PreviewModifier {
    static func makeSharedContext() async throws -> SharedShoppingViewModel {
        let fixture = try SharedPreviewFixture.sample()
        let model = SharedPreviewSupport.viewModel(fixture: fixture, state: .group, simulateConflict: true)
        await SharedPreviewSupport.prepare(model, fixture: fixture, state: .group)
        await model.finalizePurchase()
        return model
    }

    func body(content: Content, context: SharedShoppingViewModel) -> some View {
        content.environment(context).environment(\.usesPreparedShoppingPreview, true)
    }
}

#Preview("Compra sin confirmar", traits: .modifier(ShoppingConflictPreview())) {
    @Previewable @Environment(SharedShoppingViewModel.self) var model
    SharedRootView(viewModel: model)
}

#Preview("Revisar cambios", traits: .modifier(ShoppingConflictPreview())) {
    @Previewable @Environment(SharedShoppingViewModel.self) var model
    SharedRootView(viewModel: model)
        .sheet(isPresented: .constant(true)) { PurchaseChangesSheet(model: model, review: true) }
}
#endif
