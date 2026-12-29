import SwiftUI

struct ShoppingProgressButton: View {
    let title: LocalizedStringKey
    var busy = false
    var outlined = false
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            Text(title)
                .font(.headline)
                .multilineTextAlignment(.center)
                .fixedSize(horizontal: false, vertical: true)
                .opacity(busy ? 0 : 1)
                .padding(.horizontal, 12).padding(.vertical, 8)
                .frame(minWidth: ShoppingGeometry.target, maxWidth: .infinity,
                       minHeight: ShoppingGeometry.target)
                .foregroundStyle(ink)
                .background(outlined ? Color.clear : .purchaseFill, in: Capsule())
                .overlay {
                    if outlined { Capsule().strokeBorder(ink, lineWidth: 1.5) }
                }
        }
        .buttonStyle(.plain)
        .disabled(busy)
        .overlay {
            if busy {
                Capsule().fill(outlined ? Color.clear : .purchaseFill)
                    .overlay { ProgressView().tint(ink) }
                    .allowsHitTesting(false)
                    .accessibilityHidden(true)
            }
        }
        .accessibilityLabel(Text(title))
        .accessibilityValue(busy ? Text("In progress") : Text(""))
    }

    private var ink: Color { outlined ? .appPrimary : .onPrimary }
}
