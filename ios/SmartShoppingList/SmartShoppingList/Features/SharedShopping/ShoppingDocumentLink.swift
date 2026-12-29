import SafariServices
import SwiftUI

private struct ShoppingSafari: UIViewControllerRepresentable {
    let url: URL

    func makeUIViewController(context: Context) -> SFSafariViewController {
        // Safari handles Done. A second dismissal can close Settings underneath it.
        SFSafariViewController(url: url)
    }

    func updateUIViewController(_ controller: SFSafariViewController, context: Context) {}
}

struct ShoppingDocumentLink: View {
    @Environment(\.locale) private var locale
    @State private var showingDocument = false
    let page: ShoppingDocument

    var body: some View {
        Button { showingDocument = true } label: {
            HStack {
                Text(page.title)
                Spacer()
                Image(systemName: "arrow.up.right").foregroundStyle(.appPrimary).accessibilityHidden(true)
            }
            .frame(minHeight: 44).contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .accessibilityAddTraits(.isLink)
        .accessibilityIdentifier("document.\(page.id)")
        .fullScreenCover(isPresented: $showingDocument) {
            ShoppingSafari(url: page.url(locale: locale)).ignoresSafeArea()
        }
    }
}

#Preview("Document", traits: .sharedShopping(.signedOut)) {
    Form { ShoppingDocumentLink(page: .privacy) }
}
