import SwiftUI

struct ShoppingStorePicker: View {
    @Environment(\.dynamicTypeSize) private var size
    let model: SharedShoppingViewModel
    @Environment(\.dismiss) private var dismiss

    private var results: [SharedStore] {
        let text = model.storeQuery.text
        return text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
            ? model.stores : StoreQueryMatcher.matches(text, stores: model.stores)
    }

    var body: some View {
        @Bindable var query = model.storeQuery
        NavigationStack {
            List {
                HStack {
                    TextField("Search stores…", text: $query.text)
                        .disabled(query.activity != .idle)
                        .submitLabel(.search)
                        .onSubmit { Task { await model.searchStoreQuery() } }
                    switch query.activity {
                    case .idle:
                        Button("Find store by voice", systemImage: "mic") { model.startStoreDictation() }
                            .buttonStyle(ShoppingIconButtonStyle())
                    case .recording:
                        Button("Finish dictation", systemImage: "stop.circle.fill") {
                            Task { await model.finishStoreDictation() }
                        }.buttonStyle(ShoppingIconButtonStyle())
                    default: ProgressView()
                    }
                }
                .labelStyle(.iconOnly)
                if let message = query.message {
                    Text(message).foregroundStyle(.secondary)
                } else if results.isEmpty {
                    Text("No stores found").foregroundStyle(.secondary)
                }
                ForEach(results) { store in
                    Button {
                        Task { await model.chooseHomeStore(store) }
                    } label: {
                        HStack {
                            Text(verbatim: store.name).foregroundStyle(.textPrimary)
                            Spacer()
                            if store.id == model.selectedStoreID {
                                Image(systemName: "checkmark").accessibilityHidden(true)
                            }
                        }.frame(minHeight: ShoppingGeometry.target)
                    }
                    .accessibilityAddTraits(store.id == model.selectedStoreID ? .isSelected : [])
                    .disabled(!model.canQueryStore || query.activity != .idle)
                }
            }
            .navigationTitle("Change store")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                Button("Close", systemImage: "xmark") { dismiss() }
                    .accessibilityIdentifier("store.close")
            }
        }
        .tint(.appPrimary)
        .presentationDetents(size.isAccessibilitySize || model.stores.count > 3 ? [.medium, .large] : [.height(184 + CGFloat(model.stores.count) * 68), .large])
        .presentationDragIndicator(.visible)
    }
}
