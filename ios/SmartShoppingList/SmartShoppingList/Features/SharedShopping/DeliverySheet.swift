import SwiftUI

struct DeliverySheet: View {
    let model: SharedShoppingViewModel
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        ShoppingSheet(title: "Review submissions") {
            if let plan = model.delivery {
                VStack(alignment: .leading, spacing: 16) {
                    if plan.confirmed > 0 {
                        Text("Confirmed · \(plan.confirmed) of \(plan.total)").font(.headline)
                    }
                    ForEach(plan.remaining.enumerated(), id: \.element.id) { index, part in
                        DisclosureGroup {
                            ForEach(part.rows) { row in
                                Text([row.name, row.quantity].filter { !$0.isEmpty }.joined(separator: " · "))
                                    .frame(maxWidth: .infinity, alignment: .leading).padding(.vertical, 4)
                            }
                        } label: {
                            Text("\(plan.confirmed + index + 1). \(part.rows.first?.store ?? "") · \(part.rows.count)")
                        }
                    }
                    if let notice = model.notice { Text(notice).foregroundStyle(.warning) }
                    ShoppingProgressButton(
                        title: plan.needsApproval ? "Confirm \(plan.total) submissions" : "Resume",
                        busy: model.isBusy
                    ) {
                        Task {
                            if plan.needsApproval { await model.reviewDelivery(confirm: true) }
                            else { await model.retryPendingOperation() }
                            if model.delivery == nil { dismiss() }
                        }
                    }
                    .accessibilityValue("\(plan.remaining.reduce(0) { $0 + $1.rows.count }) products pending")
                    .disabled(!model.canRetryOperation)
                    if plan.needsApproval {
                        ShoppingProgressButton(title: "Back to draft", outlined: true) {
                            Task { await model.reviewDelivery(confirm: false) }
                        }.disabled(!model.canRetryOperation)
                    }
                }
            }
        }
        .onChange(of: model.delivery == nil) { _, finished in if finished { dismiss() } }
        .tint(.appPrimary)
    }
}

struct AdditionDetails: View {
    let model: SharedShoppingViewModel
    let result: ShoppingAddition
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        ShoppingSheet(title: "Products added") {
            VStack(spacing: 16) {
                ForEach(model.stores.filter { store in result.rows.contains { $0.storeId == store.id } }) { store in
                    let rows = result.rows.filter { $0.storeId == store.id }
                    DisclosureGroup {
                        ForEach(rows) { row in
                            Text(verbatim: row.name).frame(maxWidth: .infinity, alignment: .leading)
                        }
                    } label: {
                        VStack(alignment: .leading) {
                            Text(verbatim: store.name).font(.headline)
                            Text("Pending products · \(rows.count)").font(.subheadline)
                        }
                    }
                    if model.selectedStoreID == store.id {
                        Text("Current").foregroundStyle(.textSecondary)
                    } else {
                        Button("Open", systemImage: "chevron.right") {
                            dismiss()
                            if let first = rows.first { Task { await model.revealAdded(first) } }
                        }.frame(minHeight: 44)
                    }
                }
            }
        }
        .tint(.appPrimary)
    }
}
