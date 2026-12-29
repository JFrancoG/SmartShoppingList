import SwiftUI
import Testing
@testable import SmartShoppingList

@Suite(.tags(.fast)) @MainActor
struct ShoppingPresentationTests {
    @Test func oneVisibleMessagePreservesRecovery() {
        #expect(ShoppingMessage.visible(in: []) == nil)
        #expect(ShoppingMessage.visible(in: [.removed, .added]) == .removed)
        #expect(ShoppingMessage.visible(in: [.offline, .removed]) == .offline)
        #expect(ShoppingMessage.visible(in: [.storageFailure, .offline]) == .storageFailure)
        #expect(ShoppingMessage.visible(in: [.storageFailure, .listening, .interpreting]) == .interpreting)
    }

    @Test func motionRespectsSystemSettings() {
        #expect(ShoppingMotion.storeOut.milliseconds + ShoppingMotion.storeIn.milliseconds == 200)
        #expect(ShoppingMotion.selection.animation(reduced: true) == nil)
        #expect(ShoppingMotion.noticeIn.milliseconds == 240)
        #expect(ShoppingMotion.noticeOut.milliseconds == 180)
    }

    @Test func feedbackMatchesIntent() {
        #expect(ShoppingSignal.voiceOverReady.feedback == .impact(weight: .heavy))
        #expect(ShoppingSignal.listeningChanged.feedback == .impact(weight: .light))
        #expect(ShoppingSignal.submittedText.feedback == .impact(weight: .medium))
        #expect(ShoppingSignal.undoRemoval.feedback == .impact(weight: .medium))
        #expect(ShoppingSignal.removal.feedback == .impact(weight: .medium))
        #expect(ShoppingSignal.savedEdit.feedback == .success)
        #expect(ShoppingSignal.storeChange.feedback == .success)
        #expect(ShoppingSignal.purchase.feedback == .success)
        #expect(ShoppingSignal.blockedAction.feedback == .warning)
        #expect(ShoppingSignal.failedWrite.feedback == .error)
    }
}
