import SwiftUI

enum ShoppingGeometry {
    static let margin: CGFloat = 16
    static let sectionGap: CGFloat = 24
    static let gap: CGFloat = 8
    static let radius: CGFloat = 20
    static let productHeight: CGFloat = 52
    static let settingsHeight: CGFloat = 64
    static let target = ShoppingControlMetrics.minimumTargetSize
}

enum ShoppingSignal: Equatable {
    case selection, deselection, undoRemoval, removal, undoPurchase, voiceOverReady, listeningChanged, submittedText
    case purchase, addition, savedEdit, storeChange, failedWrite, blockedAction

    var feedback: SensoryFeedback {
        switch self {
        case .deselection, .voiceOverReady: .impact(weight: .heavy)
        case .selection, .removal, .undoRemoval, .submittedText: .impact(weight: .medium)
        case .undoPurchase, .listeningChanged: .impact(weight: .light)
        case .purchase, .addition, .savedEdit, .storeChange: .success
        case .failedWrite: .error
        case .blockedAction: .warning
        }
    }
}

/// One event per user intent. Keep the same ID across retries and batched responses.
struct ShoppingFeedbackEvent: Equatable {
    let id: UUID
    let signal: ShoppingSignal
}

enum ShoppingMotion {
    case selection, noticeIn, noticeOut, storeOut, storeIn

    var milliseconds: Int {
        switch self {
        case .selection: 200
        case .noticeIn: 240
        case .noticeOut: 180
        case .storeOut: 90
        case .storeIn: 110
        }
    }

    func animation(reduced: Bool) -> Animation? {
        reduced ? nil : .easeInOut(duration: Double(milliseconds) / 1000)
    }
}

extension View {
    func shoppingFeedback(_ event: ShoppingFeedbackEvent?) -> some View {
        sensoryFeedback(trigger: event) { old, new in
            old?.id == new?.id ? nil : new?.signal.feedback
        }
    }

    func shoppingCard() -> some View {
        background(.surface, in: RoundedRectangle(cornerRadius: ShoppingGeometry.radius))
    }

    func shoppingHeading() -> some View {
        font(.title3.weight(.semibold)).dynamicTypeSize(...DynamicTypeSize.accessibility1)
            .multilineTextAlignment(.center)
    }

    func shoppingSymbol() -> some View {
        font(.body.weight(.medium)).dynamicTypeSize(...DynamicTypeSize.accessibility1)
            .frame(minWidth: ShoppingGeometry.target, minHeight: ShoppingGeometry.target)
            .contentShape(Rectangle())
    }
}
