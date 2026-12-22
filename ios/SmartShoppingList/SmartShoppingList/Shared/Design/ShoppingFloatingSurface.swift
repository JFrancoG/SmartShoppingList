import SwiftUI

private struct ShoppingFloatingSurface: ViewModifier {
    let tint: Color
    let menu: Bool
    let notice: Bool
    @Environment(\.colorScheme) private var scheme
    @Environment(\.colorSchemeContrast) private var contrast
    @Environment(\.accessibilityReduceTransparency) private var solid

    func body(content: Content) -> some View {
        let shape = RoundedRectangle(cornerRadius: menu ? ShoppingGeometry.radius : 28)
        let high = contrast == .increased
        let dark = scheme == .dark
        content.background {
            if solid {
                shape.fill(.surface)
            } else {
                let base = notice && dark && !high ? Color(.sRGB, white: 0.085, opacity: 0.86) : .clear
                shape.fill(menu ? Color.surface.opacity(0.52) : base)
                    .glassEffect(.regular, in: shape)
            }
            if !high {
                shape.fill(tint.opacity(dark ? 0.095 : 0.05))
            }
        }
        .overlay {
            if high || solid {
                shape.strokeBorder(high ? Color.textSecondary : .border, lineWidth: high ? 2 : 1)
                    .allowsHitTesting(false)
            }
        }
        .shadow(color: .black.opacity(solid ? 0 : 0.09), radius: 6, y: 3)
    }
}

extension View {
    func shoppingFloatingSurface(tint: Color = .clear, menu: Bool = false, notice: Bool = false) -> some View {
        modifier(ShoppingFloatingSurface(tint: tint, menu: menu, notice: notice))
    }
}
