import SwiftUI

/// Keep visible rows steady while access is revalidated. The button remains disabled.
struct ShoppingListRowButtonStyle: ButtonStyle {
    @Environment(\.isEnabled) private var isEnabled
    let refreshing: Bool

    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .opacity(isEnabled || refreshing ? (configuration.isPressed ? 0.6 : 1) : 0.5)
    }
}
