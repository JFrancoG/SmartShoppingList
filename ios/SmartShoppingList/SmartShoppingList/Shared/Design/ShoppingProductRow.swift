import SwiftUI

struct ShoppingProductRow: View {
    let name: String
    let quantity: String?
    let selected: Bool
    var modified = false
    var nameChanged = false
    var quantityChanged = false
    var readOnly = false
    var canEdit = true
    var refreshing = false
    let toggle: () -> Void
    let edit: () -> Void
    @Environment(\.dynamicTypeSize) private var size
    @Environment(\.accessibilityReduceMotion) private var reduced
    @Environment(\.accessibilityDifferentiateWithoutColor) private var symbols

    var body: some View {
        if readOnly {
            content.accessibilityElement(children: .combine)
        } else {
            Button(action: toggle) { content }
                .buttonStyle(ShoppingListRowButtonStyle(refreshing: refreshing))
                .accessibilityLabel(Text(verbatim: [name, quantity].compactMap { $0 }.joined(separator: ", ")))
                .accessibilityValue(modified ? Text("Modified") : Text(""))
                .accessibilityAddTraits(selected ? .isSelected : [])
                .accessibilityActions {
                    if canEdit { Button("Edit product", action: edit) }
                }
                .animation(ShoppingMotion.selection.animation(reduced: reduced), value: selected)
        }
    }

    private var content: some View {
        HStack(alignment: .firstTextBaseline, spacing: ShoppingGeometry.gap) {
            if !readOnly {
                Image(systemName: selected ? "checkmark.circle.fill" : "circle")
                    .font(.title2).dynamicTypeSize(...DynamicTypeSize.accessibility1)
                    .foregroundStyle(selected ? Color.appPrimary : .textSecondary)
                    .accessibilityHidden(true)
            }
            ViewThatFits(in: .horizontal) {
                if !size.isAccessibilitySize {
                    HStack(spacing: ShoppingGeometry.gap) {
                        title.fixedSize()
                        Spacer(minLength: 0)
                        amount.fixedSize()
                    }
                }
                VStack(alignment: .leading, spacing: 4) {
                    title
                    amount
                }.frame(maxWidth: .infinity, alignment: .leading)
            }
            if modified {
                Image(systemName: symbols ? "pencil.circle" : "circle.fill")
                    .font(symbols ? .body : .system(size: 8))
                    .foregroundStyle(.warning)
                    .accessibilityHidden(true)
            }
        }
        .padding(.horizontal, ShoppingGeometry.margin)
        .padding(.vertical, ShoppingGeometry.gap)
        .frame(maxWidth: .infinity, minHeight: ShoppingGeometry.productHeight)
        .background(selected ? Color.selectedProduct : .surface)
        .contentShape(Rectangle())
    }

    private var title: some View {
        Text(verbatim: name).font(.body).foregroundStyle(nameChanged ? Color.appPrimary : .textPrimary)
            .fontWeight(nameChanged ? .semibold : nil)
            .fixedSize(horizontal: false, vertical: true)
    }

    @ViewBuilder private var amount: some View {
        if let quantity, !quantity.isEmpty {
            Text(verbatim: quantity).font(.subheadline).foregroundStyle(quantityChanged ? Color.appPrimary : .textSecondary)
                .fontWeight(quantityChanged ? .bold : nil)
                .fixedSize(horizontal: false, vertical: true)
        }
    }
}
