import SwiftUI

struct DraftItemEditor: View {
    @Bindable var viewModel: ShoppingDraftViewModel
    var shared: SharedShoppingViewModel? = nil

    var onSaved: (() -> Void)? = nil

    @State private var customStore = false
    @State private var selections: [DraftField: TextSelection] = [:]
    @State private var previousSelection: TextSelection?
    @State private var resumeEditing = false
    private var addsDirectly: Bool { viewModel.isAddingItem && !viewModel.storageBlocked && shared?.canUseShopping == true }

    @State private var original: ShoppingDraftItem?
    @State private var previousFocus: DraftField?
    @State private var discard = false
    @State private var saving = false
    @State private var touched: Set<DraftField> = []
    @FocusState private var focus: DraftField?
    @Environment(\.dynamicTypeSize) private var size

    private var changed: Bool { original.map { $0 != viewModel.editorItem } ?? false }
    private var busy: Bool { saving || shared?.isBusy == true }
    private var validationError: DraftValidationError? {
        do {
            _ = try PreparedDraftItem(validating: viewModel.editorItem)
            return nil
        } catch { return error }
    }

    private func close() {
        guard !busy else { return }
        if changed {
            resumeEditing = false
            previousFocus = focus
            previousSelection = focus.flatMap { selections[$0] }
            focus = nil
            discard = true
        } else {
            viewModel.cancelEditor()
        }
    }

    private func save() {
        guard !busy, validationError == nil, changed || viewModel.isAddingItem else { return }
        focus = nil
        if let shared, addsDirectly {
            saving = true
            Task {
                await shared.addManualItem()
                saving = false
            }
        } else if viewModel.saveEditor() != nil {
            onSaved?()
        }
    }

    private var storeField: some View {
        TextField("Store", text: $viewModel.editorItem.store, selection: $selections[.store],
                  axis: size.isAccessibilitySize ? .vertical : .horizontal)
            .focused($focus, equals: .store)
            .submitLabel(.done)
            .onSubmit { focus = nil }
    }

    @ViewBuilder private var storeControl: some View {
        if let shared, !shared.stores.isEmpty {
            HStack {
                if customStore { storeField }
                Menu {
                    Picker("Store", selection: Binding(get: { viewModel.editorItem.store }, set: { name in
                        selections[.store] = nil
                        viewModel.editorItem.store = name
                        customStore = false
                        focus = nil
                    })) {
                        ForEach(shared.stores) { store in
                            Text(verbatim: store.name).tag(store.name)
                        }
                    }
                    .pickerStyle(.inline)
                    Divider()
                    Button("Another store", systemImage: "plus") {
                        if !customStore {
                            selections[.store] = nil
                            viewModel.editorItem.store = ""
                            customStore = true
                        }
                        focus = .store
                    }
                } label: {
                    HStack {
                        if !customStore {
                            if viewModel.editorItem.store.isEmpty { Text("Store").foregroundStyle(.secondary) }
                            else { Text(verbatim: viewModel.editorItem.store).foregroundStyle(.primary) }
                            Spacer()
                        }
                        Image(systemName: "chevron.down")
                    }
                    .frame(minWidth: 44, minHeight: 44)
                    .contentShape(Rectangle())
                }
                .buttonStyle(.borderless)
                .accessibilityLabel("Store")
                .accessibilityValue(Text(verbatim: viewModel.editorItem.store))
                .accessibilityIdentifier("manual.storeMenu")
                .simultaneousGesture(TapGesture().onEnded { focus = nil })
            }
        } else {
            storeField
        }
    }

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    VStack(alignment: .leading, spacing: 6) {
                        TextField("Product", text: $viewModel.editorItem.name, selection: $selections[.name],
                                  axis: size.isAccessibilitySize ? .vertical : .horizontal)
                            .focused($focus, equals: .name)
                            .submitLabel(.next)
                            .onSubmit { focus = .quantity }
                            .accessibilityHint("Include any variants you need, such as lactose-free.")
                        if touched.contains(.name), viewModel.editorItem.name.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
                            Text("Enter a product name.").font(.footnote).foregroundStyle(.danger)
                        }
                        if let message = viewModel.editorLengthMessage(for: .name) {
                            Text(message)
                                .font(.footnote)
                                .foregroundStyle(.danger)
                                .fixedSize(horizontal: false, vertical: true)
                        }
                    }
                    VStack(alignment: .leading, spacing: 6) {
                        TextField("Quantity", text: $viewModel.editorItem.quantity, selection: $selections[.quantity],
                                  axis: size.isAccessibilitySize ? .vertical : .horizontal)
                            .focused($focus, equals: .quantity)
                            .submitLabel(.done)
                            .onSubmit { focus = nil }
                            .accessibilityIdentifier("manual.quantity")
                            .accessibilityLabel("Quantity, optional")
                        if let message = viewModel.editorLengthMessage(for: .quantity) {
                            Text(message)
                                .font(.footnote)
                                .foregroundStyle(.danger)
                                .fixedSize(horizontal: false, vertical: true)
                        }
                    }
                    VStack(alignment: .leading, spacing: 6) {
                        storeControl
                        if touched.contains(.store), viewModel.editorItem.store.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
                            Text("Specify a store").font(.footnote).foregroundStyle(.danger)
                        }
                        if let message = viewModel.editorLengthMessage(for: .store) {
                            Text(message)
                                .font(.footnote)
                                .foregroundStyle(.danger)
                                .fixedSize(horizontal: false, vertical: true)
                        }
                    }
                }
                .listRowBackground(Color.surface)
                .disabled(busy)
                if let validationError, case .invalidField(_, _, .invalidCharacters) = validationError {
                    Text(ShoppingDraftViewModel.validationMessage(validationError))
                        .font(.footnote).foregroundStyle(.danger)
                }

                if let shared, addsDirectly {
                    DraftStoreClarificationSection(viewModel: shared, storeName: viewModel.editorItem.store)
                }

                if !addsDirectly && shared?.hasRestrictedGroup == true {
                    Text("This product is saved on this device until you choose a group with full shopping access.")
                        .font(.footnote).foregroundStyle(.textSecondary)
                }
            }
            .modifier(ShoppingFormStyle())
            .scrollDismissesKeyboard(.interactively)
            .navigationTitle("Product")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button("Close", systemImage: "xmark", action: close)
                        .accessibilityIdentifier("manual.close").disabled(busy)
                }
                ToolbarItem(placement: .confirmationAction) {
                    Button(action: save) {
                        if saving { ProgressView() }
                        else if addsDirectly { Text("Add") }
                        else { Label("Save", systemImage: "checkmark").labelStyle(.iconOnly) }
                    }
                    .accessibilityIdentifier("manual.save")
                    .disabled(busy || (!changed && !viewModel.isAddingItem) || validationError != nil || shared?.draftIsLocked == true
                        || (addsDirectly && shared?.canPerformShopping != true))
                }
                ToolbarItemGroup(placement: .keyboard) {
                    Spacer()
                    Button("Hide keyboard", systemImage: "keyboard.chevron.compact.down") { focus = nil }
                }
            }
        }
        .presentationDetents(size.isAccessibilitySize ? [.large] : (addsDirectly || size > .large ? [.medium, .large] : [.height(330), .large]))
        .presentationDragIndicator(.visible)
        .onAppear {
            if original == nil {
                original = viewModel.editorItem
                let store = viewModel.editorItem.store
                customStore = !store.isEmpty && shared?.stores.contains(where: { $0.name == store }) != true
                if viewModel.isAddingItem { focus = .name }
            }
        }
        .onChange(of: focus) { old, _ in
            if let old { touched.insert(old) }
        }
        .interactiveDismissDisabled(changed || busy)
        .background(ShoppingDismissGuard(blocking: changed || busy, attempt: close))
        .shoppingAlert(Text("Unsaved changes"), isPresented: $discard) {
            ShoppingAlertActions(primaryTitle: Text("Discard changes"), primaryRole: .destructive,
                                 secondaryTitle: Text("Keep editing")) {
                viewModel.cancelEditor()
            } cancel: { resumeEditing = true }
        } message: { EmptyView() }
        .task(id: resumeEditing) {
            guard resumeEditing, let field = previousFocus else { return }
            // Let the alert relinquish first responder before restoring the insertion point.
            try? await Task.sleep(for: .milliseconds(300))
            guard !Task.isCancelled, !discard, focus == nil, changed else { return }
            focus = field
            await Task.yield()
            if focus == field { selections[field] = previousSelection }
            resumeEditing = false
        }
        .modifier(ShoppingNoticeModifier(
            notice: viewModel.presentedEditorNotice ?? shared?.alertNotice,
            isEnabled: viewModel.isEditorPresented,
            dismiss: { notice in
                if notice.source == .editor {
                    viewModel.dismissPresentedNotice(notice)
                } else {
                    shared?.dismissPresentedNotice(notice)
                }
            }
        ))
    }
}

#Preview(traits: .shoppingDraft) {
    @Previewable @Environment(ShoppingDraftViewModel.self) var viewModel
    DraftItemEditor(viewModel: viewModel)
}

#Preview("Missing store", traits: .shoppingDraft(.missingStore)) {
    @Previewable @Environment(ShoppingDraftViewModel.self) var viewModel
    DraftItemEditor(viewModel: viewModel)
}

#Preview("New product", traits: .shoppingDraft(.empty)) {
    @Previewable @Environment(ShoppingDraftViewModel.self) var viewModel
    DraftItemEditor(viewModel: viewModel)
}

#Preview("Add to group", traits: .sharedShopping) {
    @Previewable @Environment(SharedShoppingViewModel.self) var viewModel
    DraftItemEditor(viewModel: viewModel.draft, shared: viewModel)
        .onAppear {
            viewModel.draft.beginAddingItem()
            viewModel.draft.editorItem.name = "Bread"
            viewModel.draft.editorItem.quantity = "2"
            viewModel.draft.editorItem.store = "Mercadona Centro"
        }
}

#Preview("Length limits", traits: .shoppingDraft(.empty)) {
    @Previewable @Environment(ShoppingDraftViewModel.self) var viewModel
    DraftItemEditor(viewModel: viewModel)
        .onAppear {
            viewModel.beginAddingItem()
            viewModel.editorItem.name = "Wholemeal hamburger buns with sesame seeds for the weekend barbecue"
            viewModel.editorItem.store = "The supermarket near the station in the city centre"
        }
}
