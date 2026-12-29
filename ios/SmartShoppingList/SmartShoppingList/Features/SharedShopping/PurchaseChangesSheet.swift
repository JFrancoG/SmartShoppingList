import SwiftUI

struct PurchaseChangesSheet: View {
    let model: SharedShoppingViewModel
    let review: Bool
    @State private var excluded = Set<UUID>()
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        let changes = model.purchaseRevisions
        ShoppingSheet(title: review ? "Review changes" : "List changes") {
            VStack(alignment: .leading, spacing: 16) {
                if review {
                    ForEach(changes) { change in
                        revision(change)
                    }
                    if !changes.isEmpty { apply(changes) }
                } else {
                    group(.bought, "Purchased")
                    group(.removed, "Removed")
                    ForEach(model.stores) { store in
                        let moved = rows(.moved(store.id))
                        if !moved.isEmpty {
                            Button {
                                dismiss()
                                Task { await model.chooseHomeStore(store) }
                            } label: {
                                HStack {
                                    Text("Moved to \(store.name)").font(.headline)
                                    Spacer()
                                    Image(systemName: "chevron.right")
                                }.frame(minHeight: 44)
                            }.disabled(!model.canQueryStore)
                            products(moved)
                        }
                    }
                    group(.unavailable, "No longer pending")
                    if !rows(.unavailable).isEmpty {
                        ShoppingProgressButton(title: "Refresh", busy: model.refreshingList, outlined: true) {
                            Task { await model.refresh() }
                        }.disabled(!model.canRefresh)
                    }
                }
                if !review || changes.isEmpty {
                    ShoppingProgressButton(title: "Close") {
                        if !review { model.acknowledgeDepartures() }
                        dismiss()
                    }
                }
            }
        }
        .onChange(of: model.selectedStoreID) { dismiss() }
        .onChange(of: changes) { excluded.removeAll() }
        .tint(.appPrimary)
    }

    private func revision(_ change: PurchaseRevision) -> some View {
        let before = change.original
        let now = change.current
        let included = !excluded.contains(change.id)
        return Button {
            if included { excluded.insert(change.id) } else { excluded.remove(change.id) }
        } label: {
            HStack(alignment: .firstTextBaseline, spacing: 12) {
                Image(systemName: included ? "checkmark.circle.fill" : "circle")
                    .foregroundStyle(.appPrimary).dynamicTypeSize(...DynamicTypeSize.accessibility1)
                VStack(alignment: .leading, spacing: 4) {
                    if before.name != now.name {
                        Text(verbatim: before.name).strikethrough().foregroundStyle(.textSecondary)
                    }
                    Text(verbatim: now.name).fontWeight(before.name == now.name ? .regular : .bold)
                    if before.quantity != now.quantity {
                        Text(verbatim: before.quantity ?? "—").strikethrough().foregroundStyle(.textSecondary)
                        Text(verbatim: now.quantity ?? "—").bold()
                    } else if let amount = now.quantity {
                        Text(verbatim: amount).foregroundStyle(.textSecondary)
                    }
                }.frame(maxWidth: .infinity, alignment: .leading)
            }
            .fixedSize(horizontal: false, vertical: true)
            .padding(16).shoppingCard()
        }
        .buttonStyle(.plain)
        .accessibilityLabel("Before: \(before.name), \(before.quantity ?? "—"). Now: \(now.name), \(now.quantity ?? "—")")
        .accessibilityAddTraits(included ? .isSelected : [])
    }

    private func apply(_ changes: [PurchaseRevision]) -> some View {
        let selected = Set(changes.map(\.id)).subtracting(excluded)
        let count = model.purchaseSelection.count - changes.count + selected.count
        return ShoppingProgressButton(title: count > 0 ? "Apply selection · \(count)" : "Apply selection") {
            if model.applySelection(changes, including: selected) { dismiss() }
        }
        .disabled(count == 0 || !model.canApplySelection)
        .accessibilityHint("Updates the selection without buying anything.")
        .accessibilityIdentifier("changes.apply")
    }

    private func rows(_ reason: DepartedProduct.Reason) -> [DepartedProduct] {
        model.departures.filter { $0.reason == reason }
    }

    @ViewBuilder private func group(_ reason: DepartedProduct.Reason, _ title: LocalizedStringKey) -> some View {
        let entries = rows(reason)
        if !entries.isEmpty {
            Text(title).font(.headline)
            products(entries)
        }
    }

    private func products(_ entries: [DepartedProduct]) -> some View {
        VStack(alignment: .leading, spacing: 10) {
            ForEach(entries) { entry in
                VStack(alignment: .leading, spacing: 4) {
                    Text(verbatim: entry.product.name)
                    if let quantity = entry.product.quantity {
                        Text(verbatim: quantity).foregroundStyle(.textSecondary)
                    }
                }.accessibilityElement(children: .combine)
            }
        }.frame(maxWidth: .infinity, alignment: .leading).padding(16).shoppingCard()
    }
}
