import Foundation
import Observation

/// Shared events have one presenter. Navigation state itself stays in each scene.
@MainActor @Observable
final class ShoppingWindowCoordinator {
    enum Destination: Equatable {
        case draft(UUID)
        case invitation(UUID)
    }

    private var foreground: [UUID] = []
    private(set) var presenter: UUID?
    private var handledInvitation: UUID?
    private var handledShortcut: UUID?
    private(set) var settingsOwner: UUID?
    private var draftWindows: Set<UUID> = []

    /// Stop shared dictation only after the last visible draft goes away.
    func draftActivity(in window: UUID, visible: Bool) -> Bool? {
        let hadDraft = !draftWindows.isEmpty
        if visible { draftWindows.insert(window) } else { draftWindows.remove(window) }
        let hasDraft = !draftWindows.isEmpty
        return hadDraft == hasDraft ? nil : hasDraft
    }


    @discardableResult
    func activate(_ window: UUID, locked: Bool) -> Bool {
        let first = foreground.isEmpty
        if !foreground.contains(window) { foreground.append(window) }
        focus(window, locked: locked)
        return first
    }

    func focus(_ window: UUID, locked: Bool) {
        guard foreground.contains(window), settingsOwner == nil, !locked || presenter == nil else { return }
        presenter = window
    }

    func resign(_ window: UUID, locked: Bool, closed: Bool = false) {
        foreground.removeAll { $0 == window }
        if closed && settingsOwner == window { settingsOwner = nil }
        if presenter == window, closed || (!locked && settingsOwner == nil) {
            presenter = foreground.last
        }
    }

    func beginSettings(in window: UUID) -> Bool {
        guard settingsOwner == nil, foreground.contains(window) else { return false }
        presenter = window
        settingsOwner = window
        return true
    }

    func endSettings(in window: UUID) {
        guard settingsOwner == window else { return }
        settingsOwner = nil
        if !foreground.contains(window) { presenter = foreground.last }
    }

    func destination(in window: UUID, shortcut: UUID?, invitation: UUID?, ready: Bool) -> Destination? {
        guard presenter == window, foreground.contains(window), ready else { return nil }
        if let shortcut, shortcut != handledShortcut {
            handledShortcut = shortcut
            // A simultaneous invitation stays available in Settings without redirecting the shortcut.
            handledInvitation = invitation
            return .draft(shortcut)
        }
        guard let invitation else {
            handledInvitation = nil
            return nil
        }
        guard handledInvitation != invitation else { return nil }
        handledInvitation = invitation
        return .invitation(invitation)
    }
}
