import SwiftUI

#Preview("Offline · ES", traits: .sharedShopping(.offline)) {
    @Previewable @Environment(SharedShoppingViewModel.self) var shared
    AddItemsView(viewModel: shared.draft, shared: shared)
        .environment(\.locale, Locale(identifier: "es"))
}

struct AddItemsView: View {
    @Environment(\.shoppingWindowID) private var windowID

    private var ownsEditor: Bool {
        guard let shared, let windowID else { return true }
        return shared.windows.presenter == windowID
    }

    private func setDraftVisible(_ visible: Bool) {
        if let shared, let windowID {
            shared.setDraftVisible(visible && shared.windows.settingsOwner != windowID, in: windowID)
        } else {
            viewModel.setActive(visible)
        }
    }

    private func focusWindow() {
        guard let shared, let windowID else { return }
        shared.windows.focus(windowID, locked: shared.hasSharedSheet)
    }

    @Environment(\.scenePhase) private var scenePhase
    @AccessibilityFocusState private var focusedControl: DraftItemAccessibilityTarget?
    @State private var editorOriginID: UUID?
    @Bindable var viewModel: ShoppingDraftViewModel
    var shared: SharedShoppingViewModel? = nil
    var onOpenSettings: () -> Void = {}

    private var showsDraftReview: Bool {
        !viewModel.items.isEmpty && (viewModel.showsDraftReview || shared?.group == nil)
    }

    var body: some View {
        NavigationStack {
            ScrollViewReader { scrollProxy in
                Form {
                    if let shared {
                        SharedOperationSection(viewModel: shared)
                        SharedGroupSelector(viewModel: shared)
                    }

                    if viewModel.availability == .available || viewModel.activity != .idle {
                        DraftInputSection(viewModel: viewModel)
                            .disabled(shared?.draftIsLocked == true)
                    }

                    if viewModel.showsManualEntry {
                        Section {
                            ShoppingControlGroup {
                                if viewModel.availability != .available {
                                    Text("What would you like to add?")
                                        .accessibilityAddTraits(.isHeader)
                                        .font(.title2.weight(.semibold))
                                        .foregroundStyle(.textPrimary)
                                        .textCase(nil)
                                        .multilineTextAlignment(.center)
                                        .frame(maxWidth: .infinity)
                                        .padding(.bottom, 8)
                                }
                                Button("Add manually", systemImage: "plus") {
                                    editorOriginID = nil
                                    focusedControl = nil
                                    focusWindow()
                                    viewModel.beginAddingItem()
                                }
                                .buttonStyle(ShoppingActionButtonStyle())
                                .disabled(!viewModel.canAddItem)
                            }
                        } footer: {
                            if viewModel.availability != .available, viewModel.activity == .idle {
                                Label {
                                    Text(viewModel.availabilityMessage)
                                } icon: {
                                    Image(systemName: "info.circle")
                                        .accessibilityHidden(true)
                                }
                                .foregroundStyle(.textSecondary)
                                .fixedSize(horizontal: false, vertical: true)
                            }
                        }
                        .listRowBackground(Color.clear)
                        .listRowSeparator(.hidden)
                        .disabled(shared?.draftIsLocked == true)
                    }

                    if showsDraftReview {
                        Section {
                            ForEach(viewModel.items) { item in
                                DraftItemRow(item: item, accessibilityFocus: $focusedControl) {
                                    editorOriginID = item.id
                                    focusedControl = nil
                                    focusWindow()
                                    viewModel.beginEditingItem(item)
                                } onRemove: {
                                    viewModel.removeItem(id: item.id)
                                }
                            }
                        } header: {
                            Text("Products · \(viewModel.items.count)")
                        } footer: {
                            Text("Check the products and stores, then add them to your group. New store names create new stores.")
                        }
                        .listRowBackground(Color.surface)
                        .disabled(shared?.draftIsLocked == true)

                        if let shared, shared.group != nil {
                            DraftStoreClarificationSection(viewModel: shared)
                            Section {
                                Button(
                                    "Add \(viewModel.items.count) products to \(shared.reviewedGroupName)",
                                    systemImage: "plus"
                                ) {
                                    Task {
                                        focusWindow()
                                        await shared.addDraftItems()
                                    }
                                }
                                .buttonStyle(ShoppingActionButtonStyle())
                                .disabled(!shared.canPerformShopping || viewModel.activity != .idle)
                            }
                            .listRowBackground(Color.clear)
                            .listRowSeparator(.hidden)
                        }
                    }

                    if let shared, shared.hasLoaded, shared.group == nil {
                        if shared.hasUnverifiedGroups, shared.readFailure == nil {
                            Section {
                                Text("Your groups haven’t been checked yet. Connect and refresh to see your shopping lists.")
                                    .foregroundStyle(.textSecondary)
                                    .fixedSize(horizontal: false, vertical: true)
                            }
                            .listRowBackground(Color.surface)
                        } else if shared.needsGroupSetup {
                            Section {
                                Button("Open Settings to join or create a group.", action: onOpenSettings)
                            } footer: {
                                Text("Your products are saved on this device until you have a group.")
                            }
                            .listRowBackground(Color.clear)
                            .listRowSeparator(.hidden)
                        }
                    }

                    if viewModel.availability != .available, viewModel.activity == .idle, !viewModel.text.isEmpty {
                        Section("Saved shopping text") {
                            TextField("Shopping text", text: $viewModel.text, axis: .vertical)
                                .lineLimit(2...)
                                .accessibilityLabel("Shopping text")
                                .disabled(shared?.draftIsLocked == true)
                        }
                        .listRowBackground(Color.surface)
                    }

                    if let notice = viewModel.persistenceNotice {
                        Section("Draft storage") {
                            Text(notice)
                        }
                        .listRowBackground(Color.surface)
                    }
                }
                .modifier(ShoppingFormStyle())
                .opacity(viewModel.hasLoaded ? 1 : 0)
                .accessibilityHidden(!viewModel.hasLoaded)
                .overlay {
                    if !viewModel.hasLoaded {
                        ProgressView("Restoring draft…")
                    }
                }
                .disabled(!viewModel.hasLoaded || viewModel.isReceivingIntent)
                .navigationTitle(shared?.group?.name ?? String(localized: "Add"))
                .navigationBarTitleDisplayMode(.inline)
                .toolbar {
                    ToolbarItem(placement: .topBarLeading) {
                        Button("Settings", systemImage: "gearshape", action: onOpenSettings)
                            .labelStyle(.iconOnly)
                    }
                }
                .sheet(isPresented: Binding(
                    get: { ownsEditor && viewModel.isEditorPresented },
                    set: { if ownsEditor { viewModel.isEditorPresented = $0 } }
                ), onDismiss: {
                    viewModel.editorPresentationDidDismiss()
                    restoreEditorFocus(using: scrollProxy)
                }) {
                    DraftItemEditor(viewModel: viewModel, shared: shared)
                }
                .task {
                    await viewModel.load()
                }
                .onChange(of: scenePhase, initial: true) { _, phase in
                    switch phase {
                    case .active:
                        setDraftVisible(true)
                    case .background:
                        setDraftVisible(false)
                    case .inactive:
                        break
                    @unknown default:
                        break
                    }
                }
                .onDisappear {
                    setDraftVisible(false)
                }
            }
        }
        .modifier(ShoppingNoticeModifier(
            notice: viewModel.presentedNotice,
            isEnabled: shared == nil && !viewModel.isEditorPresentationActive,
            dismiss: viewModel.dismissPresentedNotice
        ))
    }

    private func restoreEditorFocus(using scrollProxy: ScrollViewProxy) {
        let originID = editorOriginID
        editorOriginID = nil
        guard let originID, viewModel.items.contains(where: { $0.id == originID }) else { return }
        let target = DraftItemAccessibilityTarget.edit(originID)
        scrollProxy.scrollTo(target)
        focusedControl = target
    }
}

#Preview("Manual draft", traits: .shoppingDraft) {
    @Previewable @Environment(ShoppingDraftViewModel.self) var viewModel
    AddItemsView(viewModel: viewModel)
}

#Preview("Large text", traits: .shoppingDraft) {
    @Previewable @Environment(ShoppingDraftViewModel.self) var viewModel
    AddItemsView(viewModel: viewModel)
        .environment(\.dynamicTypeSize, .accessibility3)
}

#Preview("Empty draft", traits: .shoppingDraft(.empty)) {
    @Previewable @Environment(ShoppingDraftViewModel.self) var viewModel
    AddItemsView(viewModel: viewModel)
}

#Preview("Available model - no group", traits: .shoppingDraft(.availableModelEmpty)) {
    @Previewable @Environment(ShoppingDraftViewModel.self) var viewModel
    AddItemsView(viewModel: viewModel)
}

#Preview("Missing store", traits: .shoppingDraft(.missingStore)) {
    @Previewable @Environment(ShoppingDraftViewModel.self) var viewModel
    AddItemsView(viewModel: viewModel)
}

#Preview("Multiple groups · ES", traits: .sharedShopping(.multipleGroups)) {
    @Previewable @Environment(SharedShoppingViewModel.self) var shared
    AddItemsView(viewModel: shared.draft, shared: shared)
        .environment(\.locale, Locale(identifier: "es"))
}

#Preview("Multiple groups · EN XXXL", traits: .sharedShopping(.multipleGroups)) {
    @Previewable @Environment(SharedShoppingViewModel.self) var shared
    AddItemsView(viewModel: shared.draft, shared: shared)
        .environment(\.locale, Locale(identifier: "en"))
        .environment(\.dynamicTypeSize, .xxxLarge)
}

#Preview("Multiple groups · ES AX5", traits: .sharedShopping(.multipleGroups)) {
    @Previewable @Environment(SharedShoppingViewModel.self) var shared
    AddItemsView(viewModel: shared.draft, shared: shared)
        .environment(\.locale, Locale(identifier: "es"))
        .environment(\.dynamicTypeSize, .accessibility5)
}
