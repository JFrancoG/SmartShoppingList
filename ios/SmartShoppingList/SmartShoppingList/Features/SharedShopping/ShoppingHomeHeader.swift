import SwiftUI

struct ShoppingHomeHeader: View {
    @State private var manual = false
    @State private var progress = false
    let model: SharedShoppingViewModel
    @Environment(\.homeFocus) private var homeFocus
    let open: (ShoppingPanel) -> Void
    var sidebar: (() -> Void)?
    var compactStore = false

    var body: some View {
        ViewThatFits(in: .horizontal) {
            HStack(spacing: 0) {
                leading
                Spacer(minLength: 4)
                title.fixedSize()
                Spacer(minLength: 4)
                actions
            }
            VStack(spacing: 4) {
                title
                HStack {
                    leading
                    Spacer()
                    actions
                }
            }
        }
        .foregroundStyle(.appPrimary)
    }

    private var title: some View {
        Group {
            if compactStore && model.canQueryStore {
                Button { open(.stores) } label: {
                    HStack(spacing: 4) {
                        Text(model.homeStore?.name ?? String(localized: "Change store"))
                        Image(systemName: "chevron.down").font(.caption)
                    }
                }
                .accessibilityIdentifier("home.store")
                .homeFocusTarget(.store, binding: homeFocus)
                .accessibilityValue(model.homeStore == nil ? Text("") : Text("Pending products · \(model.homePendingCount)"))
            } else {
                Text(model.group?.name ?? String(localized: "Smart List"))
            }
        }
        .shoppingHeading().foregroundStyle(.textPrimary)
        .fixedSize(horizontal: false, vertical: true)
        .accessibilityAddTraits(.isHeader)
    }

    private var leading: some View {
        HStack(spacing: 0) {
            TimelineView(.periodic(from: .now, by: 15)) { context in
                let issues = model.settingsIssues(at: context.date)
                Button { open(.settings) } label: {
                    Label("Settings", systemImage: "gearshape").shoppingSymbol()
                }
                .overlay(alignment: .topTrailing) {
                    if let first = issues.first {
                        Circle().fill(first.color).frame(width: 8, height: 8)
                            .padding(5).accessibilityHidden(true)
                    }
                }
                .accessibilityValue(Text(verbatim: issues.map { String(localized: $0.title) }.joined(separator: ", ")))
                .accessibilityIdentifier("home.settings")
            }
            if let sidebar {
                Button(action: sidebar) {
                    Label("Sidebar", systemImage: "sidebar.left").shoppingSymbol()
                }
            }
        }
        .labelStyle(.iconOnly)
        .shoppingFloatingSurface()
        .frame(width: 88, alignment: .leading)
    }

    private var actions: some View {
        HStack(spacing: 0) {
            let count = model.pendingAddition?.items.count ?? (model.draft.items.count + model.draft.overflow.count)
            if count > 0 || !model.recoverableDrafts.isEmpty || !model.draft.discarded.isEmpty {
                Button { open(.draft) } label: {
                    Image(systemName: "doc.fill")
                        .shoppingSymbol()
                        .overlay(alignment: .topTrailing) {
                            Text(count, format: .number)
                                .font(.caption2.weight(.semibold))
                                .dynamicTypeSize(...DynamicTypeSize.accessibility1)
                                .padding(.horizontal, 4)
                                .background(.appPrimary, in: Capsule())
                                .opacity(count == 0 ? 0 : 1)
                                .foregroundStyle(.onPrimary)
                        }
                }
                .accessibilityLabel(model.pendingAddition != nil ? Text("Pending submission") : count == 0 ? Text("Recover draft") : count == 1 ? Text("Draft, one product") : Text("Draft, \(count) products"))
                .accessibilityIdentifier("home.draft")
                .homeFocusTarget(.draft, binding: homeFocus)
                .disabled(!model.draft.hasLoaded)
            }
            Button {
                manual = true
                Task { await model.refresh(); manual = false }
            } label: {
                if manual || progress {
                    ProgressView().frame(width: 44, height: 44)
                } else {
                    Label("Refresh", systemImage: "arrow.clockwise").shoppingSymbol()
                }
            }
            .accessibilityLabel("Refresh")
            .accessibilityIdentifier("home.refresh")
            .task(id: model.refreshingList) {
                progress = false
                guard model.refreshingList else { return }
                do {
                    try await Task.sleep(for: .milliseconds(300))
                    progress = true
                } catch { return }
            }
            .disabled(!model.canRefresh)
        }
        .labelStyle(.iconOnly)
        .shoppingFloatingSurface()
        .frame(width: 88, alignment: .trailing)
    }
}
