import SwiftUI

enum ShoppingSettingsIssue: Hashable {
    case payment, verification, transfer

    var title: LocalizedStringResource {
        switch self {
        case .payment: "Payment issue"
        case .verification: "Verification pending"
        case .transfer: "Pending transfer"
        }
    }

    var color: Color {
        switch self {
        case .payment: .warning
        case .verification: .info
        case .transfer: .appPrimary
        }
    }

    static func ordered(payment: Bool, verification: Bool, transfer: Bool) -> [Self] {
        var result: [Self] = []
        if payment { result.append(.payment) }
        if verification { result.append(.verification) }
        if transfer { result.append(.transfer) }
        return result
    }
}

extension SharedShoppingViewModel {
    var verifyingCurrentPurchase: Bool {
        guard let pending = premium.pendingVerification else { return false }
        return pending.userID == session?.user.id
    }

    var premiumIssues: [ShoppingSettingsIssue] { issues(transfer: false) }

    func settingsIssues(at date: Date) -> [ShoppingSettingsIssue] {
        issues(transfer: awaitingTransfer(at: date))
    }

    private func issues(transfer: Bool) -> [ShoppingSettingsIssue] {
        ShoppingSettingsIssue.ordered(
            payment: premium.status?.state == .inGracePeriod,
            verification: verifyingCurrentPurchase && !premium.isBusy,
            transfer: transfer
        )
    }

    var showsPremiumOffer: Bool {
        membershipAccess?.premiumActive == false && premium.status?.isConfigured == true &&
            premium.status?.state != .subscribed && premium.status?.state != .inGracePeriod &&
            premium.pendingVerification == nil && premium.pendingRecovery == nil
    }

    var showsPremiumRestore: Bool {
        premium.status?.isConfigured == true && premium.pendingVerification == nil &&
            (showsPremiumOffer || premium.pendingRecovery != nil)
    }
}
