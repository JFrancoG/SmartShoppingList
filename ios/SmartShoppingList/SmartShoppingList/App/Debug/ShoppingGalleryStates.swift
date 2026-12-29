#if DEBUG
import SwiftUI

#Preview("Desconectado · ES") { ShoppingGallery(items: [], messages: [.offline]) }
#Preview("Sin selección") { ShoppingGallery() }
#Preview("Vacío") { ShoppingGallery(items: []) }
#Preview("Botones · En curso") {
    ShoppingSheet(title: "Review") {
        ShoppingSheetActions {
            ShoppingProgressButton(title: "Cancel", outlined: true) {}
        } primary: {
            ShoppingProgressButton(title: "Add products", busy: true) {}
        }
    }
}
#Preview("Dictado") { ShoppingGallery(messages: [.listening]) }
#Preview("Interpretación") { ShoppingGallery(messages: [.interpreting]) }
#Preview("Deshacer") { ShoppingGallery(messages: [.removed]) }
#Preview("Una fila") { ShoppingGallery(items: ShoppingGallery.products(1), messages: [.added]) }
#Preview("Cuatro filas") { ShoppingGallery(items: ShoppingGallery.products(4)) }
#Preview("Límite") { ShoppingGallery(items: ShoppingGallery.products(50)) }
#Preview("Premium") { ShoppingGallery(items: ShoppingGallery.products(51), selected: Set(0..<50)) }
#endif
