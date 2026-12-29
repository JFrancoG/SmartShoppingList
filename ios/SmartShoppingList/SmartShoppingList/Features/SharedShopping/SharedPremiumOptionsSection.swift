import SwiftUI

struct SharedPremiumOptionsSection: View {
    let viewModel: SharedShoppingViewModel
    @State private var selection: SharedSubscriptionProduct?
    @State private var buying = false

    var body: some View {
        let premium = viewModel.premium
        if let message = premium.notice {
            Text(message).foregroundStyle(.textSecondary).fixedSize(horizontal: false, vertical: true)
        }
        if viewModel.showsPremiumOffer && !premium.products.isEmpty {
            Section {
                let monthly = premium.products.first { $0.period == .monthly }
                ForEach(premium.products) { product in
                    Button { selection = product } label: {
                        SharedPremiumProductLabel(
                            product: product, selected: selection == product,
                            savings: monthly.flatMap { product.annualSavings(comparedTo: $0) }
                        )
                    }
                    .buttonStyle(.plain)
                    .disabled(viewModel.isBusy || !premium.canPurchase)
                    .accessibilityIdentifier(product.period == .annual ? "premium.annual" : "premium.monthly")
                }
                ShoppingProgressButton(title: "Subscribe", busy: buying) {
                    guard let selection, let owner = viewModel.session?.user.id else { return }
                    buying = true
                    Task {
                        defer { buying = false }
                        guard viewModel.session?.user.id == owner, viewModel.showsPremiumOffer,
                              premium.products.contains(selection), premium.canPurchase else { return }
                        await viewModel.purchasePremium(productID: selection.id)
                    }
                }.disabled(selection == nil || viewModel.isBusy || !premium.canPurchase)
                .accessibilityIdentifier("premium.subscribe")
            } footer: {
                Text("Payment is charged to your Apple Account. The subscription renews automatically unless you cancel in Apple's subscription settings.")
                    .fixedSize(horizontal: false, vertical: true)
            }
            .listRowBackground(Color.surface)
            .onChange(of: premium.products) { selection = nil }
            .onChange(of: viewModel.session?.user.id) { selection = nil }
            .onDisappear { selection = nil }
            Section {
                ShoppingDocumentLink(page: .privacy)
                ShoppingDocumentLink(page: .terms)
            }
                .listRowBackground(Color.surface)
        } else if premium.status?.isConfigured == false && viewModel.membershipAccess?.premiumActive != true {
            Text("Purchases will be available once premium is ready.").foregroundStyle(.textSecondary)
        } else if premium.isBusy && !viewModel.verifyingCurrentPurchase && premium.status == nil {
            ProgressView("Checking subscription…")
        }
    }
}

#Preview("Subscription options · ES", traits: .sharedShopping(.premiumFree)) {
    @Previewable @Environment(SharedShoppingViewModel.self) var viewModel
    Form {
        SharedPremiumOptionsSection(viewModel: viewModel)
    }
    .modifier(ShoppingFormStyle())
    .environment(\.locale, Locale(identifier: "es"))
}

#Preview("Subscription options · EN AX5", traits: .sharedShopping(.premiumFree)) {
    @Previewable @Environment(SharedShoppingViewModel.self) var viewModel
    Form {
        SharedPremiumOptionsSection(viewModel: viewModel)
    }
    .modifier(ShoppingFormStyle())
    .environment(\.locale, Locale(identifier: "en"))
    .environment(\.dynamicTypeSize, .accessibility5)
}
