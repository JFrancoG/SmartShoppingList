import SwiftUI

struct ShoppingSheetActions<Secondary: View, Primary: View>: View {
    var equalWidth = false
    @ViewBuilder let secondary: () -> Secondary
    @ViewBuilder let primary: () -> Primary

    var body: some View {
        ViewThatFits(in: .horizontal) {
            HStack(spacing: ShoppingGeometry.gap) {
                if equalWidth {
                    secondary().frame(maxWidth: .infinity)
                    primary().frame(maxWidth: .infinity)
                } else {
                    secondary().fixedSize()
                    primary().fixedSize()
                }
            }
            VStack(spacing: ShoppingGeometry.gap) {
                primary()
                secondary()
            }
        }
        .frame(maxWidth: 440)
    }
}
