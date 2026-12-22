import Foundation
import Testing
@testable import SmartShoppingList

@MainActor @Suite(.tags(.fast))
struct ShoppingWindowTests {
    @Test func sidebarAdaptsToWindowAndTypeWithoutOverridingTheUser() {
        #expect(!ShoppingSidebar.automatic.visible(width: 520, largestText: false))
        #expect(ShoppingSidebar.automatic.visible(width: 820, largestText: false))
        #expect(!ShoppingSidebar.automatic.visible(width: 820, largestText: true))
        #expect(ShoppingSidebar.shown.visible(width: 820, largestText: true))
        #expect(!ShoppingSidebar.shown.visible(width: 520, largestText: false))
        #expect(!ShoppingSidebar.hidden.visible(width: 1_180, largestText: false))
    }

    @Test func onePresenterAndOneRefreshPerForegroundCycle() {
        let windows = ShoppingWindowCoordinator()
        let first = UUID()
        let second = UUID()
        let link = UUID()
        #expect(windows.activate(first, locked: false))
        #expect(!windows.activate(second, locked: false))
        #expect(windows.destination(in: first, shortcut: nil, invitation: link, ready: true) == nil)
        #expect(windows.destination(in: second, shortcut: nil, invitation: link, ready: false) == nil)
        #expect(windows.destination(in: second, shortcut: nil, invitation: link, ready: true) == .invitation(link))
        #expect(windows.beginSettings(in: second))
        #expect(!windows.beginSettings(in: first))
        windows.focus(first, locked: false)
        #expect(windows.presenter == second)
        windows.resign(second, locked: false, closed: true)
        #expect(windows.presenter == first)
        #expect(windows.destination(in: first, shortcut: nil, invitation: link, ready: true) == nil)
        windows.resign(first, locked: false)
        #expect(windows.activate(first, locked: false))
    }

    @Test func secondWindowCannotStopAnotherWindowsDraft() {
        let windows = ShoppingWindowCoordinator()
        let first = UUID()
        let second = UUID()
        #expect(windows.draftActivity(in: first, visible: true) == true)
        #expect(windows.draftActivity(in: second, visible: true) == nil)
        #expect(windows.draftActivity(in: second, visible: false) == nil)
        #expect(windows.draftActivity(in: first, visible: false) == false)
        #expect(windows.draftActivity(in: first, visible: false) == nil)
    }

    @Test func shortcutWinsOnceWithoutOpeningTwoSheets() {
        let windows = ShoppingWindowCoordinator()
        let window = UUID()
        let shortcut = UUID()
        let link = UUID()
        windows.activate(window, locked: false)
        #expect(windows.destination(in: window, shortcut: shortcut, invitation: link, ready: false) == nil)
        #expect(windows.destination(in: window, shortcut: shortcut, invitation: link, ready: true) == .draft(shortcut))
        #expect(windows.destination(in: window, shortcut: nil, invitation: link, ready: true) == nil)
        let next = UUID()
        #expect(windows.destination(in: window, shortcut: nil, invitation: next, ready: true) == .invitation(next))
    }
}
