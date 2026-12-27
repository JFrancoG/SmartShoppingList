import SwiftUI

struct SharedStoreManagementRow: View {
    @Environment(\.layoutDirection) private var layoutDirection
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @GestureState private var translation: CGFloat = 0
    @State private var prompt: Prompt?
    @State private var revealedPrompt: Prompt?

    // Frozen appearance only. No cached permission is used to dispatch an action.
    private var retainedAccessory: Prompt? {
        guard revealed, viewModel.refreshingList, let revealedPrompt,
              viewModel.session?.user.id == revealedPrompt.user,
              viewModel.group?.id == revealedPrompt.store.groupId,
              viewModel.readFailure == nil, viewModel.storeManagementState != .failed else { return nil }
        return revealedPrompt
    }

    private var showsInformation: Bool { retainedAccessory?.informational ?? blocked }

    private struct Prompt: Equatable {
        let user: UUID
        let store: SharedStore
        let capacity: SharedGroupCapacity
        let action: SharedStoreAction
        let informational: Bool
        let pending: Bool
    }

    private var currentPrompt: Prompt? {
        guard let user = viewModel.session?.user.id, let capacity = viewModel.groupCapacity,
              viewModel.storeManagementState == .loaded, blocked || allowed || needsRoom else { return nil }
        return Prompt(user: user, store: store, capacity: capacity, action: action,
                      informational: blocked, pending: viewModel.pendingAddition != nil)
    }

    // Only the final verified result can invalidate an otherwise unchanged prompt.
    private var invalidPrompt: Bool {
        guard let prompt else { return false }
        if viewModel.session?.user.id != prompt.user || viewModel.group?.id != prompt.store.groupId ||
            viewModel.storeManagementState == .failed || viewModel.readFailure != nil { return true }
        return !viewModel.refreshingList && !viewModel.isBusy && currentPrompt != prompt
    }
    @State private var showRoom = false
    let viewModel: SharedShoppingViewModel
    let store: SharedStore
    let action: SharedStoreAction
    @Binding var revealedStore: UUID?

    private var revealed: Bool { revealedStore == store.id }
    private var actionWidth: CGFloat { ShoppingGeometry.target + 12 }
    private var direction: CGFloat { layoutDirection == .leftToRight ? 1 : -1 }
    private var reveal: CGFloat {
        min(actionWidth, max(0, (revealed ? actionWidth : 0) + translation))
    }

    private var swipe: some Gesture {
        DragGesture(minimumDistance: 16)
            .updating($translation) { value, offset, _ in
                let delta = value.translation
                guard abs(delta.width) > abs(delta.height) else { return }
                offset = -direction * delta.width
            }
            .onEnded { value in
                let delta = value.translation
                guard offersAction, abs(delta.width) > abs(delta.height) else { return }
                revealedPrompt = currentPrompt
                revealedStore = delta.width * direction < 0 ? store.id : nil
            }
    }

    private var allowed: Bool { viewModel.canChangeStoreState(store, action: action) }
    private var needsRoom: Bool {
        action == .restore && viewModel.canPerformShopping && viewModel.isAdministrator
            && viewModel.storeManagementState == .loaded && viewModel.groupCapacity?.canCreateStore == false
            && viewModel.archivedStores.contains(store)
    }

    private var blocked: Bool {
        guard viewModel.isAdministrator, viewModel.storeManagementState == .loaded,
              store.groupId == viewModel.group?.id else { return false }
        return viewModel.pendingAddition != nil || (action == .archive && (store.pendingItemCount ?? 0) > 0)
    }

    private var offersAction: Bool { allowed || needsRoom || blocked }

    private var title: String {
        if blocked { return store.name }
        return action == .archive ? String(localized: "Archive \(store.name)?") : String(localized: "Restore \(store.name)?")
    }

    private var explanation: LocalizedStringResource {
        if viewModel.pendingAddition != nil {
            return "Resolve the pending submission in Home before archiving or restoring stores."
        } else if !allowed, let message = viewModel.storeActionMessage(store, action: action) {
            return message
        } else if action == .archive {
            return "It will disappear from shopping lists. Its history will be kept."
        } else if let limit = viewModel.groupCapacity?.limits.storesPerGroup.maximum {
            return "This group can have up to \(limit) active stores. Restoring this store uses one place."
        } else {
            return "It will appear in shopping lists again."
        }
    }

    var body: some View {
        // Only the accessory moves. The store identity stays inside the card at every drag distance.
        HStack(spacing: 8) {
            Text(verbatim: store.name)
                .fixedSize(horizontal: false, vertical: true)
            Spacer(minLength: 0)
            if let count = store.pendingItemCount, count > 0 {
                Text(count, format: .number).foregroundStyle(.textSecondary)
                    .fixedSize()
                    .accessibilityLabel("Pending products · \(count)")
            }
        }
        .padding(.trailing, reveal)
        .frame(minHeight: ShoppingGeometry.target)
        .contentShape(Rectangle())
        .accessibilityElement(children: .combine)
        .accessibilityIdentifier(offersAction ? "stores.actionable.\(store.name)" : "stores.readOnly.\(store.name)")
        .accessibilityActions { if offersAction { change } }
        .onTapGesture { revealedStore = nil }
        .simultaneousGesture(swipe, isEnabled: offersAction)
        .overlay(alignment: .trailing) {
            if (offersAction || retainedAccessory != nil) && reveal > 0 {
                change
                    .labelStyle(.iconOnly)
                    .buttonStyle(.plain)
                    .foregroundStyle(.onPrimary)
                    .frame(width: ShoppingGeometry.target, height: ShoppingGeometry.target)
                    .background(.purchaseFill, in: Circle())
                    .offset(x: direction * (actionWidth - reveal))
                    .allowsHitTesting(revealed && !viewModel.refreshingList)
                    .accessibilityHidden(viewModel.refreshingList)
                    .accessibilityIdentifier(showsInformation ? "stores.explain" : "stores.change")
            }
        }
        .clipped()
        .animation(reduceMotion ? nil : .snappy(duration: 0.2), value: revealed)
        .contextMenu { if offersAction { change } }
        .onChange(of: viewModel.refreshingList) { _, refreshing in
            guard !refreshing, revealed else { return }
            if !offersAction || currentPrompt != revealedPrompt { revealedStore = nil }
        }
        .onChange(of: invalidPrompt) { _, invalid in
            if invalid { prompt = nil }
        }
        .sheet(isPresented: $showRoom) {
            StoreCapacitySheet(model: viewModel, restoring: store)
        }
        .background {
            ShoppingConfirmation(
                presented: Binding(get: { prompt != nil }, set: { if !$0 { prompt = nil } }),
                title: title, message: explanation,
                action: prompt?.informational == false ? (action == .archive ? "Archive" : "Restore") : nil,
                enabled: !viewModel.refreshingList && allowed && prompt == currentPrompt,
                revalidating: viewModel.refreshingList && !invalidPrompt
            ) { [expected = prompt] in
                Task {
                    guard let expected, !expected.informational, !viewModel.refreshingList,
                          currentPrompt == expected else { return }
                    await viewModel.changeStoreState(expected.store, action: expected.action)
                }
            }
        }
    }

    private var change: some View {
        Button {
            guard !viewModel.refreshingList, offersAction else { return }
            revealedStore = nil
            if needsRoom { showRoom = true }
            else { prompt = currentPrompt }
        } label: {
            Group {
                if showsInformation { Label("More information", systemImage: "info.circle") }
                else if action == .archive { Label("Archive", systemImage: "archivebox") }
                else { Label("Restore", systemImage: "arrow.uturn.backward") }
            }
            .frame(minWidth: ShoppingGeometry.target, minHeight: ShoppingGeometry.target)
            .contentShape(Rectangle())
        }
    }
}

#Preview("Store row · ES · AX5", traits: .sharedShopping(.storeManagement)) {
    @Previewable @Environment(SharedShoppingViewModel.self) var viewModel
    @Previewable @State var revealedStore: UUID?
    Form {
        ForEach(viewModel.stores) { store in
            SharedStoreManagementRow(viewModel: viewModel, store: store, action: .archive, revealedStore: $revealedStore)
        }
    }
    .environment(\.locale, Locale(identifier: "es"))
    .environment(\.dynamicTypeSize, .accessibility5)
}

#Preview("Archived row · EN · Large", traits: .sharedShopping(.storeManagement)) {
    @Previewable @Environment(SharedShoppingViewModel.self) var viewModel
    @Previewable @State var revealedStore: UUID?
    Form {
        ForEach(viewModel.archivedStores) { store in
            SharedStoreManagementRow(viewModel: viewModel, store: store, action: .restore, revealedStore: $revealedStore)
        }
    }
    .environment(\.locale, Locale(identifier: "en"))
    .environment(\.dynamicTypeSize, .large)
}
