import SwiftUI

struct PendingAdditionSheet: View {
    let model: SharedShoppingViewModel
    let source: ShoppingDraftSnapshot
    @State private var failed = false

    var body: some View {
        ShoppingSheet(title: "Pending submission", closeOnLeadingEdge: true) {
            VStack(alignment: .leading, spacing: 16) {
                ForEach(source.items) { item in
                    VStack(alignment: .leading, spacing: 4) {
                        Text(item.name).font(.headline)
                        if !item.quantity.isEmpty { Text(item.quantity) }
                        Label(item.store, systemImage: "storefront").foregroundStyle(.textSecondary)
                    }
                    .accessibilityElement(children: .combine)
                    .padding().frame(maxWidth: .infinity, alignment: .leading).shoppingCard()
                }
                if failed {
                    Text("We couldn't confirm the submission.").foregroundStyle(.warning)
                }
                Text("Your products are saved. You can retry without duplicating them.")
                    .fixedSize(horizontal: false, vertical: true)
                TimelineView(.periodic(from: .now, by: 1)) { context in
                    if let until = model.retryNotBefore, until > context.date {
                        Label("Retry in \(Int(ceil(until.timeIntervalSince(context.date)))) s", systemImage: "clock")
                    } else {
                        ShoppingProgressButton(title: "Retry submission", busy: model.isBusy) {
                            failed = false
                            Task { await model.retryPendingOperation() }
                        }
                        .disabled(!model.canRetryOperation)
                    }
                }
            }
        }
        .onChange(of: model.submissionFailureID) { _, _ in failed = true }
    }
}
