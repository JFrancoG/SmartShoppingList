import SwiftUI

struct SharedItemEditorView: View {
    @Bindable var viewModel: SharedShoppingViewModel
    @Environment(\.dynamicTypeSize) private var size
    @FocusState private var focused: DraftField?
    @State private var previousStore: UUID?
    @State private var touched: Set<DraftField> = []
    @State private var discard = false
    @AccessibilityFocusState(for: .voiceOver) private var spokenField: DraftField?
    @AccessibilityFocusState(for: .voiceOver) private var heading: Bool
    @State private var requestedField: DraftField?
    @State private var previousFocus: DraftField?
    @State private var lastEdited: DraftField?
    @State private var selections: [DraftField: TextSelection] = [:]
    @State private var previousSelection: TextSelection?
    @State private var resumeEditing = false
    @State private var saving = false
    @State private var height: CGFloat = 0
    @State private var headerHeight: CGFloat = 60

    private var locked: Bool { saving || viewModel.isBusy || viewModel.pendingOperation != nil }

    var body: some View {
        VStack(spacing: 0) {
            header
                .onGeometryChange(for: CGFloat.self) { $0.size.height } action: { headerHeight = $0 }
            ScrollView {
                VStack(spacing: 16) {
                    VStack(spacing: 0) {
                        field(.name, title: "Name", value: $viewModel.editName)
                        Divider()
                        field(.quantity, title: "Quantity", value: $viewModel.editQuantity)
                        Divider()
                        destination
                    }
                    .padding(.horizontal, 16).padding(.vertical, 8).shoppingCard()
                    .disabled(saving || viewModel.pendingOperation != nil)
                    if viewModel.pendingOperation != nil {
                        SharedOperationSection(viewModel: viewModel)
                    } else {
                        ShoppingEditRecovery(model: viewModel)
                    }
                }
                .padding(.vertical, 16)
                .onGeometryChange(for: CGFloat.self) { $0.size.height } action: { height = $0 }
            }
            .scrollBounceBehavior(.basedOnSize)
            .scrollDismissesKeyboard(.interactively)
        }
        .padding(.horizontal, 16)
        .background(.canvas)
        .tint(.appPrimary)
        .presentationDetents(height > 0 ? [.height(height + headerHeight), .large] : [.medium, .large])
        .presentationDragIndicator(.visible)
        .task(id: requestedField) {
            do { try await Task.sleep(for: .milliseconds(350)) } catch { return }
            guard !discard else { return }
            if let requestedField { spokenField = requestedField }
            else if focused == nil { heading = true }
        }
        .task(id: resumeEditing) {
            guard resumeEditing else { return }
            defer { resumeEditing = false }
            // Let the alert release first responder before requesting the keyboard again.
            do { try await Task.sleep(for: .milliseconds(350)) } catch { return }
            guard !discard, viewModel.isItemEditorPresented, focused == nil else { return }
            guard let field = previousFocus else {
                heading = true
                return
            }
            focused = field
            await Task.yield()
            guard !Task.isCancelled, focused == field else { return }
            selections[field] = previousSelection
            spokenField = field
        }
        .interactiveDismissDisabled(viewModel.editHasChanges || locked)
        .background(ShoppingDismissGuard(blocking: viewModel.editHasChanges || locked, attempt: close))
        .onChange(of: focused) { old, _ in
            if let old { touched.insert(old) }
        }
        .onChange(of: viewModel.editStoreID, initial: true) { _, id in
            if let id {
                previousStore = id
                if lastEdited == .store { lastEdited = nil }
                requestedField = nil
            }
        }
        .shoppingAlert(Text("Unsaved changes"), isPresented: $discard) {
            ShoppingAlertActions(
                primaryTitle: Text("Discard changes"), primaryRole: .destructive,
                secondaryTitle: Text("Keep editing")
            ) {
                viewModel.closeItemEdit()
            } cancel: {
                resumeEditing = true
            }
        } message: { EmptyView() }
        .modifier(ShoppingNoticeModifier(
            notice: viewModel.alertNotice,
            isEnabled: viewModel.isItemEditorPresented && !discard && viewModel.pendingOperation == nil,
            dismiss: viewModel.dismissPresentedNotice
        ))
    }

    private func close() {
        guard !saving, !viewModel.isBusy else { return }
        if viewModel.editHasChanges && viewModel.pendingOperation == nil {
            resumeEditing = false
            previousFocus = focused ?? lastEdited
            previousSelection = previousFocus.flatMap { selections[$0] }
            focused = nil
            spokenField = nil
            requestedField = nil
            discard = true
        } else {
            viewModel.closeItemEdit()
        }
    }

    private var header: some View {
        HStack(spacing: 4) {
            Button("Close", systemImage: "xmark", action: close)
                .buttonStyle(ShoppingIconButtonStyle())
                .disabled(saving || viewModel.isBusy)
                .accessibilityIdentifier("edit.close")
            Text("Edit product").shoppingHeading().frame(maxWidth: .infinity)
                .accessibilityAddTraits(.isHeader)
                .accessibilityFocused($heading)
            if focused != nil && size.isAccessibilitySize {
                Button("Hide keyboard", systemImage: "keyboard.chevron.compact.down") { focused = nil }
                    .buttonStyle(ShoppingIconButtonStyle())
            }
            Button {
                guard viewModel.canSaveItemEdit, !saving else { return }
                focused = nil
                saving = true
                Task {
                    await viewModel.saveItemEdit()
                    saving = false
                }
            } label: {
                Group {
                    if saving { ProgressView().tint(.onPrimary) }
                    else { Image(systemName: "checkmark").shoppingSymbol().accessibilityHidden(true) }
                }
                .frame(width: 44, height: 44)
                .foregroundStyle(.onPrimary)
                .background(viewModel.canSaveItemEdit || saving ? Color.appPrimary : .textSecondary, in: Circle())
            }
            .accessibilityLabel("Save")
            .accessibilityRemoveTraits(.isSelected)
            .accessibilityIdentifier("edit.save")
            .disabled(!viewModel.canSaveItemEdit || saving)
        }
        .labelStyle(.iconOnly)
        .dynamicTypeSize(...DynamicTypeSize.accessibility1)
        .padding(.top, 16)
    }

    private func field(_ key: DraftField, title: LocalizedStringKey, value: Binding<String>) -> some View {
        VStack(alignment: .leading, spacing: 4) {
            let stacked = size.isAccessibilitySize
            let layout = stacked ? AnyLayout(VStackLayout(alignment: .leading, spacing: 0))
                : AnyLayout(HStackLayout(spacing: 8))
            layout {
                Text(title).font(.subheadline).foregroundStyle(.textSecondary).accessibilityHidden(true)
                TextField(title, text: value, selection: $selections[key], prompt: key == .quantity ? Text("Optional") : Text(""),
                          axis: stacked ? .vertical : .horizontal)
                    .multilineTextAlignment(stacked ? .leading : .trailing)
                    .focused($focused, equals: key)
                    // Keep the VoiceOver outline clear of the insertion point at either edge.
                    .padding(.horizontal, key == .store ? 0 : 6)
                    .contentShape(key == .store ? [] : .accessibility, Rectangle())
                    .accessibilityLabel(Text(title))
                    .accessibilityFocused($spokenField, equals: key)
                    .submitLabel(key == .name ? .next : .done)
                    .onSubmit { focused = key == .name ? .quantity : nil }
                    .frame(minHeight: 44)
                    .onChange(of: value.wrappedValue) { old, new in
                        lastEdited = key
                        touched.insert(key)
                        if stacked && new == old + "\n" {
                            value.wrappedValue = old
                            focused = key == .name ? .quantity : nil
                        }
                    }
                    .accessibilityIdentifier(key == .name ? "edit.name" : key == .quantity ? "edit.quantity" : "edit.store")
            }
            if let error = viewModel.editFieldError(key, required: touched.contains(key)) {
                Text(error).font(.footnote).foregroundStyle(.danger).padding(.bottom, 8)
            }
        }
    }

    @ViewBuilder private var destination: some View {
        if let id = viewModel.editStoreID {
            Menu {
                ForEach(viewModel.stores) { store in
                    Button { viewModel.editStoreID = store.id } label: {
                        if id == store.id { Label(store.name, systemImage: "checkmark") }
                        else { Text(verbatim: store.name) }
                    }
                }
                Divider()
                Button("New store", systemImage: "plus") {
                    viewModel.editNewStore = ""
                    touched.remove(.store)
                    viewModel.editStoreID = nil
                    Task { await viewModel.verifyEditStores() }
                }
            } label: {
                let name = viewModel.stores.first { $0.id == id }?.name ?? String(localized: "Choose store")
                ViewThatFits(in: .horizontal) {
                    HStack {
                        Text("Store").font(.subheadline).foregroundStyle(.textSecondary)
                        Spacer(minLength: 8)
                        Text(verbatim: name).fixedSize()
                        Image(systemName: "chevron.down")
                    }
                    VStack(alignment: .leading) {
                        Label("Store", systemImage: "chevron.down").font(.subheadline).foregroundStyle(.textSecondary)
                        Text(verbatim: name).multilineTextAlignment(.leading)
                    }.frame(maxWidth: .infinity, alignment: .leading)
                }.frame(minHeight: 44)
            }
            .accessibilityRemoveTraits(.isButton)
            .accessibilityLabel("Store")
            .accessibilityValue(Text(verbatim: viewModel.stores.first { $0.id == id }?.name ?? ""))
            .accessibilityIdentifier("edit.menu")
        } else {
            HStack {
                field(.store, title: "New store", value: $viewModel.editNewStore)
                    .onAppear {
                        focused = .store
                        requestedField = .store
                    }
                Button("Choose existing store", systemImage: "xmark.circle.fill") {
                    focused = nil
                    viewModel.editStoreID = previousStore ?? viewModel.editingItem?.storeId
                }
                .labelStyle(.iconOnly).buttonStyle(ShoppingIconButtonStyle())
            }
            if let match = viewModel.editMatch {
                Text("Using \(match.name)").font(.subheadline).foregroundStyle(.textSecondary)
            }
        }
    }
}


#Preview("Edit pending product", traits: .sharedShopping) {
    @Previewable @Environment(SharedShoppingViewModel.self) var viewModel
    SharedItemEditorView(viewModel: viewModel)
        .task {
            if let item = viewModel.items.first {
                viewModel.beginEditingItem(item)
            }
        }
}

#Preview("Length limits", traits: .sharedShopping) {
    @Previewable @Environment(SharedShoppingViewModel.self) var viewModel
    SharedItemEditorView(viewModel: viewModel)
        .task {
            if let item = viewModel.items.first {
                viewModel.beginEditingItem(item)
                viewModel.editName = "Wholemeal hamburger buns with sesame seeds for the weekend barbecue"
                viewModel.editStoreID = nil
                viewModel.editNewStore = "The supermarket near the station in the city centre"
            }
        }
}

#Preview("Editor · Hoja", traits: .sharedShopping(.group)) {
    @Previewable @Environment(SharedShoppingViewModel.self) var model
    SharedRootView(viewModel: model)
        .task {
            if let item = model.items.first {
                model.beginEditingItem(item)
                model.editQuantity = "3 briks"
            }
        }
}

#Preview("Editor · AX5", traits: .sharedShopping(.group)) {
    @Previewable @Environment(SharedShoppingViewModel.self) var model
    Color.canvas
        .sheet(isPresented: .constant(true)) {
            SharedItemEditorView(viewModel: model)
                .environment(\.dynamicTypeSize, .accessibility5)
                .preferredColorScheme(.dark)
        }
        .task {
            if let item = model.items.first {
                model.beginEditingItem(item)
                model.editQuantity = "3 briks"
            }
        }
}
