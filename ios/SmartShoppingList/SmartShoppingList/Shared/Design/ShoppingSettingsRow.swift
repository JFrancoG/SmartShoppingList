import SwiftUI

struct ShoppingSettingsRow: View {
    let title: LocalizedStringKey
    let icon: String
    var subtitle: LocalizedStringKey?
    var showsIcons = true
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            HStack(spacing: 12) {
                if showsIcons {
                    Image(systemName: icon).shoppingSettingsIcon()
                }
                VStack(alignment: .leading, spacing: 4) {
                    Text(title).foregroundStyle(.textPrimary)
                    if let subtitle {
                        Text(subtitle).font(.subheadline).foregroundStyle(.textSecondary)
                    }
                }
                .fixedSize(horizontal: false, vertical: true)
                .multilineTextAlignment(.leading)
                Spacer(minLength: 0)
                Image(systemName: "chevron.forward")
                    .font(.footnote.weight(.semibold))
                    .foregroundStyle(.tertiary)
                    .accessibilityHidden(true)
            }
            .padding(.horizontal, ShoppingGeometry.margin).padding(.vertical, 6)
            .frame(minHeight: ShoppingGeometry.settingsHeight)
            .contentShape(Rectangle())
        }.buttonStyle(.plain)
    }
}

extension Image {
    func shoppingSettingsIcon() -> some View {
        // Keep the decorative symbol inside its column while the adjacent label scales freely.
        resizable().scaledToFit().fontWeight(.medium)
            .foregroundStyle(.settingsSymbol)
            .frame(width: 24, height: 22)
            .accessibilityHidden(true)
    }
}
