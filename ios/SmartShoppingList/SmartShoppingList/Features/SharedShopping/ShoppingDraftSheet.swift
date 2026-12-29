import SwiftUI

struct ShoppingDraftSheet: View {
    @Bindable var model: SharedShoppingViewModel
    @Bindable var draft: ShoppingDraftViewModel
    @Environment(\.dismiss) private var dismiss
    @AccessibilityFocusState(for: .voiceOver) private var focus: DraftItemAccessibilityTarget?
    @State private var submitting = false
    @State private var feedback: ShoppingFeedbackEvent?
    @State private var emptying = false
    @State private var onlyNew: Bool
    @State private var editedID: UUID?
    @State private var detent: PresentationDetent
    @State private var pendingFocus: DraftItemAccessibilityTarget?
    @State private var merging: DraftMatch?
    @State private var showingLimit = false
    @State private var importing: DraftSource?
    @State private var moving: Set<UUID> = []
    @State private var storeName = ""
    @Environment(\.dynamicTypeSize) private var size

    init(model: SharedShoppingViewModel, draft: ShoppingDraftViewModel, onlyNew: Bool = false) {
        self.model = model
        self.draft = draft
        _onlyNew = State(initialValue: onlyNew)
        _detent = State(initialValue: onlyNew || draft.items.count <= 1 ? .medium : .large)
    }

    private var fresh: [ShoppingDraftItem] { draft.items.filter { draft.lastInputIDs.contains($0.id) } }
    private var filtering: Bool { !fresh.isEmpty && fresh.count < draft.items.count && draft.overflow.isEmpty }
    private var visible: [ShoppingDraftItem] { filtering && onlyNew ? fresh : draft.items }
    private var destinations: [String] {
        var seen = Set<String>()
        return visible.compactMap { seen.insert($0.store).inserted ? $0.store : nil }
    }
    private var locked: Bool { model.draftIsLocked || submitting || draft.isEditorPresentationActive }

    private var emptyButton: some View {
        Button(role: .destructive) { emptying = true } label: {
            Label("Empty draft", systemImage: "trash")
        }
        .accessibilityIdentifier("draft.empty")
    }

    var body: some View {
        NavigationStack {
            List {
                recovery
                ForEach(destinations, id: \.self) { destination in
                    let rows = visible.filter { $0.store == destination }
                    Section {
                        ForEach(rows) { item in
                            DraftItemRow(item: item, showsStore: false, position: duplicatePosition(item), accessibilityFocus: $focus) {
                                editedID = item.id
                                draft.beginEditingItem(item)
                            } onRemove: {
                                draft.discardItem(id: item.id)
                                feedback = .init(id: UUID(), signal: .removal)
                            }
                        }
                    } header: {
                        Menu {
                            ForEach(model.stores) { store in
                                Button {
                                    move(Set(rows.map(\.id)), to: store.name)
                                } label: {
                                    if store.name == destination { Label(store.name, systemImage: "checkmark") }
                                    else { Text(store.name) }
                                }
                            }
                            Divider()
                            Button("Another store", systemImage: "plus") {
                                storeName = ""
                                moving = Set(rows.map(\.id))
                            }
                        } label: {
                            HStack {
                                Text(destination.isEmpty ? String(localized: "Specify a store") : destination)
                                Image(systemName: "chevron.down")
                            }
                            .font(.headline).frame(minHeight: 44).textCase(nil)
                        }
                        .accessibilityRemoveTraits(.isButton)
                        .accessibilityValue(rows.count == 1 ? Text("One product") : Text("\(rows.count) products"))
                        .accessibilityHint("Changes the store for the visible products in this section.")
                        .accessibilityFocused($focus, equals: .store(destination))
                    }
                    .disabled(locked)
                }
                DraftStoreClarificationSection(viewModel: model)
                if !resolved.isEmpty && resolved.count < visible.count {
                    Button("Add resolved products") { submit(resolved) }
                        .disabled(locked || draft.storageBlocked || !model.canAddSharedContent)
                }
                if let message = draft.notice ?? model.notice { Text(message).foregroundStyle(.danger) }
            }
            .safeAreaInset(edge: .top, spacing: 0) {
                if filtering {
                    Picker("Review", selection: $onlyNew) {
                        Text("New only").tag(true)
                        Text("Entire draft").tag(false)
                    }
                    .pickerStyle(.segmented)
                    .dynamicTypeSize(...DynamicTypeSize.accessibility1)
                    .padding(.horizontal, ShoppingGeometry.margin).padding(.top, 8)
                    .disabled(locked)
                }
            }
            .navigationTitle("Review")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .principal) {
                    Text("Review").font(.headline).accessibilityAddTraits(.isHeader)
                        .accessibilityFocused($focus, equals: .heading)
                }
                ToolbarItem(placement: .cancellationAction) {
                    Button("Close", systemImage: "xmark") { dismiss() }
                        .accessibilityIdentifier("draft.close").disabled(submitting || draft.recovering)
                }
                ToolbarItem(placement: .primaryAction) {
                    if fresh.isEmpty {
                        emptyButton
                            .accessibilityFocused($focus, equals: .options)
                            .labelStyle(.iconOnly)
                            .disabled(locked || (draft.items.isEmpty && draft.overflow.isEmpty && draft.discarded.isEmpty))
                    } else {
                        Menu {
                            Button("Discard last entry", systemImage: "arrow.uturn.backward") {
                                draft.discardInput()
                                feedback = .init(id: UUID(), signal: .removal)
                                restore(.heading)
                            }
                            emptyButton
                        } label: { Label("Draft options", systemImage: "ellipsis.circle") }
                        .accessibilityIdentifier("draft.options")
                        .accessibilityFocused($focus, equals: .options)
                        .disabled(locked)
                    }
                }
            }
            .safeAreaInset(edge: .bottom) {
                VStack(spacing: 8) {
                    if !draft.discarded.isEmpty {
                        if draft.discarded.count == 1 {
                            ShoppingMessageView(message: .removed) {
                                draft.undoDiscard()
                                feedback = .init(id: UUID(), signal: .undoRemoval)
                            }
                            .shoppingFloatingSurface(notice: true)
                            .disabled(locked || !canUndo)
                        } else {
                            Button("Undo", systemImage: "arrow.uturn.backward") { draft.undoDiscard() }
                                .frame(minHeight: 44).disabled(locked || !canUndo)
                        }
                    }
                    if model.canUseShopping && !visible.isEmpty {
                        ShoppingProgressButton(title: submitTitle, busy: submitting) {
                            submit(visible)
                        }
                        .accessibilityLabel(visible.count == 1 ? Text("Add one product to \(model.reviewedGroupName)")
                            : Text("Add \(visible.count) products to \(model.reviewedGroupName)"))
                        .accessibilityIdentifier("draft.submit")
                        .dynamicTypeSize(...DynamicTypeSize.accessibility4)
                        .frame(maxWidth: 440).padding()
                        .frame(maxWidth: .infinity).background(.bar)
                        .disabled(locked || !model.canAddSharedContent || draft.activity != .idle || draft.storageBlocked)
                    }
                }
            }
            .onChange(of: draft.items.isEmpty) { _, empty in
                if empty && draft.discarded.isEmpty && draft.overflow.isEmpty && !submitting { dismiss() }
            }
            .sheet(isPresented: $draft.isEditorPresented, onDismiss: {
                draft.editorPresentationDidDismiss()
                if let editedID { restore(.edit(editedID)) }
                editedID = nil
            }) {
                DraftItemEditor(viewModel: draft, shared: model, onSaved: {
                    feedback = .init(id: UUID(), signal: .savedEdit)
                })
            }
            .sheet(isPresented: Binding(get: { !moving.isEmpty }, set: { if !$0 { moving = [] } })) {
                ShoppingSheet(title: "Another store") {
                    TextField("Store", text: $storeName).textFieldStyle(.roundedBorder)
                    ShoppingProgressButton(title: "Save") {
                        move(moving, to: storeName)
                        moving = []
                    }
                    .disabled(ShoppingDraftRules.normalized(storeName)?.isEmpty != false
                        || ShoppingDraftRules.exceedsLength(storeName, field: .store))
                }
            }
            .sheet(item: $importing) { source in
                ShoppingSheet(title: "Recover draft") {
                    VStack(spacing: 16) {
                        Text("Move this draft to \(model.reviewedGroupName)? Nothing will be sent.")
                        ShoppingProgressButton(title: "Recover", busy: draft.recovering) {
                            Task {
                                guard model.recoverableDrafts.contains(where: { $0.id == source.id }) else { return }
                                await draft.retryStorage(importing: source.id)
                                importing = nil
                                if draft.items.isEmpty && !draft.text.isEmpty { dismiss() }
                            }
                        }.disabled(locked || draft.storageBlocked)
                    }
                }
            }
            .sheet(item: $merging) { pair in
                DraftMatchSheet(pair: pair) { keep, remove in
                    guard !locked else { return }
                    draft.unify(keeping: keep, removing: remove)
                }
            }
            .sheet(isPresented: $showingLimit) {
                ShoppingSheet(title: "Draft capacity") { Text("Review up to 50 products at a time. Both lists are kept.") }
            }
            .background {
                ShoppingConfirmation(
                    presented: $emptying, title: String(localized: "Empty entire draft?"),
                    message: visible.count < draft.items.count || !draft.overflow.isEmpty || !draft.discarded.isEmpty
                        ? "All products and text will be removed, including hidden rows."
                        : "All products and text will be removed.",
                    action: "Empty draft", destructive: true
                ) {
                    guard !locked else { return }
                    draft.emptyDraft()
                    dismiss()
                }
            }
        }
        .shoppingFeedback(feedback)
        .interactiveDismissDisabled(submitting || draft.recovering)
        .tint(.appPrimary)
        .presentationDetents(compactReview ? [.medium, .large] : [.large], selection: $detent)
        .onChange(of: compactReview, initial: true) { _, compact in
            detent = compact ? .medium : .large
        }
        .onChange(of: emptying) { _, active in
            if !active && !draft.items.isEmpty { restore(.options) }
        }
        .onAppear { restore(.heading) }
        .task(id: pendingFocus) {
            guard let target = pendingFocus else { return }
            do { try await Task.sleep(for: .milliseconds(350)) } catch { return }
            focus = target
            pendingFocus = nil
        }
    }

    private func restore(_ target: DraftItemAccessibilityTarget) {
        pendingFocus = target
    }

    private func duplicatePosition(_ item: ShoppingDraftItem) -> Int? {
        guard visible.contains(where: { $0.id != item.id && $0.name == item.name }),
              let index = visible.firstIndex(where: { $0.id == item.id }) else { return nil }
        return index + 1
    }

    private func move(_ ids: Set<UUID>, to store: String) {
        guard draft.items.contains(where: { ids.contains($0.id) && $0.store != store }) else { return }
        draft.moveRows(ids, to: store)
        guard draft.items.allSatisfy({ !ids.contains($0.id) || $0.store == store }) else { return }
        feedback = .init(id: UUID(), signal: .storeChange)
        restore(.store(store))
    }

    private var compactReview: Bool {
        visible.count <= 1 && size <= .large && draft.overflow.isEmpty
            && draft.persistenceNotice == nil && model.recoverableDrafts.isEmpty && model.storeChoices.isEmpty
    }

    private var canUndo: Bool {
        draft.overflow.isEmpty || draft.items.count + draft.discarded.count <= 50
    }

    private var submitTitle: LocalizedStringKey {
        if size.isAccessibilitySize || model.reviewedGroupName.count > 22 { return "Add · \(visible.count)" }
        if visible.count == 1 { return "Add 1 product to \(model.reviewedGroupName)" }
        return "Add \(visible.count) products to \(model.reviewedGroupName)"
    }

    private var resolved: [ShoppingDraftItem] {
        visible.filter { row in
            guard (try? PreparedDraftItem(validating: row)) != nil else { return false }
            return !model.storeChoices.contains { choice in
                choice.selection.isEmpty && model.needsStoreClarification(choice, storeName: row.store)
            }
        }
    }

    private func submit(_ rows: [ShoppingDraftItem]) {
        guard !locked else { return }
        let ids = Set(rows.map(\.id))
        submitting = true
        Task {
            await model.addDraftItems(only: ids)
            submitting = false
            if model.pendingOperation != nil || draft.items.allSatisfy({ !ids.contains($0.id) }) {
                dismiss()
            }
        }
    }

    @ViewBuilder private var recovery: some View {
        if let message = draft.persistenceNotice {
            Text(message).foregroundStyle(.warning)
            Button("Retry") { Task { await draft.retryStorage() } }.disabled(locked)
        }
        if !model.recoverableDrafts.isEmpty {
            Menu("Recover draft", systemImage: "doc.on.doc") {
                ForEach(model.recoverableDrafts) { source in
                    let fallback = source.id == .device ? String(localized: "On this device") : (source.id.group == nil ? String(localized: "Without a group") : String(localized: "Other group"))
                    Button("\(source.label ?? fallback) · \(source.count)") {
                        importing = source
                    }
                }
            }.disabled(locked || draft.storageBlocked)
        }
        if !draft.overflow.isEmpty {
            HStack {
                let original = draft.items.first.map { draft.recoveredIDs.contains($0.id) } ?? false
                Picker("Review", selection: Binding(get: { original }, set: {
                    if $0 != original { draft.swapRecovered() }
                })) {
                    Text("New · \(original ? draft.overflow.count : draft.items.count)").tag(false)
                    Text("Original · \(original ? draft.items.count : draft.overflow.count)").tag(true)
                }.pickerStyle(.segmented)
                Button("Draft capacity", systemImage: "info.circle") { showingLimit = true }
                    .labelStyle(.iconOnly).buttonStyle(.borderless)
            }.disabled(locked)
        }
        ForEach(DraftMatch.pairs(draft)) { pair in
            Button { merging = pair } label: {
                VStack(alignment: .leading, spacing: 6) {
                    Text(pair.new.name).font(.headline)
                    ViewThatFits(in: .horizontal) {
                        if pair.sameUnit {
                            Text("\(pair.original.quantity) · \(pair.new.quantity)").fixedSize()
                        }
                        VStack(alignment: .leading) {
                            Text("Original · \(pair.original.quantity)")
                            Text("New · \(pair.new.quantity)")
                        }
                    }.foregroundStyle(.textSecondary)
                }.frame(maxWidth: .infinity, alignment: .leading).contentShape(Rectangle())
            }.disabled(locked)
        }
    }
}

private struct DraftMatchSheet: View {
    let pair: DraftMatch
    let merge: (ShoppingDraftItem, ShoppingDraftItem) -> Void
    @Environment(\.dismiss) private var dismiss
    @State private var chosen: UUID?

    var body: some View {
        ShoppingSheet(title: "Review") {
            VStack(spacing: 16) {
                Text(pair.new.name).font(.headline)
                ForEach([pair.original, pair.new]) { row in
                    Button { chosen = row.id } label: {
                        HStack {
                            VStack(alignment: .leading) {
                                Text(row == pair.original ? "Original" : "New")
                                Text(row.quantity.isEmpty ? String(localized: "Quantity not specified") : row.quantity)
                            }
                            Spacer()
                            Image(systemName: chosen == row.id ? "checkmark.circle.fill" : "circle")
                        }.frame(minHeight: 44)
                    }.accessibilityAddTraits(chosen == row.id ? .isSelected : [])
                }
                ShoppingProgressButton(title: "Merge") {
                    if chosen == pair.new.id { merge(pair.new, pair.original) }
                    else { merge(pair.original, pair.new) }
                    dismiss()
                }.disabled(chosen == nil)
            }
        }
    }
}
