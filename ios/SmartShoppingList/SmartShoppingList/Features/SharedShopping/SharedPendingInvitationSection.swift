import SwiftUI

struct SharedPendingInvitationSection: View {
    let viewModel: SharedShoppingViewModel
    @Environment(\.dynamicTypeSize) private var size
    @State private var accepting = false

    var body: some View {
        if viewModel.pendingInvitation != nil && !viewModel.accountDeletion.blocksAccountUse {
            Section {
                VStack(spacing: 16) {
                    if !size.isAccessibilitySize && viewModel.groups.isEmpty {
                        Image("SmartListMark").resizable().frame(width: 64, height: 64)
                            .clipShape(RoundedRectangle(cornerRadius: 16)).accessibilityHidden(true)
                    }
                    Text("Group invitation").font(.headline)
                    if let invitation = viewModel.invitationPreview, viewModel.session != nil {
                        Text(verbatim: invitation.group.name).font(.title2.bold())
                        Text("Expires on \(invitation.expiresAt, format: .dateTime.day().month().year().hour().minute())")
                            .font(.subheadline).foregroundStyle(.textSecondary)
                        if invitation.alreadyAccepted {
                            Text("You have already accepted this invitation.")
                        } else if !viewModel.canAcceptInvitation, let reason = viewModel.groupAccessMessage {
                            Text(reason)
                        } else if viewModel.group?.id != invitation.group.id, let group = viewModel.group {
                            if !viewModel.purchaseSelection.isEmpty && hasDraft {
                                Text("Your selection and draft stay in \(group.name).")
                            } else if hasDraft {
                                Text("Your draft stays in \(group.name).")
                            } else if !viewModel.purchaseSelection.isEmpty {
                                Text("Your selection stays in \(group.name).")
                            }
                        }
                        ShoppingSheetActions {
                            discard
                        } primary: {
                            ShoppingProgressButton(title: invitation.alreadyAccepted ? "Open" : "Accept", busy: accepting) {
                                accepting = true
                                Task {
                                    await viewModel.acceptInvitation()
                                    accepting = false
                                }
                            }.disabled(!viewModel.canAcceptInvitation)
                        }
                    } else if viewModel.session == nil {
                        Text("Sign in to view the invitation.").foregroundStyle(.textSecondary)
                        discard
                    } else if viewModel.invitationPreviewState == .loading {
                        ProgressView("Checking invitation…")
                    } else {
                        ShoppingSheetActions {
                            discard
                        } primary: {
                            ShoppingProgressButton(title: "Retry", busy: viewModel.isBusy) {
                                Task { await viewModel.refresh() }
                            }.disabled(!viewModel.canRefresh)
                        }
                    }
                }
                .frame(maxWidth: .infinity)
                .multilineTextAlignment(.center)
                .padding(.vertical, 12)
            }.listRowBackground(Color.surface)
        }
    }

    private var hasDraft: Bool {
        !viewModel.draft.items.isEmpty || !viewModel.draft.text.isEmpty || !viewModel.draft.overflow.isEmpty
    }

    private var discard: some View {
        ShoppingProgressButton(title: "Discard", outlined: true) {
            Task { await viewModel.discardInvitation() }
        }.disabled(viewModel.isBusy).accessibilityLabel("Discard invitation")
    }
}
#Preview("Pending invitation", traits: .sharedShopping(.invitation)) {
    @Previewable @Environment(SharedShoppingViewModel.self) var viewModel
    Form {
        SharedPendingInvitationSection(viewModel: viewModel)
    }
    .modifier(ShoppingFormStyle())
}

#Preview("Pending invitation - accessibility text", traits: .sharedShopping(.invitation)) {
    @Previewable @Environment(SharedShoppingViewModel.self) var viewModel
    Form {
        SharedPendingInvitationSection(viewModel: viewModel)
    }
    .modifier(ShoppingFormStyle())
    .environment(\.dynamicTypeSize, .accessibility5)
}
