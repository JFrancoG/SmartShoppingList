import SwiftUI

enum ShoppingHomeTarget: Hashable {
    case draft, store, input, inputError
}

extension EnvironmentValues {
    @Entry var homeFocus: AccessibilityFocusState<ShoppingHomeTarget?>.Binding?
    @Entry var homeCovered = false
    @Entry var shoppingWindowID: UUID?
}

extension View {
    @ViewBuilder func homeFocusTarget(_ target: ShoppingHomeTarget,
                                      binding: AccessibilityFocusState<ShoppingHomeTarget?>.Binding?) -> some View {
        if let binding { accessibilityFocused(binding, equals: target) }
        else { self }
    }
}

struct SharedRootView: View {
    private struct Entry: Equatable {
        let shortcut: UUID?
        let invitation: UUID?
        let ready: Bool
    }

    @Environment(\.usesPreparedShoppingPreview) private var preparedPreview
    @Environment(\.shoppingWindowID) private var sceneID
    @State private var fallbackID = UUID()
    private var windowID: UUID { sceneID ?? fallbackID }
    @Environment(\.scenePhase) private var scenePhase
    @State private var panel: ShoppingPanel?
    @AccessibilityFocusState(for: .voiceOver) private var homeFocus: ShoppingHomeTarget?
    @State private var presentedPanel: ShoppingPanel?
    private var panelActive: Bool { presentedPanel != nil }
    @State private var queuedPanel: ShoppingPanel?
    @State private var returnToInput = false
    @State private var cursor: TextSelection?
    @State private var savedCursor: TextSelection?
    @State private var savedText = ""
    @FocusState private var writing: Bool
    @State private var composing = false
    @Bindable var viewModel: SharedShoppingViewModel

    private var ownsPresentation: Bool { viewModel.windows.presenter == windowID }

    private var entry: Entry {
        Entry(
            shortcut: viewModel.draftIntentNavigationID,
            invitation: viewModel.pendingInvitation?.id,
            ready: ownsPresentation && scenePhase == .active && viewModel.hasLoaded
                && viewModel.canPresentRootNotice && viewModel.canDismissSettings
                && !viewModel.isInvitationsPresentationActive
        )
    }

    var body: some View {
        let notice = viewModel.recentAddition == nil && !viewModel.hasPendingPurchase && !viewModel.confirmedAwaitingRefresh ? viewModel.alertNotice : nil
        ShoppingHome(
            model: viewModel, composing: $composing, selection: $cursor, writing: $writing,
            open: requestPanel
        )
        .environment(\.shoppingWindowID, windowID)
        .environment(\.homeFocus, $homeFocus)
        .environment(\.homeCovered, panelActive || viewModel.draft.isEditorPresentationActive)
        .disabled(!ownsPresentation && (viewModel.hasSharedSheet || viewModel.windows.settingsOwner != nil))
        .onChange(of: scenePhase, initial: true) { _, phase in
            switch phase {
            case .active:
                if !panelActive { viewModel.setDraftVisible(true, in: windowID) }
                if viewModel.windows.activate(windowID, locked: viewModel.hasSharedSheet), !preparedPreview {
                    Task { await viewModel.refreshOnActivation() }
                }
            case .background:
                viewModel.setDraftVisible(false, in: windowID)
                if ownsPresentation { viewModel.interruptStoreDictation() }
                viewModel.windows.resign(windowID, locked: viewModel.hasSharedSheet)
            default: break
            }
        }
        .onDisappear {
            viewModel.setDraftVisible(false, in: windowID)
            viewModel.windows.resign(windowID, locked: viewModel.hasSharedSheet, closed: true)
        }
        .onChange(of: entry, initial: true) { _, request in
            switch viewModel.windows.destination(
                in: windowID, shortcut: request.shortcut, invitation: request.invitation, ready: request.ready
            ) {
            case .draft(let id):
                queuedPanel = nil
                returnToInput = false
                panel = nil
                viewModel.acknowledgeDraftIntentNavigation(id: id)
                if viewModel.notice == nil && !viewModel.draft.items.isEmpty {
                    requestPanel(.draft)
                }
            case .invitation:
                requestPanel(.settings)
            case nil: break
            }
        }
        .onChange(of: viewModel.pendingAddition != nil) { wasPending, pending in
            if wasPending && !pending && panel == .pendingAddition { panel = nil }
        }
        .onChange(of: viewModel.canPresentRootNotice) { _, _ in presentIfPossible() }
        .onChange(of: viewModel.isStoreQueryVisible) { _, visible in
            if !visible && panel == .stores { panel = nil }
        }
        .sheet(item: $panel, onDismiss: panelDismissed) { destination in
            switch destination {
            case .settings:
                SharedSettingsView(viewModel: viewModel, canPresentNotice: panel != nil)
            case .createGroup:
                ShoppingCreateGroupSheet(model: viewModel)
            case .stores:
                ShoppingStorePicker(model: viewModel)
            case .draft, .newInput:
                ShoppingDraftSheet(model: viewModel, draft: viewModel.draft, onlyNew: destination == .newInput)
            case .pendingAddition:
                if let source = viewModel.pendingAddition {
                    PendingAdditionSheet(model: viewModel, source: source)
                }
            }
        }
        .sheet(isPresented: manualEditor, onDismiss: viewModel.draft.editorPresentationDidDismiss) {
            DraftItemEditor(viewModel: viewModel.draft, shared: viewModel)
        }
        .sheet(isPresented: presentation($viewModel.isReviewPresented), onDismiss: {
            viewModel.reviewPresentationDidDismiss()
        }) {
            SharedReviewView(viewModel: viewModel)
        }
        .sheet(isPresented: presentation($viewModel.isItemEditorPresented), onDismiss: {
            viewModel.itemEditorPresentationDidDismiss()
        }) {
            SharedItemEditorView(viewModel: viewModel)
        }
        .modifier(ShoppingNoticeModifier(
            notice: notice,
            isEnabled: ownsPresentation && viewModel.canPresentRootNotice
                && !panelActive && queuedPanel == nil
                && viewModel.delivery == nil,
            dismiss: { snapshot in
                viewModel.dismissPresentedNotice(snapshot)
                viewModel.draft.dismissPresentedNotice(snapshot)
            },
            openStore: { snapshot in
                if viewModel.openNoticeStore(snapshot) { composing = false }
            }
        ))
    }

    private func presentation(_ flag: Binding<Bool>) -> Binding<Bool> {
        Binding(
            get: { ownsPresentation && flag.wrappedValue },
            set: { if ownsPresentation { flag.wrappedValue = $0 } }
        )
    }

    private var manualEditor: Binding<Bool> {
        Binding(
            get: { ownsPresentation && !panelActive && viewModel.draft.isEditorPresented },
            set: { if ownsPresentation && !panelActive { viewModel.draft.isEditorPresented = $0 } }
        )
    }

    private func requestPanel(_ destination: ShoppingPanel) {
        guard panel != destination, !viewModel.hasSharedSheet else { return }
        returnToInput = destination == .stores && writing
        if returnToInput {
            savedCursor = cursor
            savedText = viewModel.draft.text
        }
        homeFocus = nil
        writing = false
        queuedPanel = destination
        if panelActive { panel = nil }
        presentIfPossible()
    }

    private func presentIfPossible() {
        guard let next = queuedPanel, !panelActive, viewModel.canPresentRootNotice,
              viewModel.windows.beginSettings(in: windowID) else { return }
        queuedPanel = nil
        presentedPanel = next
        viewModel.setDraftVisible(false, in: windowID)
        if next == .stores { viewModel.openStoreQuery() }
        panel = (next == .draft || next == .newInput) && viewModel.pendingAddition != nil ? .pendingAddition : next
    }

    private func panelDismissed() {
        viewModel.closeStoreQuery()
        viewModel.windows.endSettings(in: windowID)
        let previous = presentedPanel
        presentedPanel = nil
        if ownsPresentation && queuedPanel == nil && viewModel.recentAddition == nil {
            switch previous {
            case .stores: homeFocus = .store
            case .draft, .newInput: homeFocus = viewModel.draft.items.isEmpty && viewModel.draft.discarded.isEmpty ? .input : .draft
            default: break
            }
        }
        if scenePhase == .active { viewModel.setDraftVisible(true, in: windowID) }
        if returnToInput && queuedPanel == nil {
            if savedText == viewModel.draft.text { cursor = savedCursor }
            composing = true
            writing = true
        }
        savedCursor = nil
        savedText = ""
        returnToInput = false
        presentIfPossible()
    }
}

#Preview(traits: .sharedShopping) {
    @Previewable @Environment(SharedShoppingViewModel.self) var viewModel
    SharedRootView(viewModel: viewModel)
}
