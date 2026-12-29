import SwiftUI

struct SharedGroupSelector: View {
    let viewModel: SharedShoppingViewModel

    var body: some View {
        if !viewModel.groups.isEmpty {
            Section {
                ForEach(viewModel.groups) { group in
                    let selected = group.id == viewModel.group?.id
                    Button {
                        Task { await viewModel.selectGroup(id: group.id) }
                    } label: {
                        HStack {
                            VStack(alignment: .leading) {
                                Text(viewModel.groupConfirmationName(group)).foregroundStyle(.textPrimary)
                                if group.capabilities?.canUseShopping == false {
                                    Text("View only").font(.subheadline).foregroundStyle(.textSecondary)
                                }
                            }.fixedSize(horizontal: false, vertical: true)
                            Spacer()
                            if selected { Image(systemName: "checkmark").accessibilityHidden(true) }
                        }.frame(minHeight: 44).contentShape(Rectangle())
                    }
                    .disabled(!viewModel.canSelectGroup)
                    .accessibilityAddTraits(selected ? .isSelected : [])
                }
            } header: {
                if let maximum = viewModel.session?.user.accountCapabilities?.limits.groupsPerAccount.maximum {
                    Text("Groups · \(viewModel.groups.count)/\(maximum)")
                }
            } footer: {
                if viewModel.pendingOperation != nil {
                    Text("Resolve the saved submission before changing groups. It keeps its original destination.")
                }
            }.listRowBackground(Color.surface)
        }
    }
}

struct ShoppingGroupsView: View {
    let model: SharedShoppingViewModel
    @State private var creating = false
    @State private var recovering: DraftSource?
    @State private var removing: DraftSource?

    var body: some View {
        Form {
            SharedOperationSection(viewModel: model)
            SharedGroupSelector(viewModel: model)
            if model.canCreateGroup {
                Button("Create group", systemImage: "plus") { creating = true }
                    .listRowBackground(Color.surface)
            }
            if model.groups.count > 1 {
                NavigationLink("Free group") { SharedFreeGroupView(viewModel: model) }
                    .listRowBackground(Color.surface)
            }
            if !model.savedDraftSources.isEmpty {
                Section("Recover draft") {
                    ForEach(model.savedDraftSources) { source in
                        Button {
                            recovering = source
                        } label: {
                            HStack {
                                Text(verbatim: source.displayName)
                                Spacer()
                                Text(source.count, format: .number)
                            }.frame(minHeight: 44)
                        }
                        .swipeActions(allowsFullSwipe: false) {
                            Button("Discard draft", systemImage: "trash", role: .destructive) {
                                removing = source
                            }.labelStyle(.iconOnly)
                        }
                        .accessibilityAction(named: "Discard draft") { removing = source }
                        .disabled(!model.canSelectGroup)
                    }
                }.listRowBackground(Color.surface)
            }
            if let message = model.draft.notice { Text(message).foregroundStyle(.warning) }
        }
        .modifier(ShoppingFormStyle())
        .navigationTitle("My groups").navigationBarTitleDisplayMode(.inline)
        .refreshable { await model.refresh(); await model.draft.findDrafts() }
        .sheet(isPresented: $creating) { ShoppingCreateGroupSheet(model: model) }
        .sheet(item: $recovering) { source in DraftDestination(model: model, source: source) }
        .alert("Discard this draft?", isPresented: Binding(
            get: { removing != nil }, set: { if !$0 { removing = nil } }
        ), presenting: removing) { source in
            Button("Discard", role: .destructive) {
                guard model.canSelectGroup, model.savedDraftSources.contains(where: { $0.id == source.id }) else { return }
                Task { await model.draft.discardSavedDraft(source.id) }
            }
            Button("Cancel", role: .cancel) {}
        } message: { source in Text(verbatim: source.displayName) }
    }
}

private extension DraftSource {
    var displayName: String {
        if let label { return label }
        if id == .device { return String(localized: "On this device") }
        return id.group == nil ? String(localized: "Without a group") : String(localized: "Other group")
    }
}

private struct DraftDestination: View {
    let model: SharedShoppingViewModel
    let source: DraftSource
    @Environment(\.dismiss) private var dismiss
    @State private var moving = false

    var body: some View {
        ShoppingSheet(title: "Recover draft") {
            VStack(alignment: .leading, spacing: 16) {
                Text(verbatim: source.displayName).font(.headline)
                if model.groups.isEmpty {
                    Text("Create a group or accept an invitation first.")
                } else {
                    Picker("Active group", selection: Binding(
                        get: { model.group?.id },
                        set: { id in
                            if let id { Task { await model.selectGroup(id: id) } }
                        }
                    )) {
                        if model.group == nil { Text("Select a group").tag(Optional<UUID>.none) }
                        ForEach(model.groups) { group in
                            Text(model.groupConfirmationName(group)).tag(Optional(group.id))
                        }
                    }.disabled(!model.canSelectGroup || moving)
                    if let group = model.group {
                        let total = source.count + model.draft.items.count + model.draft.overflow.count
                        Text("Draft in \(model.groupConfirmationName(group)) · \(total)").bold()
                        Text("Nothing will be sent.").foregroundStyle(.textSecondary)
                        ShoppingProgressButton(title: "Move draft", busy: moving) {
                            moving = true
                            Task {
                                defer { moving = false }
                                guard model.group?.id == group.id, model.canSelectGroup,
                                      model.recoverableDrafts.contains(where: { $0.id == source.id }) else { return }
                                await model.draft.retryStorage(importing: source.id)
                                if !model.savedDraftSources.contains(where: { $0.id == source.id }) {
                                    model.acknowledgeLostGroup()
                                    dismiss()
                                }
                            }
                        }.disabled(!model.canSelectGroup || model.draft.storageBlocked)
                    }
                    if let error = model.draft.persistenceNotice ?? model.draft.notice {
                        Text(error).foregroundStyle(.warning)
                    }
                }
            }
        }.interactiveDismissDisabled(moving)
    }
}
#Preview("Groups · ES", traits: .sharedShopping(.multipleGroups)) {
    @Previewable @Environment(SharedShoppingViewModel.self) var viewModel
    NavigationStack {
        Form {
            SharedGroupSelector(viewModel: viewModel)
        }
    }
    .environment(\.locale, Locale(identifier: "es"))
}

#Preview("Groups · EN AX5", traits: .sharedShopping(.multipleGroups)) {
    @Previewable @Environment(SharedShoppingViewModel.self) var viewModel
    NavigationStack {
        Form {
            SharedGroupSelector(viewModel: viewModel)
        }
    }
    .environment(\.locale, Locale(identifier: "en"))
    .environment(\.dynamicTypeSize, .accessibility5)
}
