import Foundation
import Observation

enum DraftActivity {
    case idle
    case interpreting
    case preparingSpeech
    case recording
    case finishingSpeech
}

@Observable @MainActor
final class ShoppingDraftViewModel {
    var text: String {
        didSet {
            guard hasLoaded, text != oldValue else { return }
            failedInput = false
            insertedRange = nil
            cancelInterpretation()
            if captureID == nil && finishingID == nil {
                showsRecoveryControls = true
            }
            preparedItems = nil
            queuePersistence()
        }
    }
    private(set) var items: [ShoppingDraftItem]
    private(set) var preparedItems: [PreparedDraftItem]?
    private(set) var interpretationProposal: DraftInterpretationProposal?
    private(set) var showsRecoveryControls: Bool
    private(set) var activity = DraftActivity.idle
    private(set) var availability: DraftInterpretationAvailability
    private(set) var notice: LocalizedStringResource? {
        didSet {
            // A retry can produce the same message within a single SwiftUI update.
            if notice != nil { noticeID = UUID() }
        }
    }
    private(set) var noticeID = UUID()
    private(set) var persistenceNotice: LocalizedStringResource?
    private(set) var hasLoaded: Bool
    private(set) var isReceivingIntent = false
    var editorItem = ShoppingDraftItem()
    private(set) var isAddingItem = false
    var isEditorPresented = false {
        didSet {
            if isEditorPresented {
                isEditorPresentationActive = true
            }
        }
    }
    private(set) var isEditorPresentationActive = false
    private(set) var editorError: LocalizedStringResource?

    @ObservationIgnored private let interpreter: any DraftInterpreting
    var startsMediaSession: Bool { speech.startsMediaSession && availability == .available }
    @ObservationIgnored private let speech: any SpeechCapturing
    @ObservationIgnored private var persistence: any DraftPersisting
    @ObservationIgnored private let library: FileDraftPersistence?
    private(set) var scope = DraftScope.device
    var submissionOrigin: DraftScope? { library == nil ? nil : scope }
    private(set) var lastInputIDs: [UUID] = []
    private(set) var recoveredIDs: [UUID] = []
    private(set) var overflow: [ShoppingDraftItem] = []
    private(set) var discarded: [ShoppingDraftItem] = []
    private(set) var availableDrafts: [DraftSource] = []
    private(set) var recovering = false
    @ObservationIgnored private var groupLabel: String?
    @ObservationIgnored private var unsaved: [DraftScope: (snapshot: ShoppingDraftSnapshot, blocked: Bool)] = [:]
    @ObservationIgnored private var transition = UUID()
    private(set) var inputReviewID: UUID?
    private(set) var failedInput = false
    private(set) var needsMicrophoneSettings = false
    private(set) var insertedRange: Range<Int>?
    private(set) var inputRevision = UUID()
    @ObservationIgnored private var interpretedText: String?
    @ObservationIgnored private var revisableInterpretedItems: [ShoppingDraftItem] = []
    @ObservationIgnored private var interpretationID: UUID?
    @ObservationIgnored private var interpretationTask: Task<Void, Never>?
    @ObservationIgnored private var captureID: UUID?
    @ObservationIgnored private var dictationStore: String?
    @ObservationIgnored private var textBeforeDictation: String?
    private var currentTranscript: String?
    @ObservationIgnored private var replacesDictatedText = false
    @ObservationIgnored private var finishingID: UUID?
    @ObservationIgnored private var captureTask: Task<Void, Never>?
    @ObservationIgnored private var pendingSnapshot: ShoppingDraftSnapshot?
    @ObservationIgnored private var saveTask: Task<Void, Never>?
    @ObservationIgnored private var loadTask: Task<Void, Never>?
    private(set) var storageBlocked = false
    @ObservationIgnored private var intentRequestIDs: [UUID]

    init(
        interpreter: any DraftInterpreting,
        speech: any SpeechCapturing,
        persistence: any DraftPersisting,
        initialDraft: ShoppingDraftSnapshot? = nil
    ) {
        self.interpreter = interpreter
        self.speech = speech
        self.persistence = persistence
        library = persistence as? FileDraftPersistence
        text = initialDraft?.text ?? ""
        items = initialDraft?.items ?? []
        lastInputIDs = initialDraft?.lastInputIDs ?? []
        discarded = initialDraft?.discarded ?? []
        recoveredIDs = initialDraft?.recoveredIDs ?? []
        overflow = initialDraft?.overflow ?? []
        interpretedText = initialDraft?.interpretedText
        intentRequestIDs = initialDraft?.intentRequestIDs ?? []
        showsRecoveryControls = !(initialDraft?.items.isEmpty ?? true)
            || (initialDraft?.text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty == false
                && initialDraft?.text != initialDraft?.interpretedText)
        hasLoaded = initialDraft != nil
        availability = interpreter.availability
    }

    var canInterpret: Bool {
        hasLoaded && !isReceivingIntent && activity == .idle && availability == .available && text != interpretedText
            && !text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
    }
    var canAddItem: Bool { hasLoaded && !isReceivingIntent && items.count < 50 }

    var showsShoppingText: Bool {
        showsRecoveryControls || activity == .preparingSpeech || activity == .recording || activity == .finishingSpeech
    }

    var liveTranscript: String? {
        guard activity == .recording || activity == .finishingSpeech,
              let currentTranscript, !currentTranscript.isEmpty else { return nil }
        return currentTranscript
    }

    var shoppingText: String {
        get {
            if replacesDictatedText,
               activity == .preparingSpeech || activity == .recording || activity == .finishingSpeech {
                return currentTranscript ?? ""
            }
            return text
        }
        set { text = newValue }
    }

    var showsManualEntry: Bool { availability != .available || showsRecoveryControls }
    var showsDraftReview: Bool { !items.isEmpty && interpretationProposal == nil }

    func revealRecoveryControls() {
        showsRecoveryControls = true
    }

    func takeInterpretationProposal(id: UUID) -> ShoppingDraftSnapshot? {
        guard let proposal = interpretationProposal, proposal.id == id else { return nil }
        interpretationProposal = nil
        revisableInterpretedItems = []
        showsRecoveryControls = true
        return proposal.snapshot
    }

    func editInterpretationProposal(id: UUID) {
        guard interpretationProposal?.id == id else { return }
        interpretationProposal = nil
        showsRecoveryControls = true
    }

    var editorHasLengthIssue: Bool {
        editorLengthMessage(for: .name) != nil || editorLengthMessage(for: .quantity) != nil
            || editorLengthMessage(for: .store) != nil
    }

    func editorLengthMessage(for field: DraftField) -> LocalizedStringResource? {
        let value = switch field {
        case .name: editorItem.name
        case .quantity: editorItem.quantity
        case .store: editorItem.store
        }
        return ShoppingDraftRules.exceedsLength(value, field: field) ? ShoppingDraftRules.lengthMessage(for: field) : nil
    }

    var availabilityMessage: LocalizedStringResource {
        switch availability {
        case .available: "You can interpret the text and review the products before adding them to the group."
        case .deviceNotEligible: "This device does not support Apple Intelligence."
        case .intelligenceDisabled: "Apple Intelligence is turned off. You can turn it on in device Settings."
        case .modelNotReady: "The Apple Intelligence model is not ready yet."
        case .unsupportedLanguage: "Apple Intelligence does not support the app’s current language."
        case .unavailable: "Apple Intelligence is currently unavailable on this device."
        }
    }

    func load() async {
        if let loadTask {
            await loadTask.value
            return
        }
        guard !hasLoaded else { return }
        let task = Task { await restoreDraft() }
        loadTask = task
        await task.value
        loadTask = nil
    }

    private func restoreDraft() async {
        var clearedCompletedText = false
        defer {
            hasLoaded = true
            if clearedCompletedText {
                queuePersistence()
            }
        }
        do {
            if let snapshot = try await persistence.load() {
                text = snapshot.text
                items = snapshot.items
                lastInputIDs = snapshot.lastInputIDs ?? []
                discarded = snapshot.discarded ?? []
                recoveredIDs = snapshot.recoveredIDs ?? []
                overflow = snapshot.overflow ?? []
                interpretedText = snapshot.interpretedText
                intentRequestIDs = Array((snapshot.intentRequestIDs ?? []).suffix(100))
                clearedCompletedText = clearCompletedText()
                showsRecoveryControls = !items.isEmpty || hasUninterpretedText
            }
        } catch {
            storageBlocked = true
            showsRecoveryControls = true
            persistenceNotice = "The saved draft could not be restored. It is kept unchanged. Changes in this session will not be saved when you close the app."
        }
    }

    func refreshAvailability() {
        availability = interpreter.availability
    }

    func beginAddingItem() {
        guard canAddItem else { return }
        stopForEditing()
        editorItem = ShoppingDraftItem()
        isAddingItem = true
        editorError = nil
        isEditorPresented = true
    }

    func beginEditingItem(_ item: ShoppingDraftItem) {
        guard hasLoaded, !isReceivingIntent, items.contains(where: { $0.id == item.id }) else { return }
        stopForEditing()
        editorItem = item
        isAddingItem = false
        editorError = nil
        isEditorPresented = true
    }

    @discardableResult
    func saveEditor(closeEditor: Bool = true) -> ShoppingDraftItem? {
        guard !isReceivingIntent else { return nil }
        guard !editorHasLengthIssue else {
            editorError = nil
            return nil
        }
        do {
            let validated = try PreparedDraftItem(validating: editorItem)
            let saved = ShoppingDraftItem(
                id: validated.id,
                name: validated.name,
                quantity: validated.quantity ?? "",
                store: validated.store
            )
            cancelInterpretation()
            if let index = items.firstIndex(where: { $0.id == saved.id }) {
                items[index] = saved
            } else {
                guard items.count < 50 else {
                    editorError = "The draft can contain up to 50 products."
                    return nil
                }
                items.append(saved)
            }
            preparedItems = nil
            editorError = nil
            if closeEditor {
                isEditorPresented = false
            }
            queuePersistence()
            return saved
        } catch {
            editorError = Self.validationMessage(error)
            return nil
        }
    }

    func cancelEditor() {
        isEditorPresented = false
    }

    func unify(keeping keep: ShoppingDraftItem, removing remove: ShoppingDraftItem) {
        guard !isReceivingIntent, !recovering, activity == .idle, keep.id != remove.id,
              DraftMatch.pairs(self).contains(where: {
                  ($0.original == keep && $0.new == remove) || ($0.original == remove && $0.new == keep)
              }) else { return }
        // The rejected quantity can be in the other list. Never move or send the chosen row.
        overflow.removeAll { $0.id == remove.id }
        recoveredIDs.removeAll { $0 == remove.id }
        lastInputIDs.removeAll { $0 == remove.id }
        removeItem(id: remove.id)
    }

    private var removedPosition: (id: UUID, index: Int)?

    func discardItem(id: UUID) {
        guard !isReceivingIntent, !recovering,
              let index = items.firstIndex(where: { $0.id == id }) else { return }
        removedPosition = (id, index)
        discarded = [items[index]]
        removeItem(id: id)
    }

    func removeItem(id: UUID) {
        guard !isReceivingIntent else { return }
        cancelInterpretation()
        items.removeAll { $0.id == id }
        if items.isEmpty { items = overflow; overflow = [] }
        preparedItems = nil
        queuePersistence()
    }

    func reviewDraft() {
        guard !isReceivingIntent else { return }
        cancelInterpretation()
        do {
            preparedItems = try ShoppingDraftRules.prepare(items)
            notice = nil
        } catch {
            preparedItems = nil
            notice = Self.validationMessage(error)
        }
    }

    func dismissNotice() {
        notice = nil
    }

    var presentedNotice: ShoppingNotice? {
        if let notice {
            return ShoppingNotice(source: .draft, message: notice)
        }
        if let persistenceNotice {
            return ShoppingNotice(source: .storage, message: persistenceNotice)
        }
        return nil
    }

    var presentedEditorNotice: ShoppingNotice? {
        editorError.map { ShoppingNotice(source: .editor, message: $0) }
    }

    func editorPresentationDidDismiss() {
        isEditorPresentationActive = false
    }

    func dismissPresentedNotice(_ snapshot: ShoppingNotice) {
        switch snapshot.source {
        case .draft where notice == snapshot.message:
            notice = nil
        case .editor where editorError == snapshot.message:
            editorError = nil
        default:
            break
        }
    }

    func setActive(_ active: Bool) {
        if active {
            refreshAvailability()
        } else {
            cancelInterpretation()
            stopDictation(discardTranscript: false)
            Task {
                await flushPersistence()
            }
        }
    }

    func cancelInterpretation() {
        if activity == .interpreting || interpretationProposal != nil {
            showsRecoveryControls = true
        }
        interpretationProposal = nil
        interpretationID = nil
        interpretationTask?.cancel()
        interpretationTask = nil
        if activity == .interpreting {
            activity = .idle
        }
    }

    @discardableResult
    func interpretText(defaultStore: String? = nil) -> Task<Void, Never> {
        refreshAvailability()
        guard canInterpret else { return Task {} }
        interpretationProposal = nil
        let id = UUID()
        let input = text
        interpretationID = id
        activity = .interpreting
        notice = nil
        let task = Task {
            do {
                let suggestions = try await interpreter.interpret(input)
                guard interpretationID == id, !Task.isCancelled else { return }
                guard !suggestions.isEmpty else { throw DraftInterpretationError.noProducts }
                let originals = Dictionary(
                    revisableInterpretedItems.map { ($0.id, $0) },
                    uniquingKeysWith: { first, _ in first }
                )
                let retained = items.filter { originals[$0.id] != $0 }
                guard retained.count + suggestions.count <= 50 else { throw DraftInterpretationError.tooManyProducts }
                let additions = suggestions.map { suggestion in
                    let explicit = suggestion.store?.trimmingCharacters(in: .whitespacesAndNewlines)
                    return ShoppingDraftItem(
                        name: suggestion.name, quantity: suggestion.quantity ?? "",
                        store: explicit?.isEmpty == false ? explicit ?? "" : defaultStore ?? ""
                    )
                }
                items = retained + additions
                revisableInterpretedItems = additions
                inputReviewID = id
                interpretedText = input
                preparedItems = nil
                queuePersistence()
                do {
                    _ = try ShoppingDraftRules.prepare(additions)
                    interpretationProposal = DraftInterpretationProposal(
                        snapshot: ShoppingDraftSnapshot(text: input, items: additions, interpretedText: input)
                    )
                } catch let error as DraftValidationError {
                    showsRecoveryControls = true
                    notice = Self.validationMessage(error)
                }
            } catch {
                guard interpretationID == id, !Task.isCancelled else { return }
                showsRecoveryControls = true
                failedInput = error as? DraftInterpretationError == .noProducts
                notice = Self.interpretationMessage(error)
                refreshAvailability()
            }
            guard interpretationID == id else { return }
            interpretationID = nil
            interpretationTask = nil
            activity = .idle
        }
        interpretationTask = task
        return task
    }

    @discardableResult
    func startDictation(replacingText: Bool = false, defaultStore: String? = nil, selection: Range<Int>? = nil) -> Task<Void, Never> {
        guard hasLoaded, !isReceivingIntent, activity == .idle else { return Task {} }
        cancelInterpretation()
        if !replacingText {
            revisableInterpretedItems = []
        }
        let id = UUID()
        dictationStore = defaultStore
        let prefix = replacingText || text == interpretedText ? "" : text.trimmingCharacters(in: .whitespacesAndNewlines)
        captureID = id
        let original = text
        textBeforeDictation = text
        currentTranscript = nil
        replacesDictatedText = replacingText
        activity = .preparingSpeech
        needsMicrophoneSettings = false
        notice = nil
        let task = Task {
            do {
                let stream = try await speech.start()
                for try await event in stream {
                    guard captureID == id, !Task.isCancelled else { return }
                    switch event {
                    case .preparing: break
                    case .recording:
                        activity = .recording
                    case .transcript(let transcript):
                        currentTranscript = transcript
                        if transcript.isEmpty {
                            text = original
                            continue
                        }
                        if let selection {
                            let insertion = DictationInsertion(transcript, in: original, replacing: selection)
                            text = insertion.text
                            insertedRange = insertion.range
                            inputRevision = UUID()
                        } else {
                            text = prefix.isEmpty ? transcript : prefix + "\n" + transcript
                        }
                    }
                }
            } catch {
                guard captureID == id, !Task.isCancelled else { return }
                showsRecoveryControls = true
                needsMicrophoneSettings = (error as? SpeechCaptureError) == .permissionDenied
                notice = Self.speechMessage(error)
            }
            guard captureID == id else { return }
            captureID = nil
            captureTask = nil
            if activity != .finishingSpeech {
                showsRecoveryControls = true
                textBeforeDictation = nil
                replacesDictatedText = false
                activity = .idle
            }
        }
        captureTask = task
        return task
    }

    @discardableResult
    func finishDictation() -> Task<Void, Never> {
        guard activity == .recording, let id = captureID else { return Task {} }
        let task = captureTask
        finishingID = id
        activity = .finishingSpeech
        return Task {
            do {
                try await speech.finish()
            } catch {
                guard finishingID == id else { return }
                showsRecoveryControls = true
                needsMicrophoneSettings = (error as? SpeechCaptureError) == .permissionDenied
                notice = Self.speechMessage(error)
            }
            await task?.value
            guard finishingID == id else { return }
            finishingID = nil
            textBeforeDictation = nil
            let hasTranscript = currentTranscript?.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty == false
            let replacingText = replacesDictatedText
            currentTranscript = nil
            replacesDictatedText = false
            activity = .idle
            guard notice == nil else { return }
            guard hasTranscript else {
                showsRecoveryControls = true
                notice = "No speech was recognized. Try again or add products manually."
                return
            }
            if replacingText {
                interpretedText = nil
                queuePersistence()
            }
            await interpretText(defaultStore: dictationStore).value
            if interpretationProposal == nil && hasUninterpretedText {
                showsRecoveryControls = true
            }
        }
    }

    @discardableResult
    func cancelDictation() -> Task<Void, Never> {
        stopDictation(discardTranscript: true)
    }

    @discardableResult
    private func stopDictation(discardTranscript: Bool) -> Task<Void, Never> {
        guard captureID != nil || finishingID != nil else { return Task {} }
        showsRecoveryControls = true
        captureID = nil
        finishingID = nil
        if discardTranscript, let textBeforeDictation {
            text = textBeforeDictation
        }
        textBeforeDictation = nil
        currentTranscript = nil
        replacesDictatedText = false
        let task = captureTask
        captureTask = nil
        task?.cancel()
        activity = .finishingSpeech
        return Task {
            await speech.cancel()
            await task?.value
            activity = .idle
        }
    }

    func flushPersistence() async {
        await saveTask?.value
    }

    /// Reuses the UI's save queue. A failed save keeps the entry visible for recovery with the same request identity.
    @discardableResult
    func addItemFromIntent(_ item: ShoppingDraftItem) async throws -> Bool {
        guard !isReceivingIntent, !recovering else { throw DraftIntentError.busy }
        isReceivingIntent = true
        defer { isReceivingIntent = false }
        await load()
        guard !storageBlocked else { throw DraftIntentError.storageUnavailable }
        guard activity == .idle, !isEditorPresentationActive, interpretationProposal == nil else {
            throw DraftIntentError.busy
        }
        try Task.checkCancellation()
        let validated = try PreparedDraftItem(validating: item)
        let isNewRequest = !intentRequestIDs.contains(item.id)
        if isNewRequest {
            guard items.count < 50 else { throw DraftValidationError.tooManyItems }
            items.append(ShoppingDraftItem(
                id: item.id,
                name: validated.name,
                quantity: validated.quantity ?? "",
                store: validated.store
            ))
            intentRequestIDs = Array((intentRequestIDs + [item.id]).suffix(100))
            preparedItems = nil
        }
        showsRecoveryControls = true
        queuePersistence()
        await flushPersistence()
        guard persistenceNotice == nil else { throw DraftIntentError.saveFailed }
        return isNewRequest
    }

    /// The initiating deletion confirmation explicitly includes the entire local draft in this environment.
    func clearForConfirmedAccountDeletion() async throws {
        await load()
        cancelInterpretation()
        await stopDictation(discardTranscript: true).value
        await flushPersistence()
        guard !storageBlocked else { throw DraftIntentError.storageUnavailable }
        interpretationProposal = nil
        preparedItems = nil
        interpretedText = nil
        revisableInterpretedItems = []
        intentRequestIDs = []
        lastInputIDs = []
        recoveredIDs = []
        overflow = []
        discarded = []
        editorItem = ShoppingDraftItem()
        editorError = nil
        isEditorPresented = false
        isEditorPresentationActive = false
        items = []
        text = ""
        showsRecoveryControls = false
        notice = nil
        queuePersistence()
        await flushPersistence()
        guard persistenceNotice == nil else { throw DraftIntentError.saveFailed }
    }

    /// Remove only unchanged rows acknowledged by the server before clearing its retry envelope.
    func consumeConfirmedItems(_ confirmed: [ShoppingDraftItem], from origin: DraftScope? = nil) async -> Bool {
        if let library, let origin, origin != scope {
            let store = library.scoped(origin)
            do {
                guard var snapshot = try await store.load() else { return true }
                snapshot.items.removeAll { confirmed.contains($0) }
                if snapshot.items.isEmpty && snapshot.text == snapshot.interpretedText {
                    snapshot.text = ""
                    snapshot.interpretedText = nil
                }
                try await store.save(snapshot)
                await findDrafts()
                return true
            } catch { return false }
        }
        await load()
        await flushPersistence()
        guard !storageBlocked else { return false }
        let originals = Dictionary(confirmed.map { ($0.id, $0) }, uniquingKeysWith: { first, _ in first })
        cancelInterpretation()
        revisableInterpretedItems = []
        items.removeAll { originals[$0.id] == $0 }
        if items.isEmpty { items = overflow; overflow = [] }
        lastInputIDs.removeAll { originals[$0] != nil }
        recoveredIDs.removeAll { originals[$0] != nil }
        discarded = []
        preparedItems = nil
        clearCompletedText()
        queuePersistence()
        await flushPersistence()
        let saved = persistenceNotice == nil
        if saved && items.isEmpty && !hasUninterpretedText {
            showsRecoveryControls = false
        }
        return saved
    }

    @discardableResult
    private func clearCompletedText() -> Bool {
        guard items.isEmpty, text == interpretedText else { return false }
        interpretedText = nil
        text = ""
        return true
    }

    private func stopForEditing() {
        cancelInterpretation()
        showsRecoveryControls = true
        stopDictation(discardTranscript: false)
        notice = nil
    }

    private var hasUninterpretedText: Bool {
        !text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty && text != interpretedText
    }

    private func queuePersistence() {
        guard hasLoaded, !storageBlocked else { return }
        pendingSnapshot = localSnapshot
        startSaving()
    }

    private var localSnapshot: ShoppingDraftSnapshot {
        ShoppingDraftSnapshot(
            text: text,
            items: items,
            interpretedText: interpretedText,
            intentRequestIDs: intentRequestIDs.isEmpty ? nil : intentRequestIDs,
            lastInputIDs: lastInputIDs.isEmpty ? nil : lastInputIDs,
            discarded: discarded.isEmpty ? nil : discarded,
            recoveredIDs: recoveredIDs.isEmpty ? nil : recoveredIDs,
            overflow: overflow.isEmpty ? nil : overflow,
            groupName: groupLabel
        )
    }

    private func startSaving() {
        guard saveTask == nil else { return }
        saveTask = Task {
            while let snapshot = pendingSnapshot {
                pendingSnapshot = nil
                do {
                    try await persistence.save(snapshot)
                    unsaved[scope] = nil
                    persistenceNotice = nil
                } catch {
                    persistenceNotice = "The draft could not be saved on this device. Keep the app open; we will retry with your next change."
                }
            }
            saveTask = nil
        }
    }

    static func validationMessage(_ error: DraftValidationError) -> LocalizedStringResource {
        switch error {
        case .emptyBatch: return "Add at least one product to review the draft."
        case .tooManyItems: return "The draft can contain up to 50 products."
        case .invalidField(_, let field, let reason):
            switch (field, reason) {
            case (.name, .required): return "Enter the product name."
            case (.store, .required): return "Specify a store for each product before reviewing the draft."
            case (_, .tooLong): return ShoppingDraftRules.lengthMessage(for: field)
            case (_, .invalidCharacters): return "This field contains unsupported control characters."
            case (.quantity, .required): return "Review the product quantity."
            }
        }
    }

    private static func interpretationMessage(_ error: any Error) -> LocalizedStringResource {
        switch error as? DraftInterpretationError {
        case .inputTooLong: "The text is too long. Interpret a shorter list; your text is kept."
        case .tooManyProducts: "The result would exceed 50 products. None were added; split the text and review the draft."
        case .noProducts: "No products were found. Edit the text, dictate again, or add products manually."
        case .refused: "This text could not be interpreted. Edit the text, dictate again, or add products manually."
        case .unavailable: "The Apple Intelligence model is currently unavailable. Your draft is kept; you can retry later or continue manually."
        case .failed, .none: "The text could not be interpreted. Your draft is kept; you can retry or continue manually."
        }
    }

    private static func speechMessage(_ error: any Error) -> LocalizedStringResource {
        switch error as? SpeechCaptureError {
        case .permissionDenied: "Microphone access is not allowed. You can allow it in Settings or enter products manually."
        case .unavailable: "Transcription is unavailable on this device. You can type the text or add products manually."
        case .unsupportedLocale: "Transcription is unavailable in the selected language on this device. You can type the text or add products manually."
        case .microphoneUnavailable: "No microphone is available. You can continue manually."
        default: "Recording was interrupted. The recognized text is kept; you can continue manually or dictate again."
        }
    }
}

struct DraftSource: Identifiable {
    let id: DraftScope
    let label: String?
    let count: Int
}

extension ShoppingDraftViewModel {
    func activate(user: UUID?, group: UUID?, name: String? = nil) async {
        guard let library else { await load(); return }
        let target = DraftScope(user: user, group: user == nil ? nil : group)
        if target == scope && hasLoaded {
            if let name { groupLabel = name }
            return
        }
        let token = UUID()
        transition = token
        cancelInterpretation()
        await stopDictation(discardTranscript: false).value
        await loadTask?.value
        await flushPersistence()
        guard token == transition else { return }
        if persistenceNotice != nil && hasLoaded { unsaved[scope] = (localSnapshot, storageBlocked) }
        hasLoaded = false
        scope = target
        groupLabel = name
        persistence = library.scoped(target)
        notice = nil
        persistenceNotice = nil
        storageBlocked = false
        availableDrafts = []
        inputReviewID = nil
        needsMicrophoneSettings = false
        preparedItems = nil
        interpretedText = nil
        revisableInterpretedItems = []
        discarded = []
        editorItem = ShoppingDraftItem()
        isEditorPresented = false
        editorError = nil
        failedInput = false
        insertedRange = nil
        apply(ShoppingDraftSnapshot())
        if let pending = unsaved[target] {
            apply(pending.snapshot)
            hasLoaded = true
            storageBlocked = pending.blocked
            persistenceNotice = storageBlocked ? "Draft unavailable" : "Unsaved draft"
        } else {
            await load()
        }
        guard token == transition else { return }
        await findDrafts()
    }

    private func apply(_ snapshot: ShoppingDraftSnapshot) {
        text = snapshot.text
        items = snapshot.items
        overflow = snapshot.overflow ?? []
        recoveredIDs = snapshot.recoveredIDs ?? []
        lastInputIDs = snapshot.lastInputIDs ?? []
        discarded = snapshot.discarded ?? []
        interpretedText = snapshot.interpretedText
        intentRequestIDs = snapshot.intentRequestIDs ?? []
        showsRecoveryControls = !items.isEmpty || hasUninterpretedText
    }

    func deleteDrafts(for user: UUID) async throws {
        guard let library else { return }
        await flushPersistence()
        try await library.deleteAccount(user)
        unsaved = unsaved.filter { $0.key.user != user }
    }

    func findDrafts() async {
        guard let library, let user = scope.user else { return }
        let token = transition
        do {
            let sources = try await library.recoverableScopes(user: user, excluding: scope.group)
            var found: [DraftSource] = []
            for key in [DraftScope.device] + sources {
                guard let snapshot = try? await library.scoped(key).load(),
                      !snapshot.items.isEmpty || !snapshot.text.isEmpty else { continue }
                found.append(DraftSource(id: key, label: snapshot.groupName, count: snapshot.items.count + (snapshot.overflow?.count ?? 0)))
            }
            if transition == token { availableDrafts = found }
        } catch {
            if transition == token { notice = "Draft unavailable" }
        }
    }

    func discardSavedDraft(_ source: DraftScope) async {
        guard let library, let user = scope.user, source != scope, source == .device || source.user == user,
              availableDrafts.contains(where: { $0.id == source }), !recovering, activity == .idle else { return }
        recovering = true
        defer { recovering = false }
        let token = transition
        do {
            try await library.scoped(source).save(ShoppingDraftSnapshot())
            unsaved[source] = nil
            if token == transition { await findDrafts() }
        } catch {
            if token == transition { notice = "Draft unavailable" }
        }
    }

    func retryStorage(importing source: DraftScope? = nil) async {
        guard hasLoaded, !recovering, activity == .idle, !isReceivingIntent else { return }
        recovering = true
        defer { recovering = false }
        let token = transition
        await flushPersistence()
        guard token == transition else { return }
        if source == nil && !storageBlocked {
            queuePersistence()
            await flushPersistence()
            return
        }
        let reader: any DraftPersisting
        if let source {
            guard let library, !storageBlocked, source != scope, source == .device || source.user == scope.user,
                  availableDrafts.contains(where: { $0.id == source }) else { return }
            reader = library.scoped(source)
        } else {
            reader = persistence
        }
        do {
            let original = try await reader.load() ?? ShoppingDraftSnapshot()
            guard transition == token else { return }
            let existing = items + overflow
            let additions = (original.items + (original.overflow ?? [])).filter { !existing.contains($0) }.map { row in
                var copy = row
                if existing.contains(where: { $0.id == row.id }) { copy.id = UUID() }
                return copy
            }
            guard existing.count + additions.count <= 100 else { notice = "Review the current draft first."; return }
            let previous = original.text == original.interpretedText ? "" : original.text
            if !previous.isEmpty && previous != text && !text.hasSuffix("\n" + previous) {
                text = [hasUninterpretedText ? text : "", previous].filter { !$0.isEmpty }.joined(separator: "\n")
            }
            let all = existing + additions
            recoveredIDs = additions.map(\.id)
            if all.count > 50 {
                let split = existing.count <= 50 && additions.count <= 50 ? existing.count : 50
                items = Array(all.prefix(split))
                overflow = Array(all.dropFirst(split))
            } else {
                items = all
                overflow = []
            }
            intentRequestIDs = Array((intentRequestIDs + (original.intentRequestIDs ?? [])).suffix(100))
            storageBlocked = false
            preparedItems = nil
            notice = nil
            queuePersistence()
            await flushPersistence()
            guard transition == token, persistenceNotice == nil else { return }
            unsaved[scope] = nil
            if source != nil {
                try await reader.save(ShoppingDraftSnapshot())
                await findDrafts()
            }
        } catch {
            if token == transition { notice = "Draft unavailable" }
        }
    }

    func finishInputReview() {
        if !revisableInterpretedItems.isEmpty {
            lastInputIDs = revisableInterpretedItems.map(\.id)
            if let proposal = interpretationProposal { editInterpretationProposal(id: proposal.id) }
            revisableInterpretedItems = []
            interpretedText = nil
            text = ""
            discarded = []
            queuePersistence()
        }
    }

    func moveRows(_ ids: Set<UUID>, to store: String) {
        guard !isReceivingIntent, !recovering else { return }
        notice = nil
        for index in items.indices where ids.contains(items[index].id) { items[index].store = store }
        preparedItems = nil
        queuePersistence()
    }

    func discardInput() {
        removedPosition = nil
        discarded = items.filter { lastInputIDs.contains($0.id) }
        items.removeAll { lastInputIDs.contains($0.id) }
        preparedItems = nil
        queuePersistence()
    }

    func undoDiscard() {
        guard !isReceivingIntent, !recovering, !discarded.isEmpty else { return }
        if items.count + discarded.count <= 50 {
            if let position = removedPosition, discarded.count == 1, discarded.first?.id == position.id {
                items.insert(discarded[0], at: min(position.index, items.count))
            } else {
                items += discarded
            }
        } else if overflow.isEmpty {
            overflow = items
            items = discarded
        } else {
            return
        }
        preparedItems = nil
        removedPosition = nil
        discarded = []
        queuePersistence()
    }

    func emptyDraft() {
        cancelInterpretation()
        items = []
        discarded = []
        lastInputIDs = []
        recoveredIDs = []
        overflow = []
        revisableInterpretedItems = []
        preparedItems = nil
        interpretedText = nil
        text = ""
        queuePersistence()
    }

    func swapRecovered() {
        guard !overflow.isEmpty else { return }
        let previous = items
        items = overflow
        overflow = previous
        preparedItems = nil
        queuePersistence()
    }
}
