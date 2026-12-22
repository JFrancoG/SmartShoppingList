import SwiftUI

struct SharedGroupTransferSection: View {
    let viewModel: SharedShoppingViewModel
    let transfer: SharedGroupTransfer
    @State private var resolving: SharedGroupTransferAction?
    @State private var reviewing = false

    private func resolve(_ action: SharedGroupTransferAction) {
        guard resolving == nil else { return }
        resolving = action
        Task {
            defer { resolving = nil }
            guard viewModel.administration?.pendingTransfer?.id == transfer.id, transfer.expiresAt > .now else { return }
            await viewModel.resolveGroupTransfer(action)
            reviewing = false
        }
    }

    var body: some View {
        Section("Pending transfer") {
            TimelineView(.periodic(from: .now, by: 1)) { context in
                if transfer.expiresAt <= context.date {
                    Text("Expired").foregroundStyle(.textSecondary)
                } else if viewModel.administration?.capabilities.canAcceptTransfer == true {
                    ShoppingProgressButton(title: "Review proposal") { reviewing = true }
                        .accessibilityIdentifier("members.proposal")
                } else {
                    VStack(alignment: .leading, spacing: 12) {
                        identity(transfer.recipientUserId)
                        expiry
                        if viewModel.administration?.capabilities.canWithdrawTransfer == true {
                            Button("Withdraw proposal", role: .destructive) { resolve(.withdraw) }
                                .disabled(!viewModel.canMutate)
                        }
                    }
                }
            }
        }
        .listRowBackground(Color.surface)
        .sheet(isPresented: $reviewing) {
            ShoppingSheet(title: "Review proposal") {
                VStack(alignment: .leading, spacing: 16) {
                    if let group = viewModel.group { Text(verbatim: group.name).font(.headline) }
                    Text("Proposed by").font(.subheadline).foregroundStyle(.textSecondary)
                    identity(transfer.proposerUserId)
                    Text("Accepting makes you responsible for invitations and group administration. The previous administrator stays as a member.")
                    Text("Group capacity follows the new administrator’s plan. Existing data is kept; if a limit is exceeded, only additions that increase usage are blocked.")
                    expiry
                    TimelineView(.periodic(from: .now, by: 1)) { context in
                        if context.date < transfer.expiresAt && viewModel.administration?.pendingTransfer?.id == transfer.id {
                            ShoppingSheetActions {
                                ShoppingProgressButton(title: "Decline", busy: resolving == .reject, outlined: true) {
                                    resolve(.reject)
                                }.disabled(!viewModel.canMutate || viewModel.administration?.capabilities.canRejectTransfer != true)
                            } primary: {
                                ShoppingProgressButton(title: "Accept", busy: resolving == .accept) {
                                    resolve(.accept)
                                }.disabled(!viewModel.canMutate || viewModel.administration?.capabilities.canAcceptTransfer != true)
                            }
                        } else { Text("Expired") }
                    }
                }
            }.interactiveDismissDisabled(resolving != nil)
        }
    }

    private var expiry: some View {
        Text("Expires on \(transfer.expiresAt, format: .dateTime.day().month().year().hour().minute())")
            .font(.subheadline).foregroundStyle(.textSecondary)
    }

    @ViewBuilder private func identity(_ id: UUID) -> some View {
        if let member = viewModel.groupMember(id: id) {
            SharedGroupMemberLabel(
                member: member, isCurrentUser: id == viewModel.session?.user.id,
                isAdministrator: id == viewModel.group?.administratorUserId,
                identifier: viewModel.memberIdentifier(member)
            )
        } else {
            Text("Member ID: \(id.uuidString.lowercased())")
        }
    }
}
#Preview("Transfer · ES", traits: .sharedShopping(.groupTransferRecipient)) {
    @Previewable @Environment(SharedShoppingViewModel.self) var viewModel
    Form {
        if let transfer = viewModel.administration?.pendingTransfer {
            SharedGroupTransferSection(viewModel: viewModel, transfer: transfer)
        }
    }
    .environment(\.locale, Locale(identifier: "es"))
    .environment(\.dynamicTypeSize, .accessibility5)
}

#Preview("Transfer · EN", traits: .sharedShopping(.groupTransferRecipient)) {
    @Previewable @Environment(SharedShoppingViewModel.self) var viewModel
    Form {
        if let transfer = viewModel.administration?.pendingTransfer {
            SharedGroupTransferSection(viewModel: viewModel, transfer: transfer)
        }
    }
    .environment(\.locale, Locale(identifier: "en"))
    .environment(\.dynamicTypeSize, .large)
}
