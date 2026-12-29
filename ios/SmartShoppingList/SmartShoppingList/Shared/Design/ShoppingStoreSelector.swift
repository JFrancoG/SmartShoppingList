import SwiftUI

struct ShoppingStoreSelector: View {
    let name: String
    let count: Int?
    var refreshing = false
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            ViewThatFits(in: .horizontal) {
                HStack(spacing: ShoppingGeometry.gap) {
                    title.fixedSize()
                    Spacer(minLength: 0)
                    indicator.fixedSize()
                }
                VStack(alignment: .trailing, spacing: ShoppingGeometry.gap) {
                    title.frame(maxWidth: .infinity, alignment: .leading)
                    indicator
                }
            }
            .frame(minHeight: ShoppingGeometry.target)
            .padding(.horizontal, ShoppingGeometry.margin).padding(.vertical, 4)
            .shoppingCard()
        }
        .buttonStyle(ShoppingListRowButtonStyle(refreshing: refreshing))
        .accessibilityLabel(Text(verbatim: name))
        .accessibilityValue(count.map { Text("Pending products · \($0)") } ?? Text(""))
        .accessibilityHint("Change store")
    }

    private var title: some View {
        Text(verbatim: name).font(.headline).multilineTextAlignment(.leading)
            .fixedSize(horizontal: false, vertical: true)
    }

    private var indicator: some View {
        HStack(spacing: ShoppingGeometry.gap) {
            if let count, count > 0 {
                Text(count, format: .number).font(.subheadline.weight(.semibold))
                    .foregroundStyle(.appPrimary)
                    .padding(.horizontal, 10).padding(.vertical, 3)
                    .background(.selectedProduct, in: Capsule())
            }
            Image(systemName: "chevron.down").font(.subheadline.weight(.medium))
        }.foregroundStyle(.textSecondary)
    }
}
