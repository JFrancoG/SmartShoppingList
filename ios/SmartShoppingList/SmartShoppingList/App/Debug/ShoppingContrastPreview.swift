#if DEBUG
import SwiftUI

struct ShoppingContrastPreview: UIViewControllerRepresentable {
    let dark: Bool

    func makeUIViewController(context: Context) -> UIViewController {
        let host = UIHostingController(rootView:
            ShoppingGallery(selected: [0, 1], messages: [.offline, .storageFailure])
                .environment(\.colorScheme, dark ? .dark : .light)
                .dynamicTypeSize(dark ? .accessibility5 : .accessibility1)
                .environment(\.locale, Locale(identifier: "es")))
        host.traitOverrides.accessibilityContrast = .high
        host.overrideUserInterfaceStyle = dark ? .dark : .light
        return host
    }

    func updateUIViewController(_ controller: UIViewController, context: Context) {}
}
#endif
