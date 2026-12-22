import SwiftUI

struct ShoppingSheetActions<Secondary: View, Primary: View>: View {
    @ViewBuilder let secondary: () -> Secondary
    @ViewBuilder let primary: () -> Primary

    var body: some View {
        ViewThatFits(in: .horizontal) {
            HStack(spacing: ShoppingGeometry.gap) {
                secondary().fixedSize()
                primary().fixedSize()
            }
            VStack(spacing: ShoppingGeometry.gap) {
                primary()
                secondary()
            }
        }
        .frame(maxWidth: 440)
    }
}
