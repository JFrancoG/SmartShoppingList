import SwiftUI

extension SharedShoppingViewModel {
    // Display only the immutable rows submitted by this account to this group.
    var pendingAddition: ShoppingDraftSnapshot? {
        guard case .addItems(let user, let destination, _, let source) = pendingOperation,
              source.delivery == nil, session?.user.id == user, group?.id == destination,
              sessionIsVerified, !requiresClientUpdate, !storageFailed else { return nil }
        return source
    }

    var hasPendingPurchase: Bool {
        guard case .purchase(let user, let destination, _, _) = pendingOperation else { return false }
        return session?.user.id == user && group?.id == destination && sessionIsVerified && !requiresClientUpdate
    }

    var hasListReadError: Bool {
        group != nil && readFailure != nil && !requiresClientUpdate && pendingOperation == nil
    }

    var showsSyncNotice: Bool {
        pendingAddition != nil || (hasPendingPurchase && (!isBusy || retryingPurchase)) || hasListReadError || !departures.isEmpty
            || (purchaseSuccess != nil && !completedStorePurchase)
            || (purchaseRejected && !purchaseRevisions.isEmpty)
    }
}

struct ShoppingSyncNotice: View {
    let model: SharedShoppingViewModel
    let showSubmission: () -> Void
    let review: () -> Void
    @State private var details = false

    var body: some View {
        Group {
            if model.pendingAddition != nil {
                action("Pending submission", "View", symbol: "clock", perform: showSubmission)
                    .accessibilityIdentifier("pending.view")
            } else if model.hasPendingPurchase {
                if !model.isBusy || model.retryingPurchase {
                    TimelineView(.periodic(from: .now, by: 1)) { context in
                        if let until = model.retryNotBefore, until > context.date {
                            Label("Retry in \(Int(ceil(until.timeIntervalSince(context.date)))) s", systemImage: "clock")
                        } else {
                            action("Submission unconfirmed", "Retry", symbol: "arrow.clockwise") {
                                Task { await model.retryPendingOperation() }
                            }.disabled(!model.canRetryOperation)
                        }
                    }
                }
            } else if model.hasListReadError {
                action(
                    model.confirmedAwaitingRefresh ? "Purchase confirmed" :
                        (model.offlineRead ? "No connection" : "Couldn’t refresh"),
                    model.confirmedAwaitingRefresh ? "Refresh list" : "Retry",
                    symbol: model.offlineRead ? "wifi.slash" : "arrow.clockwise"
                ) { Task { await model.refresh() } }.disabled(!model.canRefresh)
            } else if !model.departures.isEmpty {
                action(model.purchaseRejected ? "Purchase not confirmed" : "List changes",
                       "View", symbol: "list.bullet") { details = true }
            } else if model.purchaseRejected && !model.purchaseRevisions.isEmpty {
                action("Purchase not confirmed", "View", symbol: "exclamationmark.circle", perform: review)
            } else if model.purchaseSuccess != nil && !model.completedStorePurchase {
                Label("Purchase confirmed", systemImage: "checkmark").foregroundStyle(.appPrimary)
            }
        }
        .padding(.horizontal, 12).padding(.vertical, 6)
        .shoppingFloatingSurface(notice: true)
        .sheet(isPresented: $details) { PurchaseChangesSheet(model: model, review: false) }
    }

    private func action(_ label: LocalizedStringKey, _ title: LocalizedStringKey,
                        symbol: String, perform: @escaping () -> Void) -> some View {
        let button = Button(action: perform) {
            HStack(spacing: 8) {
                if model.hasPendingPurchase && model.retryingPurchase {
                    ProgressView().accessibilityHidden(true)
                }
                Text(title)
            }
        }.buttonStyle(.bordered).tint(.appPrimary)
        return ViewThatFits(in: .horizontal) {
            HStack(spacing: 8) { Label(label, systemImage: symbol); button }.fixedSize()
            VStack(spacing: 8) { Text(label); button }
        }
    }
}
