import SwiftUI
import UIKit

/// SwiftUI can block a swipe but does not report the attempt. Forward normal sheet
/// callbacks to its original delegate so successful dismissals still update bindings.
struct ShoppingDismissGuard: UIViewControllerRepresentable {
    let blocking: Bool
    let attempt: () -> Void

    func makeUIViewController(context: Context) -> Observer { Observer() }

    func updateUIViewController(_ observer: Observer, context: Context) {
        observer.blocking = blocking
        observer.attempt = attempt
        observer.install()
        Task { @MainActor [weak observer] in observer?.install() }
    }

    final class Observer: UIViewController, UIAdaptivePresentationControllerDelegate {
        var blocking = false
        var attempt: (() -> Void)?
        private weak var original: (any UIAdaptivePresentationControllerDelegate)?

        override func viewDidAppear(_ animated: Bool) {
            super.viewDidAppear(animated)
            install()
        }

        func install() {
            guard let presentation = parent?.presentationController,
                  presentation.delegate !== self else { return }
            original = presentation.delegate
            presentation.delegate = self
        }

        func presentationControllerShouldDismiss(_ controller: UIPresentationController) -> Bool {
            !blocking && (original?.presentationControllerShouldDismiss?(controller) ?? true)
        }

        func presentationControllerDidAttemptToDismiss(_ controller: UIPresentationController) {
            if blocking { attempt?() }
            else { original?.presentationControllerDidAttemptToDismiss?(controller) }
        }

        func presentationControllerWillDismiss(_ controller: UIPresentationController) {
            original?.presentationControllerWillDismiss?(controller)
        }

        func presentationControllerDidDismiss(_ controller: UIPresentationController) {
            original?.presentationControllerDidDismiss?(controller)
        }
    }
}
