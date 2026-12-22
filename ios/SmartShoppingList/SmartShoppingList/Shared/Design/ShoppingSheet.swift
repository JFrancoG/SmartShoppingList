import SwiftUI

struct ShoppingSheet<Content: View>: View {
    let title: LocalizedStringKey
    var closeOnLeadingEdge = false
    @ViewBuilder let content: () -> Content
    @Environment(\.dismiss) private var dismiss
    @State private var height: CGFloat = 0

    var body: some View {
        VStack(spacing: 0) {
            ZStack(alignment: closeOnLeadingEdge ? .leading : .trailing) {
                Text(title).shoppingHeading().accessibilityAddTraits(.isHeader)
                    .padding(.horizontal, ShoppingGeometry.target)
                    .frame(maxWidth: .infinity)
                if closeOnLeadingEdge {
                    Button { dismiss() } label: {
                        Label("Close", systemImage: "xmark").labelStyle(.iconOnly).shoppingSymbol()
                            .foregroundStyle(.appPrimary)
                            .glassEffect(.regular.interactive(), in: Circle())
                            // Leave room for the compact sheet's presentation scale.
                            .padding(1)
                            .contentShape(Rectangle())
                    }
                    .buttonStyle(.plain)
                } else {
                    Button { dismiss() } label: {
                        Label("Close", systemImage: "xmark").labelStyle(.iconOnly).shoppingSymbol()
                    }
                    .buttonStyle(.glass).controlSize(.regular).buttonBorderShape(.circle).tint(.appPrimary)
                }
            }
            .padding(.top, ShoppingGeometry.margin)
            .onGeometryChange(for: CGFloat.self) { $0.size.height } action: { header = $0 }
            ScrollView {
                content().frame(maxWidth: .infinity).padding(.vertical, ShoppingGeometry.margin)
                    .onGeometryChange(for: CGFloat.self) { $0.size.height } action: { height = $0 }
            }
            .scrollBounceBehavior(.basedOnSize)
        }
        .padding(.horizontal, ShoppingGeometry.margin)
        .background(.canvas)
        .presentationDetents(height > 0 ? [.height(height + header), .large] : [.medium, .large])
        .presentationDragIndicator(.visible)
    }

    @State private var header: CGFloat = 0
}
