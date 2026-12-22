import Network
import SwiftUI

struct ShoppingEditRecovery: View {
    let model: SharedShoppingViewModel
    @State private var retrying = false
    @State private var showProgress = false
    @State private var capacity = false
    @State private var premium = false

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            if model.editItemMissing {
                Label("No longer pending in this store.", systemImage: "exclamationmark.triangle")
                    .foregroundStyle(.warning)
                ShoppingProgressButton(title: "Use as new") { model.closeItemEdit(asNew: true) }
                    .disabled(!model.canAddSharedContent || !model.draft.canAddItem)
            } else {
                if let issue = model.editStoreIssue, !model.isBusy || retrying {
                    availability(issue)
                }
                if let latest = model.latestEditingItem, model.itemEditRequiresReview {
                    if model.editConflicts.isEmpty {
                        Button("I have reviewed the current product") { model.reviewLatestItem() }
                            .buttonStyle(.bordered)
                    } else {
                        ForEach(model.editConflicts, id: \.self) { field in
                            conflict(field, latest: latest)
                        }
                    }
                }
            }
        }
        .sheet(isPresented: $capacity) { StoreCapacitySheet(model: model) }
        .sheet(isPresented: $premium) {
            NavigationStack {
                SharedPremiumView(viewModel: model)
                    .toolbar { Button("Close", systemImage: "xmark") { premium = false } }
            }
        }
        .task(id: retrying) {
            guard retrying else { return }
            do {
                try await Task.sleep(for: .milliseconds(300))
                showProgress = true
            } catch { return }
        }
        .task(id: model.editStoreIssue == .unverified) {
            guard model.editStoreIssue == .unverified else { return }
            let monitor = NWPathMonitor()
            defer { monitor.cancel() }
            var offline = false
            for await path in monitor {
                guard !Task.isCancelled else { break }
                if path.status == .satisfied && offline { await retry() }
                offline = path.status != .satisfied
            }
        }
    }

    private func retry() async {
        guard model.editStoreIssue == .unverified, model.canRefresh, !retrying else { return }
        retrying = true
        defer { retrying = false; showProgress = false }
        await model.refresh()
        await model.verifyEditStores()
    }

    @ViewBuilder private func availability(_ issue: EditStoreIssue) -> some View {
        let message = Label {
            Text(issue.message).fixedSize(horizontal: false, vertical: true)
        } icon: { Image(systemName: "exclamationmark.triangle") }
        .foregroundStyle(.warning)
        if issue == .unverified {
            let action = Button {
                Task { await retry() }
            } label: {
                Text("Retry").opacity(showProgress ? 0 : 1)
                    .overlay { if showProgress { ProgressView() } }
                    .frame(minHeight: 44)
            }.disabled(retrying || !model.canRefresh)
            ViewThatFits(in: .horizontal) {
                HStack { message; action.fixedSize() }
                VStack(alignment: .leading) { message; action }
            }
        } else {
            message
        }
        if issue == .limit {
            if model.isAdministrator {
                ShoppingSheetActions {
                    ShoppingProgressButton(title: "View Premium", outlined: true) { premium = true }
                } primary: {
                    ShoppingProgressButton(title: "Free up a slot") { capacity = true }
                }
            } else {
                if let name = model.editAdministratorName {
                    Text("\(name) can archive an empty store.")
                } else {
                    Text("The administrator can archive an empty store.")
                }
                ShoppingProgressButton(title: "Choose existing store") {
                    model.editStoreID = model.editingItem?.storeId
                }
            }
        }
    }

    private func conflict(_ field: DraftField, latest: SharedItem) -> some View {
        let mine = field == .name ? model.editName : model.editQuantity
        let theirs = field == .name ? latest.name : latest.quantity ?? ""
        return VStack(alignment: .leading, spacing: 8) {
            Text(field == .name ? "Name changed by another member" : "Quantity changed by another member")
                .font(.subheadline.weight(.semibold))
            ShoppingSheetActions {
                choice(mine, keep: true, field: field, item: latest)
            } primary: {
                choice(theirs, keep: false, field: field, item: latest)
            }
        }.padding(16).shoppingCard()
    }

    private func choice(_ value: String, keep: Bool, field: DraftField, item: SharedItem) -> some View {
        Button {
            model.resolveEdit(field, using: item, keepMine: keep)
        } label: {
            VStack {
                Text(keep ? "Mine" : "Current").font(.caption)
                Text(verbatim: value.isEmpty ? "—" : value)
                    .fixedSize(horizontal: false, vertical: true)
            }
            .frame(maxWidth: .infinity, minHeight: 44)
        }
        .buttonStyle(.bordered)
    }
}
