import SwiftUI

struct SharedPremiumBenefitsSection: View {
    var active = false
    var verifiedOnly = false
    @State private var showsInfo = false
    @Environment(\.dynamicTypeSize) private var size

    private var title: LocalizedStringKey { active || verifiedOnly ? "Your limits" : "Compare plans" }

    var body: some View {
        Section {
            HStack {
                Text(title).font(.headline).accessibilityAddTraits(.isHeader)
                Spacer()
                Button { showsInfo = true } label: {
                    Label("Plan limits", systemImage: "info.circle").labelStyle(.iconOnly).shoppingSymbol()
                }.buttonStyle(.plain).foregroundStyle(.appPrimary)
            }
            if active || verifiedOnly {
                limit("Groups", active ? 5 : 1)
                limit("Active stores per group", active ? 10 : 3)
                limit("Pending products per store", active ? 100 : 50)
            } else if size.isAccessibilitySize {
                comparison("Groups", 1, 5)
                comparison("Active stores per group", 3, 10)
                comparison("Pending products per store", 50, 100)
            } else {
                Grid(alignment: .leading, horizontalSpacing: 12, verticalSpacing: 16) {
                    GridRow(alignment: .top) {
                        Color.clear.frame(height: 1).gridCellUnsizedAxes(.horizontal)
                        VStack(spacing: 2) {
                            Text("Free").font(.headline)
                            Text("Your plan").font(.caption).foregroundStyle(.textSecondary)
                        }.gridColumnAlignment(.center)
                        Text("Premium").font(.headline).foregroundStyle(.appPrimary).gridColumnAlignment(.center)
                    }
                    comparison("Groups", 1, 5)
                    comparison("Active stores per group", 3, 10)
                    comparison("Pending products per store", 50, 100)
                }.padding(.vertical, 8)
            }
        }
        .fixedSize(horizontal: false, vertical: true)
        .listRowBackground(Color.surface)
        .sheet(isPresented: $showsInfo) {
            ShoppingSheet(title: "Plan limits") {
                Text("Store and product limits apply to groups you administer. Only active stores and products pending purchase count.")
                    .fixedSize(horizontal: false, vertical: true)
            }
        }
    }

    private func limit(_ title: LocalizedStringKey, _ amount: Int) -> some View {
        HStack {
            Text(title)
            Spacer()
            Text(amount, format: .number).bold().fixedSize()
        }.accessibilityElement(children: .combine)
    }

    @ViewBuilder private func comparison(_ title: LocalizedStringKey, _ free: Int, _ paid: Int) -> some View {
        if size.isAccessibilitySize {
            VStack(alignment: .leading, spacing: 8) {
                Text(title).font(.headline)
                limit("Free · Your plan", free)
                limit("Premium", paid).foregroundStyle(.appPrimary)
            }
        } else {
            GridRow {
                Text(title).frame(maxWidth: .infinity, alignment: .leading)
                Text(free, format: .number)
                Text(paid, format: .number).bold().foregroundStyle(.appPrimary)
            }
            .accessibilityElement(children: .ignore)
            .accessibilityLabel(Text(title))
            .accessibilityValue(Text("Free \(free), Premium \(paid)"))
        }
    }
}

#Preview("Premium benefits · ES", traits: .sharedShopping(.premiumFree)) {
    Form {
        SharedPremiumBenefitsSection()
    }
    .modifier(ShoppingFormStyle())
    .environment(\.locale, Locale(identifier: "es"))
}

#Preview("Premium benefits · EN AX5", traits: .sharedShopping(.premiumFree)) {
    Form {
        SharedPremiumBenefitsSection()
    }
    .modifier(ShoppingFormStyle())
    .environment(\.locale, Locale(identifier: "en"))
    .environment(\.dynamicTypeSize, .accessibility5)
}
