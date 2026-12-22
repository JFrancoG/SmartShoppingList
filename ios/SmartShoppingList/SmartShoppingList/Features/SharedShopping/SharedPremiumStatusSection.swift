import SwiftUI

struct SharedPremiumStatusSection: View {
    @Environment(\.dynamicTypeSize) private var size
    let viewModel: SharedShoppingViewModel

    var body: some View {
        let status = viewModel.premium.status
        let grace = status?.state == .inGracePeriod
        if viewModel.membershipAccess?.premiumActive == true || grace {
            Section {
                VStack(alignment: .leading, spacing: 8) {
                    if grace {
                        Label("Payment issue", systemImage: "creditcard.trianglebadge.exclamationmark")
                            .font(.headline).foregroundStyle(.warning)
                        Text("Premium remains active while Apple retries your payment. Check your payment method in subscription settings.")
                        if let end = status?.gracePeriodExpiresAt {
                            deadline("Payment grace ends", end)
                        }
                    } else {
                        Label("Premium active", systemImage: "checkmark.seal.fill")
                            .font(.headline).foregroundStyle(.success)
                        if status?.autoRenewEnabled == false {
                            Text("Automatic renewal is off")
                        }
                        if let end = status?.expiresAt ?? viewModel.membershipAccess?.premiumExpiresAt {
                            deadline(status?.autoRenewEnabled == false ? "Active until" : "Current period ends", end)
                        }
                    }
                }.fixedSize(horizontal: false, vertical: true)
            }.listRowBackground(grace ? Color.warningSoft : Color.successSoft)
        }
        if viewModel.verifyingCurrentPurchase {
            Section {
                HStack(spacing: 8) {
                    if !size.isAccessibilitySize {
                        Image(systemName: "clock").accessibilityHidden(true)
                    }
                    Text("Verification pending").fixedSize(horizontal: false, vertical: true)
                }
                .font(.headline).foregroundStyle(.info)
                ShoppingProgressButton(title: "Retry verification", busy: viewModel.premium.isBusy) {
                    Task { await viewModel.loadPremium(reportsActionErrors: true) }
                }.disabled(viewModel.isBusy)
            }.listRowBackground(Color.infoSoft)
        }
    }

    private func deadline(_ title: LocalizedStringKey, _ date: Date) -> some View {
        VStack(alignment: .leading, spacing: 4) {
            Text(title).font(.subheadline)
            Text(date, format: .dateTime.day().month(.wide).year().hour().minute()).bold()
        }.accessibilityElement(children: .combine)
    }
}

#Preview("Premium status · ES", traits: .sharedShopping(.premiumRenewalOff)) {
    @Previewable @Environment(SharedShoppingViewModel.self) var viewModel
    Form {
        SharedPremiumStatusSection(viewModel: viewModel)
    }
    .modifier(ShoppingFormStyle())
    .environment(\.locale, Locale(identifier: "es"))
}

#Preview("Premium status · EN AX5", traits: .sharedShopping(.premiumRenewalOff)) {
    @Previewable @Environment(SharedShoppingViewModel.self) var viewModel
    Form {
        SharedPremiumStatusSection(viewModel: viewModel)
    }
    .modifier(ShoppingFormStyle())
    .environment(\.locale, Locale(identifier: "en"))
    .environment(\.dynamicTypeSize, .accessibility5)
}
