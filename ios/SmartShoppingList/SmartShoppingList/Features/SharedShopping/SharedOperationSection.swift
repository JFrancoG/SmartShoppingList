import SwiftUI

struct SharedOperationSection: View {
    let viewModel: SharedShoppingViewModel
    var onHome = false

    @State private var showingDelivery = false

    // A background refresh of an existing group must not insert a section above the account.
    private var showsLoading: Bool {
        viewModel.isBusy && (viewModel.group == nil || (!onHome && !viewModel.refreshingList))
    }

    var body: some View {
        if let plan = viewModel.delivery {
            Button {
                showingDelivery = true
            } label: {
                HStack {
                    Text(plan.needsApproval ? "Review submissions" : "Resume")
                    Spacer()
                    Text("\(plan.confirmed) of \(plan.total)")
                }.frame(minHeight: 44)
            }
            .sheet(isPresented: $showingDelivery) { DeliverySheet(model: viewModel) }
        } else if viewModel.pendingAddition == nil || viewModel.readFailure != nil, !(onHome && (viewModel.hasPendingPurchase || viewModel.hasListReadError)), !viewModel.accountDeletion.blocksAccountUse, !viewModel.accountDeletion.isBusy,
           !viewModel.requiresDeletedAccountCleanup,
           viewModel.pendingOperation != nil || showsLoading || viewModel.readFailure != nil {
            Section("Group status") {
                if viewModel.isBusy && viewModel.readFailure == nil {
                    ProgressView("Loading group…")
                }
                if let message = viewModel.readFailure {
                    Text(message)
                        .foregroundStyle(.textSecondary)
                        .fixedSize(horizontal: false, vertical: true)
                    if !viewModel.requiresClientUpdate {
                        ShoppingProgressButton(title: "Retry", busy: viewModel.isBusy, outlined: true) {
                            Task { await viewModel.refresh() }
                        }
                        .disabled(!viewModel.hasLoaded || !viewModel.isConfigured)
                    }
                }
                if viewModel.pendingAddition == nil && viewModel.pendingOperation != nil && !viewModel.requiresClientUpdate {
                    let title: LocalizedStringKey = viewModel.hasPendingPurchase ? "Retry purchase" : "Retry submission"
                    let message: LocalizedStringKey = viewModel.hasPendingPurchase
                        ? "Purchase not confirmed. Retry the same purchase to check its status."
                        : "A submission is awaiting confirmation. Its data is kept so you can retry without duplicating it."
                    Text(message)
                        .fixedSize(horizontal: false, vertical: true)
                    Button(title, systemImage: "arrow.clockwise") {
                        Task {
                            await viewModel.retryPendingOperation()
                        }
                    }
                    .buttonStyle(ShoppingActionButtonStyle())
                    .disabled(!viewModel.canRetryOperation)
                    .accessibilityHint(viewModel.hasPendingPurchase ? Text("Purchase not confirmed") : Text("Retries the same submission that is awaiting confirmation."))
                    if !viewModel.canRetryOperation && !viewModel.isBusy {
                        Text("To recover the submission, sign in with the same Apple Account that started it.")
                            .foregroundStyle(.textSecondary)
                    }
                }
            }
            .listRowBackground(Color.surface)
        }
    }
}

#Preview("Pending submission", traits: .sharedShopping(.pending)) {
    @Previewable @Environment(SharedShoppingViewModel.self) var viewModel
    Form {
        SharedOperationSection(viewModel: viewModel)
    }
}
