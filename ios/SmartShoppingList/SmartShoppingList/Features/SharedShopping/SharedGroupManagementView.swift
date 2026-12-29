import SwiftUI

struct SharedGroupManagementView: View {
    @Environment(\.dismiss) private var dismiss
    @State private var choosing = false
    @State private var beforeLeaving = false
    @State private var proposing = false
    @State private var confirmsDeparture = false
    @State private var confirmsClosure = false
    @Bindable var viewModel: SharedShoppingViewModel
    var refreshesOnAppear = true

    var body: some View {
        Form {
            SharedOperationSection(viewModel: viewModel)
            if viewModel.groupManagementState == .loading {
                ProgressView("Loading group management…")
            } else if viewModel.groupManagementState != .loaded {
                Section {
                    Text("Refresh to load the current members and administration.")
                        .foregroundStyle(.textSecondary)
                }
                .listRowBackground(Color.surface)
            }
            if viewModel.groupManagementState == .loaded, let administration = viewModel.administration {
                if administration.group.isPendingAdministration {
                    Section("Administration needed") {
                        Text("The previous administrator deleted their account. Assume administration to add products, stores or invitations.")
                        if viewModel.canUseShopping {
                            Text("You can still view the group and complete purchases.")
                        } else {
                            Text("You can still view the group. Your current plan does not allow purchases in this group.")
                        }
                        Button("Assume") {
                            Task {
                                await viewModel.claimGroupAdministration()
                            }
                        }
                        .buttonStyle(ShoppingActionButtonStyle())
                        .disabled(!viewModel.canMutate)
                        .accessibilityLabel("Assume administration")
                    }
                    .listRowBackground(Color.surface)
                }
                Section {
                    HStack {
                        Text(verbatim: administration.group.name).font(.headline)
                        Spacer()
                        Text(administration.memberCount, format: .number)
                            .accessibilityLabel("Members · \(administration.memberCount)")
                    }.accessibilityElement(children: .combine)
                    ForEach(viewModel.groupMembers) { member in
                        SharedGroupMemberLabel(
                            member: member,
                            isCurrentUser: member.id == viewModel.session?.user.id,
                            isAdministrator: member.id == administration.group.administratorUserId,
                            identifier: viewModel.memberIdentifier(member)
                        )
                    }
                }
                .listRowBackground(Color.surface)
                if let transfer = administration.pendingTransfer {
                    SharedGroupTransferSection(viewModel: viewModel, transfer: transfer)
                } else if administration.capabilities.canProposeTransfer {
                    Section {
                        Button("Transfer administration", systemImage: "arrow.left.arrow.right") {
                            beforeLeaving = false
                            choosing = true
                        }.disabled(!viewModel.canMutate)
                    }.listRowBackground(Color.surface)
                }
                Section {
                    if administration.capabilities.canLeave {
                        if administration.capabilities.requiresClosureConfirmation {
                            Button("Close group and leave", role: .destructive) {
                                confirmsClosure = true
                            }
                                .buttonStyle(ShoppingActionButtonStyle(widthFraction: 1))
                                .disabled(!viewModel.canMutate)
                        } else {
                            Button("Leave group", role: .destructive) {
                                confirmsDeparture = true
                            }
                                .buttonStyle(ShoppingActionButtonStyle(widthFraction: 1))
                                .disabled(!viewModel.canMutate)
                        }
                    } else if administration.capabilities.canProposeTransfer && administration.pendingTransfer == nil {
                        Button("Leave group", role: .destructive) {
                            beforeLeaving = true
                            choosing = true
                        }.disabled(!viewModel.canMutate)
                    } else {
                        Text("Transfer administration to another member before leaving the group.")
                            .foregroundStyle(.textSecondary)
                    }
                } footer: {
                    if viewModel.pendingAddition != nil {
                        Text("Resolve the pending submission in Home before leaving.")
                    } else if administration.group.isPendingAdministration && administration.memberCount == 1 {
                        Text("Leaving as the last member will delete this group and its history. Your local draft is kept.")
                    }
                }
                .listRowInsets(administration.capabilities.canLeave ? EdgeInsets() : nil)
                .listRowBackground(administration.capabilities.canLeave ? Color.clear : Color.surface)
                .listRowSeparator(.hidden)
            }
        }
        .modifier(ShoppingFormStyle())
        .navigationTitle("Members")
        .navigationBarTitleDisplayMode(.inline)
        .sheet(isPresented: $choosing, onDismiss: { viewModel.selectedSuccessorID = nil }) {
            ShoppingSheet(title: beforeLeaving ? "Before leaving" : "Transfer administration") {
                VStack(alignment: .leading, spacing: 16) {
                    if beforeLeaving {
                        Text("Transfer administration to another member before leaving the group.")
                    }
                    Text("The chosen member must accept within 7 days. You remain administrator until acceptance and then stay as a member.")
                    ForEach(viewModel.groupSuccessorCandidates) { member in
                        Button {
                            viewModel.selectedSuccessorID = member.id
                        } label: {
                            HStack {
                                SharedGroupMemberLabel(
                                    member: member, isCurrentUser: false, isAdministrator: false,
                                    identifier: viewModel.memberIdentifier(member)
                                )
                                Spacer()
                                if viewModel.selectedSuccessorID == member.id {
                                    Image(systemName: "checkmark").foregroundStyle(.appPrimary)
                                }
                            }.contentShape(Rectangle())
                        }
                        .buttonStyle(.plain)
                        .accessibilityAddTraits(viewModel.selectedSuccessorID == member.id ? .isSelected : [])
                        .disabled(proposing)
                    }
                    Text("Group capacity follows the new administrator’s plan. Existing data is kept; if a limit is exceeded, only additions that increase usage are blocked.")
                        .font(.subheadline).foregroundStyle(.textSecondary)
                    ShoppingProgressButton(title: "Propose transfer", busy: proposing) {
                        proposing = true
                        Task {
                            await viewModel.proposeGroupTransfer()
                            proposing = false
                            choosing = false
                        }
                    }.disabled(!viewModel.canProposeGroupTransfer)
                }
            }.interactiveDismissDisabled(proposing)
        }
        .task {
            guard refreshesOnAppear else { return }
            await viewModel.load()
            await viewModel.loadGroupManagement()
        }
        .onChange(of: viewModel.isBusy) { _, busy in
            if !busy && viewModel.groupManagementState == .notLoaded && viewModel.group != nil {
                Task { await viewModel.loadGroupManagement() }
            }
        }
        .refreshable {
            await viewModel.loadGroupManagement()
        }
        .onChange(of: viewModel.group?.id) { _, _ in
            dismiss()
        }
        .shoppingAlert(Text("Leave group?"), isPresented: $confirmsDeparture) {
            ShoppingAlertActions(primaryTitle: Text("Leave group"), primaryRole: .destructive) {
                Task {
                    await viewModel.leaveGroup(confirmClosure: false)
                }
            } cancel: {}
        } message: {
            Text("You will lose access to this group. You will need a new invitation to join again. Your draft is kept.")
        }
        .shoppingAlert(Text("Close group and leave?"), isPresented: $confirmsClosure) {
            ShoppingAlertActions(primaryTitle: Text("Close group and leave"), primaryRole: .destructive) {
                Task {
                    await viewModel.leaveGroup(confirmClosure: true)
                }
            } cancel: {}
        } message: {
            if viewModel.group?.isPendingAdministration == true {
                Text("You are the last member. This group and its history will be deleted permanently. Your local draft is kept.")
            } else {
                Text("You are the last member. The group will close and its invitations will stop working. Its history is preserved, but reopening is not available.")
            }
        }
    }
}

#Preview("Management · ES · Large", traits: .sharedShopping(.groupManagementOwner)) {
    @Previewable @Environment(SharedShoppingViewModel.self) var viewModel
    NavigationStack {
        SharedGroupManagementView(viewModel: viewModel, refreshesOnAppear: false)
    }
    .environment(\.locale, Locale(identifier: "es"))
    .environment(\.dynamicTypeSize, .large)
}

#Preview("Management · ES · XXXL", traits: .sharedShopping(.groupManagementOwner)) {
    @Previewable @Environment(SharedShoppingViewModel.self) var viewModel
    NavigationStack {
        SharedGroupManagementView(viewModel: viewModel, refreshesOnAppear: false)
    }
    .environment(\.locale, Locale(identifier: "es"))
    .environment(\.dynamicTypeSize, .xxxLarge)
}

#Preview("Management · ES · AX5", traits: .sharedShopping(.groupManagementOwner)) {
    @Previewable @Environment(SharedShoppingViewModel.self) var viewModel
    NavigationStack {
        SharedGroupManagementView(viewModel: viewModel, refreshesOnAppear: false)
    }
    .environment(\.locale, Locale(identifier: "es"))
    .environment(\.dynamicTypeSize, .accessibility5)
}

#Preview("Management · EN · Large", traits: .sharedShopping(.groupManagementOwner)) {
    @Previewable @Environment(SharedShoppingViewModel.self) var viewModel
    NavigationStack {
        SharedGroupManagementView(viewModel: viewModel, refreshesOnAppear: false)
    }
    .environment(\.locale, Locale(identifier: "en"))
    .environment(\.dynamicTypeSize, .large)
}

#Preview("Management · EN · XXXL", traits: .sharedShopping(.groupManagementOwner)) {
    @Previewable @Environment(SharedShoppingViewModel.self) var viewModel
    NavigationStack {
        SharedGroupManagementView(viewModel: viewModel, refreshesOnAppear: false)
    }
    .environment(\.locale, Locale(identifier: "en"))
    .environment(\.dynamicTypeSize, .xxxLarge)
}

#Preview("Management · EN · AX5", traits: .sharedShopping(.groupManagementOwner)) {
    @Previewable @Environment(SharedShoppingViewModel.self) var viewModel
    NavigationStack {
        SharedGroupManagementView(viewModel: viewModel, refreshesOnAppear: false)
    }
    .environment(\.locale, Locale(identifier: "en"))
    .environment(\.dynamicTypeSize, .accessibility5)
}

#Preview("Receive transfer · ES · AX5", traits: .sharedShopping(.groupTransferRecipient)) {
    @Previewable @Environment(SharedShoppingViewModel.self) var viewModel
    NavigationStack {
        SharedGroupManagementView(viewModel: viewModel, refreshesOnAppear: false)
    }
    .environment(\.locale, Locale(identifier: "es"))
    .environment(\.dynamicTypeSize, .accessibility5)
}

#Preview("Receive transfer · EN · AX5", traits: .sharedShopping(.groupTransferRecipient)) {
    @Previewable @Environment(SharedShoppingViewModel.self) var viewModel
    NavigationStack {
        SharedGroupManagementView(viewModel: viewModel, refreshesOnAppear: false)
    }
    .environment(\.locale, Locale(identifier: "en"))
    .environment(\.dynamicTypeSize, .accessibility5)
}


#Preview("Pending administration · ES · AX5", traits: .sharedShopping(.groupPendingAdministration)) {
    @Previewable @Environment(SharedShoppingViewModel.self) var viewModel
    NavigationStack {
        SharedGroupManagementView(viewModel: viewModel, refreshesOnAppear: false)
    }
    .environment(\.locale, Locale(identifier: "es"))
    .environment(\.dynamicTypeSize, .accessibility5)
}

#Preview("Pending administration · EN · Large", traits: .sharedShopping(.groupPendingAdministration)) {
    @Previewable @Environment(SharedShoppingViewModel.self) var viewModel
    NavigationStack {
        SharedGroupManagementView(viewModel: viewModel, refreshesOnAppear: false)
    }
    .environment(\.locale, Locale(identifier: "en"))
    .environment(\.dynamicTypeSize, .large)
}
