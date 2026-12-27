import SwiftUI

struct SharedEmptyStoreArchiveSection: View {
    let viewModel: SharedShoppingViewModel
    @State private var storeToArchive: SharedStore?
    @State private var confirmsArchive = false

    var body: some View {
        if let store = viewModel.selectedEmptyStore {
            Section {
                Button("Archive store") {
                    storeToArchive = store
                    confirmsArchive = true
                }
                .buttonStyle(.bordered)
                .frame(maxWidth: .infinity, minHeight: ShoppingGeometry.target)
                .disabled(!viewModel.canMutate)
                .accessibilityLabel(Text("Archive store: \(store.name)"))
            }
            .listRowBackground(Color.clear)
            .listRowSeparator(.hidden)
            .shoppingAlert(Text("Archive \(storeToArchive?.name ?? "")?"), isPresented: $confirmsArchive, presenting: storeToArchive) { selected in
                ShoppingAlertActions(primaryTitle: Text("Archive")) {
                    Task {
                        await viewModel.archiveEmptyStoreFromShopping(selected)
                    }
                } cancel: {}
            } message: { _ in
                Text("It will disappear from shopping lists. Its history will be kept.")
            }
        }
    }
}

#Preview("Empty store archive · ES", traits: .sharedShopping(.emptyStore)) {
    @Previewable @Environment(SharedShoppingViewModel.self) var viewModel
    Form {
        SharedEmptyStoreArchiveSection(viewModel: viewModel)
    }
    .modifier(ShoppingFormStyle())
    .environment(\.locale, Locale(identifier: "es"))
}
