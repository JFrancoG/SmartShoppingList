import SwiftUI

struct SharedSettingsView: View {
    @Environment(\.dismiss) private var dismiss
    @Environment(\.dynamicTypeSize) private var size
    @Bindable var viewModel: SharedShoppingViewModel
    var canPresentNotice = true
    @State private var longRefresh = false

    private var briefRefresh: Bool {
        viewModel.refreshingList && !longRefresh && viewModel.readFailure == nil
    }
    private enum Destination: Hashable { case account }

    private var invitationsRow: some View {
        VStack(alignment: .leading, spacing: 4) {
            Button {
                let user = viewModel.session?.user.id
                let group = viewModel.group?.id
                Task {
                    await viewModel.waitForSettingsRefresh()
                    guard viewModel.session?.user.id == user, viewModel.group?.id == group else { return }
                    await viewModel.openInvitations()
                }
            } label: {
                HStack {
                    row("Invitations", "person.badge.plus")
                    Spacer(minLength: 0)
                    Image(systemName: "chevron.forward")
                        .font(.subheadline.weight(.bold))
                        .foregroundStyle(.tertiary)
                        .padding(.trailing, 2)
                        .accessibilityHidden(true)
                }
                .frame(minHeight: ShoppingGeometry.settingsHeight)
                .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            .disabled(viewModel.pendingOperation != nil ||
                      (!briefRefresh && (!viewModel.canManageInvitations || !viewModel.canMutate)))
            if viewModel.pendingAddition != nil {
                Text("Resolve the pending submission in Home before inviting anyone.")
                    .font(.footnote)
                    .foregroundStyle(.textPrimary)
                    .fixedSize(horizontal: false, vertical: true)
                    .padding(.leading, size.isAccessibilitySize ? 0 : 36)
            }
        }
        .padding(.bottom, viewModel.pendingAddition == nil ? 0 : 12)
        .listRowInsets(.vertical, 0)
        .alignmentGuide(.listRowSeparatorLeading) { _ in 36 }
    }

    var body: some View {
        NavigationStack {
            Form {
                if viewModel.accountDeletion.pending != nil || viewModel.accountDeletion.storageFailed {
                    SharedAccountDeletionSection(viewModel: viewModel)
                }
                SharedOperationSection(viewModel: viewModel)
                SharedPendingInvitationSection(viewModel: viewModel)
                if let session = viewModel.session, !viewModel.accountDeletion.blocksAccountUse,
                   !viewModel.requiresDeletedAccountCleanup {
                    Section {
                        NavigationLink(value: Destination.account) {
                            ShoppingAccountLabel(name: session.user.displayName).padding(.vertical, 8)
                        }
                        .accessibilityIdentifier("settings.account")
                    }.listRowBackground(Color.surface)
                    if let group = viewModel.group {
                        Section {
                            Text(verbatim: group.name).font(.headline).accessibilityAddTraits(.isHeader)
                                .listRowSeparator(.hidden)
                            NavigationLink {
                                SharedGroupManagementView(viewModel: viewModel)
                            } label: {
                                TimelineView(.periodic(from: .now, by: 15)) { context in
                                    row("Members", "person.2", pending: viewModel.awaitingTransfer(at: context.date))
                                }
                            }.accessibilityIdentifier("settings.members")
                            if viewModel.showsInvitationRow {
                                invitationsRow
                            }
                            NavigationLink {
                                SharedStoreManagementView(viewModel: viewModel)
                            } label: { row("Stores", "storefront") }
                        }.listRowBackground(Color.surface)
                    }
                } else {
                    SharedAccountSection(viewModel: viewModel)
                }
                Section {
                    if viewModel.session != nil && !viewModel.accountDeletion.blocksAccountUse {
                        if viewModel.showsMyGroups {
                            NavigationLink {
                                ShoppingGroupsView(model: viewModel)
                            } label: { row("My groups", "person.3") }
                            .accessibilityIdentifier("settings.groups")
                        }
                        NavigationLink {
                            SharedPremiumView(viewModel: viewModel)
                        } label: {
                            VStack(alignment: .leading, spacing: 4) {
                                row("Premium", "checkmark.seal")
                                ForEach(viewModel.premiumIssues, id: \.self) { issue in
                                    Text(issue.title).font(.subheadline).foregroundStyle(issue.color)
                                        .padding(.leading, 36)
                                }
                            }.accessibilityElement(children: .combine)
                        }
                        .accessibilityIdentifier("settings.premium")
                    }
                    NavigationLink {
                        ShoppingInformation()
                    } label: { row("Information and privacy", "info.circle") }
                    .accessibilityIdentifier("settings.information")
                }.listRowBackground(Color.surface)
            }
            .modifier(ShoppingFormStyle())
            .environment(\.defaultMinListRowHeight, ShoppingGeometry.settingsHeight)
            .navigationDestination(for: Destination.self) { _ in
                ShoppingAccount(model: viewModel)
            }
            .navigationDestination(for: SharedAccountDeletionDestination.self) { _ in
                SharedAccountDeletionView(viewModel: viewModel)
            }
            .navigationTitle("Settings")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .topBarLeading) {
                    Button("Close", systemImage: "xmark") {
                        Task {
                            await viewModel.waitForSettingsRefresh()
                            if viewModel.canDismissSettings { dismiss() }
                        }
                    }
                        .labelStyle(.iconOnly)
                        .accessibilityIdentifier("settings.close")
                        .disabled(!briefRefresh && !viewModel.canDismissSettings)
                }
                ToolbarItem(placement: .principal) {
                    Text("Settings").font(.headline).accessibilityAddTraits(.isHeader)
                        .accessibilityAction(named: "Refresh settings") {
                            if viewModel.canRefresh { Task { await viewModel.refresh() } }
                        }
                }
            }
            .refreshable {
                await viewModel.refresh()
            }
            .sheet(isPresented: $viewModel.isInvitationsPresented, onDismiss: {
                viewModel.invitationsPresentationDidDismiss()
            }) {
                SharedInvitationsView(viewModel: viewModel)
            }
            .onChange(of: viewModel.session?.user.id) { _, _ in
                viewModel.isInvitationsPresented = false
            }
            .onChange(of: viewModel.group?.id) { _, _ in
                viewModel.isInvitationsPresented = false
            }
        }
        .interactiveDismissDisabled(!viewModel.canDismissSettings)
        .task(id: viewModel.refreshingList) {
            longRefresh = false
            guard viewModel.refreshingList else { return }
            do { try await Task.sleep(for: .milliseconds(300)) } catch { return }
            longRefresh = true
        }
        .onChange(of: viewModel.accountDeletion.accessibilityMessage) { _, message in
            guard viewModel.accountDeletion.pending != nil else { return }
            AccessibilityNotification.Announcement(message).post()
        }
        .modifier(ShoppingNoticeModifier(
            notice: viewModel.alertNotice,
            isEnabled: canPresentNotice && viewModel.canPresentRootNotice,
            dismiss: viewModel.dismissPresentedNotice
        ))
    }
}

#Preview("Settings", traits: .sharedShopping) {
    @Previewable @Environment(SharedShoppingViewModel.self) var viewModel
    SharedSettingsView(viewModel: viewModel)
}

#Preview("Settings - sign in", traits: .sharedShopping(.signedOut)) {
    @Previewable @Environment(SharedShoppingViewModel.self) var viewModel
    SharedSettingsView(viewModel: viewModel)
}

#if DEBUG
#Preview("Settings - deletion pending", traits: .sharedShopping(.deletionPending)) {
    @Previewable @Environment(SharedShoppingViewModel.self) var viewModel
    SharedSettingsView(viewModel: viewModel)
        .environment(\.locale, Locale(identifier: "es"))
}
#endif

#Preview("Settings - invitation and accessibility text", traits: .sharedShopping(.invitation)) {
    @Previewable @Environment(SharedShoppingViewModel.self) var viewModel
    SharedSettingsView(viewModel: viewModel)
        .environment(\.dynamicTypeSize, .accessibility5)
}

private extension SharedSettingsView {
    var pendingLabel: some View {
        Text("Pending transfer").font(.subheadline).foregroundStyle(.appPrimary)
            .fixedSize(horizontal: false, vertical: true)
    }

    func row(_ title: LocalizedStringKey, _ icon: String, pending: Bool = false) -> some View {
        HStack(spacing: 12) {
            Image(systemName: icon).shoppingSettingsIcon()
            if pending && size.isAccessibilitySize {
                VStack(alignment: .leading, spacing: 4) {
                    Text(title)
                    pendingLabel
                }.fixedSize(horizontal: false, vertical: true)
            } else {
                Text(title)
                if pending {
                    Spacer()
                    pendingLabel
                }
            }
        }.accessibilityElement(children: .combine)
    }
}
