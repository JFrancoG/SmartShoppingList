import SwiftUI
import UIKit

/// Scope increased contrast to the native dialog, preserving the system title and message styles.
struct ShoppingConfirmation: UIViewControllerRepresentable {
    @Binding var presented: Bool
    let title: String
    let message: LocalizedStringResource
    let action: LocalizedStringResource?
    var destructive = false
    var enabled = true
    var revalidating = false
    let confirm: () -> Void

    final class Host: UIViewController {
        weak var alert: UIAlertController?
        weak var primary: UIAlertAction?
        private var pause: Task<Void, Never>?

        func updateAction(enabled: Bool, revalidating: Bool) {
            guard let alert, let primary else { return }
            // Block taps immediately without flashing the native disabled tint on fast reads.
            // Longer reads and VoiceOver keep Cancel available with an explicitly disabled action.
            if revalidating && !enabled && primary.isEnabled && !UIAccessibility.isVoiceOverRunning {
                guard pause == nil else { return }
                alert.view.isUserInteractionEnabled = false
                pause = Task { @MainActor [weak self, weak alert, weak primary] in
                    do { try await Task.sleep(for: .milliseconds(300)) } catch { return }
                    primary?.isEnabled = false
                    alert?.view.isUserInteractionEnabled = true
                    self?.pause = nil
                }
                return
            }
            endPause()
            if primary.isEnabled != enabled { primary.isEnabled = enabled }
        }

        func endPause() {
            pause?.cancel()
            pause = nil
            alert?.view.isUserInteractionEnabled = true
        }
    }

    func makeUIViewController(context: Context) -> Host { Host() }

    func updateUIViewController(_ host: Host, context: Context) {
        guard presented else {
            host.endPause()
            host.alert?.dismiss(animated: true)
            host.alert = nil
            return
        }
        if host.alert != nil {
            host.updateAction(enabled: enabled, revalidating: revalidating)
            return
        }
        guard host.viewIfLoaded?.window != nil else { return }
        let alert = UIAlertController(title: title, message: String(localized: message), preferredStyle: .alert)
        alert.traitOverrides.accessibilityContrast = .high
        alert.traitOverrides.legibilityWeight = .bold
        host.alert = alert
        if let action {
            alert.addAction(UIAlertAction(title: String(localized: "Cancel"), style: .cancel) { _ in
                presented = false
            })
            let primary = UIAlertAction(title: String(localized: action), style: destructive ? .destructive : .default) { _ in
                guard presented else { return }
                presented = false
                confirm()
            }
            host.primary = primary
            primary.isEnabled = enabled
            alert.addAction(primary)
            if !destructive { alert.preferredAction = primary }
        } else {
            let ok = UIAlertAction(title: String(localized: "OK"), style: .default) { _ in presented = false }
            alert.addAction(ok)
            alert.preferredAction = ok
        }
        host.present(alert, animated: true)
    }

    static func dismantleUIViewController(_ host: Host, coordinator: ()) {
        host.endPause()
        host.alert?.dismiss(animated: false)
    }
}
