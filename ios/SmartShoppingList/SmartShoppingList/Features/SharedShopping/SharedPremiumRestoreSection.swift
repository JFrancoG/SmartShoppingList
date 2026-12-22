import SwiftUI

struct SharedPremiumRestoreSection: View {
    let viewModel: SharedShoppingViewModel

    @State private var restoring = false

    var body: some View {
        if viewModel.showsPremiumRestore {
            Section {
                ShoppingProgressButton(title: "Restore purchases", busy: restoring, outlined: true) {
                    restoring = true
                    Task {
                        defer { restoring = false }
                        await viewModel.restorePremium()
                    }
                }
                .disabled(viewModel.isBusy || !viewModel.premium.canRestore)
            }
            .listRowBackground(Color.clear)
            .listRowSeparator(.hidden)
        }
    }
}

#Preview("Restore purchases · ES", traits: .sharedShopping(.premiumFree)) {
    @Previewable @Environment(SharedShoppingViewModel.self) var viewModel
    Form {
        SharedPremiumRestoreSection(viewModel: viewModel)
    }
    .modifier(ShoppingFormStyle())
    .environment(\.locale, Locale(identifier: "es"))
}
