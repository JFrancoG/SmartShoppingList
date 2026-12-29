import SwiftUI

struct SharedPremiumProductLabel: View {
    let product: SharedSubscriptionProduct
    var selected = false
    var savings: Int?

    var body: some View {
        HStack(spacing: 12) {
            Image(systemName: selected ? "checkmark.circle.fill" : "circle")
                .foregroundStyle(selected ? Color.appPrimary : Color.textSecondary)
                .dynamicTypeSize(...DynamicTypeSize.accessibility1).accessibilityHidden(true)
            VStack(alignment: .leading, spacing: 4) {
                ViewThatFits(in: .horizontal) {
                    HStack { name.fixedSize(); Spacer(); price.fixedSize() }
                    VStack(alignment: .leading) { name; price }
                }
                if let savings {
                    Text("Save \(savings)%").font(.subheadline.bold()).foregroundStyle(.appPrimary)
                }
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading).frame(minHeight: 44)
        .fixedSize(horizontal: false, vertical: true).contentShape(Rectangle())
        .accessibilityElement(children: .combine)
        .accessibilityAddTraits(selected ? .isSelected : [])
    }

    private var name: some View { Text(product.displayName).font(.headline) }
    private var price: Text {
        product.period == .monthly ? Text("\(product.displayPrice) per month") : Text("\(product.displayPrice) per year")
    }
}

#Preview("Product labels · ES", traits: .sharedShopping(.premiumFree)) {
    @Previewable @Environment(SharedShoppingViewModel.self) var viewModel
    VStack(spacing: 16) {
        ForEach(viewModel.premium.products) { product in
            Button {} label: {
                SharedPremiumProductLabel(product: product)
            }
        }
    }
    .buttonStyle(ShoppingActionButtonStyle(widthFraction: 1))
    .padding()
    .background(.canvas)
    .environment(\.locale, Locale(identifier: "es"))
}
