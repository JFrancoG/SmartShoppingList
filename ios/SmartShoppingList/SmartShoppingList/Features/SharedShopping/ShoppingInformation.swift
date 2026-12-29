import SwiftUI

enum ShoppingDocument: String, Identifiable, CaseIterable {
    case privacy, terms, support

    var id: String { rawValue }

    var title: LocalizedStringKey {
        switch self {
        case .privacy: "Privacy policy"
        case .terms: "Terms of use"
        case .support: "Help and support"
        }
    }

    func url(locale: Locale) -> URL {
        let spanish = locale.language.languageCode?.identifier == "es"
        let path = switch self {
        case .privacy: spanish ? "privacidad" : "en/privacy"
        case .terms: spanish ? "terminos" : "en/terms"
        case .support: spanish ? "soporte" : "en/support"
        }
        #if DEBUG && targetEnvironment(simulator)
        if ProcessInfo.processInfo.arguments.contains("-shopping-web-validation") {
            return URL(string: "http://127.0.0.1:8795/smart-list/\(path)/")!
        }
        #endif
        return URL(string: "https://jesusfranco.dev/smart-list/\(path)/")!
    }
}

struct ShoppingInformation: View {
    private var icon: String {
        UIApplication.shared.alternateIconName == "SmartShoppingListIconCheck" ? "SmartListCheckMark" : "SmartListMark"
    }

    var body: some View {
        Form {
            Section {
                ForEach(ShoppingDocument.allCases) { ShoppingDocumentLink(page: $0) }
            }.listRowBackground(Color.surface)
            Section {
                VStack(spacing: 8) {
                    Image(icon).resizable().frame(width: 56, height: 56)
                        .clipShape(RoundedRectangle(cornerRadius: 13)).accessibilityHidden(true)
                    Text("Smart List").font(.headline)
                    if let version = Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String,
                       let build = Bundle.main.infoDictionary?["CFBundleVersion"] as? String {
                        Text("Version \(version) (\(build))").font(.subheadline).foregroundStyle(.textSecondary)
                    }
                }
                .accessibilityElement(children: .combine)
                .frame(maxWidth: .infinity)
            }.listRowBackground(Color.clear).listRowSeparator(.hidden)
        }
        .modifier(ShoppingFormStyle())
        .navigationTitle("Information and privacy").navigationBarTitleDisplayMode(.inline)
    }
}

#Preview("Información", traits: .sharedShopping(.signedOut)) {
    NavigationStack { ShoppingInformation() }.environment(\.locale, Locale(identifier: "es"))
}
