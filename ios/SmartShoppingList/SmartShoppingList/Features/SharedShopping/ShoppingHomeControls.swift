import SwiftUI

struct ShoppingHomeControls: View {
    let model: SharedShoppingViewModel
    @Bindable var draft: ShoppingDraftViewModel
    @Binding var composing: Bool
    @Binding var selection: TextSelection?
    @FocusState.Binding var writing: Bool
    let limitReached: Bool
    let compact: Bool
    let open: (ShoppingPanel) -> Void
    @State private var menu = false
    @State private var reviewing = false
    @State private var confirming = false
    @State private var unavailable = false
    @State private var detail: ShoppingAddition?
    @AccessibilityFocusState(for: .voiceOver) private var dictationFocused: Bool
    @State private var inputFeedback: ShoppingFeedbackEvent?
    @Environment(\.openURL) private var openURL
    @Environment(\.accessibilityReduceMotion) private var reduceMotion

    @Environment(\.homeCovered) private var covered
    @Environment(\.homeFocus) private var homeFocus
    @Environment(\.accessibilityVoiceOverEnabled) private var voiceOver

    private var visibleAddition: ShoppingAddition? {
        guard !covered, model.windows.presenter == windowID, !model.hasSharedSheet,
              draft.activity == .idle, !model.showsSyncNotice, !draft.storageBlocked,
              draft.persistenceNotice == nil else { return nil }
        return model.recentAddition
    }

    private var message: ShoppingMessage? {
        if draft.storageBlocked { return .inaccessible }
        if draft.persistenceNotice != nil { return .storageFailure }
        if model.showsSyncNotice { return nil }
        if visibleAddition != nil { return .added }
        return nil
    }
    @Environment(\.shoppingWindowID) private var windowID

    private var count: Int { model.hasRestrictedGroup ? 0 : model.purchaseSelection.count }

    var body: some View {
        VStack(spacing: ShoppingGeometry.gap) {
            if model.showsSyncNotice && message == nil && draft.activity == .idle && !menu {
                ShoppingSyncNotice(model: model, showSubmission: { open(.draft) }) { reviewing = true }
            } else if let allowed = model.shoppingPermissionChange, message == nil,
                      model.purchaseRevisions.isEmpty && draft.activity == .idle {
                Label(allowed ? "Shopping available" : "View only", systemImage: allowed ? "checkmark" : "eye")
                    .padding(12).shoppingFloatingSurface(notice: true)
            } else if let error = draft.notice, message == nil {
                VStack(spacing: 4) {
                    Text(error).font(.subheadline).foregroundStyle(.warning)
                        .lineLimit(nil)
                        .multilineTextAlignment(.center)
                        .fixedSize(horizontal: false, vertical: true)
                        .accessibilityIdentifier("home.inputError")
                        .homeFocusTarget(.inputError, binding: homeFocus)
                        .task(id: draft.activity == .idle ? draft.noticeID : nil) {
                            guard draft.activity == .idle, voiceOver, !covered,
                                  model.windows.presenter == windowID else { return }
                            // Let the command bar return before targeting the new message.
                            homeFocus?.wrappedValue = nil
                            await Task.yield()
                            guard !Task.isCancelled, draft.activity == .idle, draft.notice != nil,
                                  !covered, model.windows.presenter == windowID else { return }
                            homeFocus?.wrappedValue = .inputError
                        }
                    HStack {
                        if draft.needsMicrophoneSettings {
                            Button("Settings") {
                                if let url = URL(string: UIApplication.openSettingsURLString) { openURL(url) }
                            }
                        } else if draft.canInterpret && !draft.failedInput {
                            Button("Retry") { send() }
                        }
                        Button("Close", systemImage: "xmark") { draft.dismissNotice() }
                            .labelStyle(.iconOnly).buttonStyle(ShoppingIconButtonStyle())
                    }
                }
                .padding(12).shoppingFloatingSurface(tint: .warning, notice: true)
            } else if limitReached {
                Label("Deselect a product to choose another", systemImage: "exclamationmark.triangle")
                    .foregroundStyle(.warning).padding(12)
                    .shoppingFloatingSurface(tint: .warning, notice: true)
            } else if unavailable && draft.availability != .available {
                VStack {
                    Text(draft.availabilityMessage).font(.subheadline)
                    Button("Add manually") { beginManual() }
                        .frame(minHeight: ShoppingGeometry.target)
                }
                .padding(12).shoppingFloatingSurface(notice: true)
            }
            if menu {
                VStack(alignment: .leading, spacing: 0) {
                    Button("Write", systemImage: "keyboard") {
                        menu = false
                        selection = TextSelection(insertionPoint: draft.text.endIndex)
                        composing = true
                        writing = true
                    }.frame(minHeight: ShoppingGeometry.target)
                    Button("Add manually", systemImage: "pencil") { beginManual() }
                        .frame(minHeight: ShoppingGeometry.target)
                        .accessibilityIdentifier("home.manual")
                        .disabled(!draft.canAddItem)
                }
                .padding(.horizontal, 16).padding(.vertical, 6)
                .shoppingFloatingSurface(menu: true)
                .frame(maxWidth: .infinity, alignment: .leading)
            }
            if draft.activity != .idle {
                if let transcript = draft.liveTranscript {
                    Text(verbatim: transcript).font(.body.weight(.medium))
                        .underline().foregroundStyle(.appPrimary).lineLimit(3).truncationMode(.head)
                        .padding(8).shoppingFloatingSurface()
                        .accessibilityIdentifier("home.transcript")
                }
                speechControls
            } else {
                if composing && count > 0 {
                    Button("Cancel") {
                        writing = false
                        composing = false
                    }
                    .frame(minHeight: ShoppingGeometry.target)
                    .padding(.horizontal).shoppingFloatingSurface()
                    .frame(maxWidth: .infinity, alignment: .leading)
                }
                ShoppingCommandBar(
                    text: $draft.shoppingText, selected: composing ? 0 : count,
                    busy: confirming, message: message,
                    additionNotice: model.recentAddition?.rows.count == 1 ? model.recentAddition?.notice : nil,
                    dismissAddition: {
                        if let result = model.recentAddition { model.finishAddition(result.id) }
                    },
                    compact: compact, startsMediaSession: draft.startsMediaSession,
                    failedInput: draft.failedInput, allowMixedInput: true,
                    cursor: $selection, inputFocus: $writing,
                    reviewCount: model.purchaseRevisions.count,
                    canConfirm: model.canFinalizePurchase || (!model.purchaseRevisions.isEmpty && model.canApplySelection), canAdd: draft.canAddItem || count > 0,
                    add: add, dictate: dictate, send: send, confirm: confirm
                ) { action in
                    if action == .added, let result = model.recentAddition {
                        model.finishAddition(result.id)
                        if let first = result.rows.first, result.rows.allSatisfy({ $0.storeId == first.storeId }) {
                            Task { await model.revealAdded(first) }
                        } else { detail = result }
                    } else { Task { await draft.retryStorage() } }
                }
                .disabled(model.draftIsLocked || model.hasSharedSheet)
            }
        }
        .shoppingFeedback(inputFeedback)
        .onChange(of: count) { _, _ in menu = false }
        .sheet(isPresented: $reviewing) { PurchaseChangesSheet(model: model, review: true) }
        .task(id: model.shoppingPermissionChange) {
            guard model.shoppingPermissionChange != nil else { return }
            do {
                try await Task.sleep(for: .seconds(3))
                model.shoppingPermissionChange = nil
            } catch { return }
        }
        .task(id: model.purchaseSuccess) {
            guard let id = model.purchaseSuccess else { return }
            do {
                try await Task.sleep(for: .seconds(2))
                if model.purchaseSuccess == id { model.purchaseSuccess = nil }
            } catch { return }
        }
        .sheet(item: $detail) { result in
            AdditionDetails(model: model, result: result)
        }
        .onChange(of: draft.activity) { old, new in
            if new == .recording && !covered && model.windows.presenter == windowID {
                inputFeedback = .init(id: UUID(), signal: voiceOver ? .voiceOverReady : .listeningChanged)
            }
            if new == .idle && old != .interpreting && draft.inputReviewID == nil && draft.notice == nil &&
                !covered && model.windows.presenter == windowID {
                homeFocus?.wrappedValue = .input
            }
        }
        .task(id: voiceOver ? nil : visibleAddition?.id) {
            guard !voiceOver, let result = visibleAddition else { return }
            do {
                try await Task.sleep(for: .seconds(10))
                model.finishAddition(result.id)
            } catch { return }
        }
        .onChange(of: draft.text) { _, text in
            unavailable = false
            if text.isEmpty { draft.dismissNotice() }
        }
        .onChange(of: draft.scope) { _, _ in selection = nil; composing = false; detail = nil }
        .onChange(of: draft.inputRevision) {
            guard let offsets = draft.insertedRange, offsets.upperBound <= draft.text.count else { return }
            let end = draft.text.index(draft.text.startIndex, offsetBy: offsets.upperBound)
            selection = TextSelection(insertionPoint: end)
        }
        .onChange(of: writing) { _, focused in
            if focused { menu = false }
        }
        .onChange(of: draft.inputReviewID) { _, id in
            if id != nil && model.windows.presenter == windowID {
                draft.finishInputReview()
                composing = false
                open(.newInput)
            }
        }
    }

    private var speechControls: some View {
        HStack(spacing: 8) {
            let interpreting = draft.activity == .interpreting
            Button {
                if interpreting { draft.cancelInterpretation() } else { draft.cancelDictation() }
            } label: {
                Label("Cancel", systemImage: "xmark").labelStyle(.iconOnly).shoppingSymbol()
                    .overlay {
                        if interpreting && !reduceMotion {
                            ProgressView().controlSize(.large).allowsHitTesting(false).accessibilityHidden(true)
                        }
                    }
            }
            Text(interpreting ? "Interpreting…" : "Dictating…")
                .accessibilityFocused($dictationFocused)
                .task {
                    // For a live microphone, moving focus would restart VoiceOver
                    // speech immediately after startsMediaSession quieted it.
                    guard !draft.startsMediaSession else { return }
                    guard draft.activity == .preparingSpeech || draft.activity == .recording else { return }
                    await Task.yield()
                    guard !Task.isCancelled, !covered, model.windows.presenter == windowID else { return }
                    dictationFocused = true
                }
            if draft.activity == .recording {
                Button {
                    draft.finishDictation()
                    if draft.activity == .finishingSpeech {
                        inputFeedback = .init(id: UUID(), signal: .listeningChanged)
                    }
                } label: {
                    Label("Finish dictation", systemImage: "stop.circle.fill").labelStyle(.iconOnly).shoppingSymbol()
                }.accessibilityIdentifier("home.stop")
            } else if !interpreting && !reduceMotion {
                ProgressView().accessibilityHidden(true)
            }
        }
        .padding(6).shoppingFloatingSurface()
    }

    private func focusWindow() {
        if let windowID { model.windows.focus(windowID, locked: model.hasSharedSheet) }
    }

    private func add() {
        if count > 0 && !composing { menu.toggle() } else { beginManual() }
    }

    private func beginManual() {
        focusWindow()
        menu = false
        writing = false
        unavailable = false
        model.beginHomeProduct()
    }

    private func dictate() {
        focusWindow()
        homeFocus?.wrappedValue = nil
        writing = false
        menu = false
        guard draft.availability == .available else {
            unavailable.toggle()
            return
        }
        composing = true
        let text = draft.text
        var offsets = text.count..<text.count
        if let selection, case .selection(let range) = selection.indices,
           let lower = range.lowerBound.samePosition(in: text),
           let upper = range.upperBound.samePosition(in: text), upper <= text.endIndex {
            offsets = text.distance(from: text.startIndex, to: lower)..<text.distance(from: text.startIndex, to: upper)
        }
        draft.startDictation(defaultStore: model.homeStore?.name, selection: offsets)
    }

    private func send() {
        focusWindow()
        homeFocus?.wrappedValue = nil
        writing = false
        guard draft.availability == .available else {
            unavailable.toggle()
            return
        }
        if draft.canInterpret {
            draft.interpretText(defaultStore: model.homeStore?.name)
            if draft.activity == .interpreting {
                inputFeedback = .init(id: UUID(), signal: .submittedText)
            }
        } else if !draft.items.isEmpty {
            open(.draft)
        }
    }

    private func confirm() {
        if !model.purchaseRevisions.isEmpty { reviewing = true; return }
        guard model.canFinalizePurchase, !confirming else { return }
        focusWindow()
        menu = false
        confirming = true
        Task {
            await model.finalizePurchase()
            confirming = false
        }
    }
}
