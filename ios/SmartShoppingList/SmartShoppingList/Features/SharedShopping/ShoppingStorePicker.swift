import SwiftUI

struct ShoppingStorePicker: View {
    @Environment(\.dynamicTypeSize) private var size
    @AccessibilityFocusState(for: .voiceOver) private var heading: Bool
    let model: SharedShoppingViewModel
    @Environment(\.dismiss) private var dismiss

    private var results: [SharedStore] {
        let text = model.storeQuery.text
        return text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
            ? model.stores : StoreQueryMatcher.matches(text, stores: model.stores)
    }

    private func storeLabel(_ store: SharedStore) -> Text {
        let count = store.id == model.selectedStoreID ? model.homePendingCount : store.pendingItemCount
        guard let count else { return Text(verbatim: store.name) }
        if count == 1 { return Text("\(store.name), one pending product") }
        return Text("\(store.name), \(count) pending products")
    }

    var body: some View {
        @Bindable var query = model.storeQuery
        NavigationStack {
            List {
                HStack {
                    TextField("Search stores…", text: $query.text, prompt: Text("Search stores…").foregroundColor(.textTertiary))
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
                            if let count = store.pendingItemCount {
                                Text(count, format: .number)
                                    .foregroundStyle(.textSecondary)
                                    .accessibilityHidden(true)
                            }
                            if store.id == model.selectedStoreID {
                                Image(systemName: "checkmark").accessibilityHidden(true)
                            }
                        }
                        .frame(minHeight: ShoppingGeometry.target)
                        .contentShape(Rectangle())
                        .accessibilityElement(children: .ignore)
                        .accessibilityLabel(storeLabel(store))
                    }
                    .buttonStyle(.plain)
                    .accessibilityIdentifier(store.name)
                    .accessibilityLabel(storeLabel(store))
                    .accessibilityAddTraits(store.id == model.selectedStoreID ? .isSelected : [])
                    .disabled(!model.canQueryStore || query.activity != .idle)
                }
            }
            .navigationTitle("Change store")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .principal) {
                    Text("Change store").font(.headline).accessibilityAddTraits(.isHeader)
                        .accessibilityFocused($heading)
                }
                ToolbarItem(placement: .cancellationAction) {
                    Button("Close", systemImage: "xmark") { dismiss() }
                        .accessibilityIdentifier("store.close")
                }
            }
        }
        .task {
            do { try await Task.sleep(for: .milliseconds(350)) } catch { return }
            if query.text.isEmpty && query.activity == .idle { heading = true }
        }
        .tint(.appPrimary)
        .presentationDetents(size.isAccessibilitySize || model.stores.count > 3 ? [.medium, .large] : [.height(184 + CGFloat(model.stores.count) * 68), .large])
        .presentationDragIndicator(.visible)
    }
}
