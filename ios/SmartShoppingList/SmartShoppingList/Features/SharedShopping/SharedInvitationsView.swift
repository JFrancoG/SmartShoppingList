import SwiftUI
import UIKit

extension SharedInvitation {
    func isActive(at date: Date) -> Bool {
        acceptedAt == nil && revokedAt == nil && expiresAt > date
    }
}

private struct InvitationShare: Identifiable {
    let id: UUID
    let url: URL
}

private struct InvitationActivity: UIViewControllerRepresentable {
    let url: URL

    func makeUIViewController(context: Context) -> UIActivityViewController {
        UIActivityViewController(activityItems: [url], applicationActivities: nil)
    }

    func updateUIViewController(_ controller: UIActivityViewController, context: Context) {}
}

struct SharedInvitationsView: View {
    @Environment(\.dismiss) private var dismiss
    let viewModel: SharedShoppingViewModel
    @State private var share: InvitationShare?
    @State private var revoke: SharedInvitation?
    @State private var creating = false

    var body: some View {
        NavigationStack {
            TimelineView(.periodic(from: .now, by: 15)) { context in
                let active = viewModel.invitations.filter { $0.isActive(at: context.date) }
                let history = viewModel.invitations.filter { !$0.isActive(at: context.date) }
                Form {
                    SharedOperationSection(viewModel: viewModel)
                    Section {
                        let recent = active.first { $0.id == viewModel.sharedInvitationID }
                        if let recent, let url = viewModel.shareableLink(for: recent, at: context.date) {
                            ShoppingProgressButton(title: "Share link") {
                                if recent.isActive(at: .now) { share = InvitationShare(id: recent.id, url: url) }
                            }
                        }
                        ShoppingProgressButton(
                            title: recent == nil ? "Create link" : "Create another link",
                            busy: creating, outlined: recent != nil
                        ) {
                            creating = true
                            Task {
                                defer { creating = false }
                                let previous = viewModel.sharedInvitationID
                                await viewModel.createInvitation()
                                if let id = viewModel.sharedInvitationID, id != previous,
                                   let row = viewModel.invitations.first(where: { $0.id == id }),
                                   let url = viewModel.shareableLink(for: row, at: .now) {
                                    share = InvitationShare(id: id, url: url)
                                }
                            }
                        }.disabled(!viewModel.canAddSharedContent || !viewModel.canManageInvitations)
                    } header: {
                        if let group = viewModel.group {
                            Text(verbatim: group.name).font(.headline).foregroundStyle(.textPrimary).textCase(nil)
                        }
                    } footer: {
                        Text("One person per link. Valid for 24 hours. Share before closing the app.")
                    }.listRowBackground(Color.clear)
                    if !active.isEmpty {
                        Section("Active links") {
                            ForEach(active) { row in
                                activeLink(row, date: context.date)
                            }
                        }.listRowBackground(Color.surface)
                    }
                    if !history.isEmpty {
                        Section {
                            DisclosureGroup("History") {
                                ForEach(history) { row in
                                    VStack(alignment: .leading, spacing: 4) {
                                        created(row)
                                        if row.acceptedAt != nil { Text("Accepted") }
                                        else if row.revokedAt != nil { Text("Revoked") }
                                        else { Text("Expired") }
                                    }.accessibilityElement(children: .combine)
                                }
                            }
                        }.listRowBackground(Color.surface)
                    }
                }
                .modifier(ShoppingFormStyle())
                .refreshable { await viewModel.openInvitations() }
                .onChange(of: active.map(\.id)) { _, ids in
                    if let share, !ids.contains(share.id) { self.share = nil }
                }
            }
            .navigationTitle("Invitations").navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button("Close", systemImage: "xmark") { dismiss() }
                        .disabled(viewModel.isBusy)
                }
            }
        }
        .interactiveDismissDisabled(viewModel.isBusy)
        .sheet(item: $share) { item in InvitationActivity(url: item.url) }
        .alert("Revoke link?", isPresented: Binding(
            get: { revoke != nil }, set: { if !$0 { revoke = nil } }
        ), presenting: revoke) { row in
            Button("Revoke link", role: .destructive) { Task { await viewModel.revokeInvitation(row) } }
            Button("Cancel", role: .cancel) {}
        } message: { row in created(row) }
        .modifier(ShoppingNoticeModifier(
            notice: viewModel.alertNotice,
            isEnabled: viewModel.isInvitationsPresented,
            dismiss: viewModel.dismissPresentedNotice
        ))
    }

    private func created(_ row: SharedInvitation) -> Text {
        Text("Created on \(row.createdAt, format: .dateTime.day().month().year().hour().minute())")
    }

    private func activeLink(_ row: SharedInvitation, date: Date) -> some View {
        HStack {
            VStack(alignment: .leading, spacing: 4) {
                created(row)
                Text("Expires on \(row.expiresAt, format: .dateTime.day().month().year().hour().minute())")
                    .font(.subheadline).foregroundStyle(.textSecondary)
            }
            Spacer()
            if let url = viewModel.shareableLink(for: row, at: date) {
                Menu {
                    if row.id != viewModel.sharedInvitationID {
                        Button("Share invitation", systemImage: "square.and.arrow.up") {
                            if row.isActive(at: .now) { share = InvitationShare(id: row.id, url: url) }
                        }
                    }
                    Button("Copy link", systemImage: "doc.on.doc") {
                        if row.isActive(at: .now) {
                            UIPasteboard.general.setItems([["public.url": url]], options: [.expirationDate: row.expiresAt])
                        }
                    }
                    revokeButton(row)
                } label: {
                    Label("Invitation options", systemImage: "ellipsis").labelStyle(.iconOnly)
                        .frame(minWidth: 44, minHeight: 44)
                }.disabled(!viewModel.canMutate)
            }
        }
        .swipeActions(allowsFullSwipe: false) {
            revokeButton(row).labelStyle(.iconOnly).disabled(!viewModel.canMutate)
        }
    }

    private func revokeButton(_ row: SharedInvitation) -> some View {
        Button("Revoke link", systemImage: "trash", role: .destructive) { revoke = row }
    }
}
#Preview("Group invitations", traits: .sharedShopping(.invitations)) {
    @Previewable @Environment(SharedShoppingViewModel.self) var viewModel
    SharedInvitationsView(viewModel: viewModel)
}

#Preview("Invitations - accessibility text", traits: .sharedShopping(.invitations)) {
    @Previewable @Environment(SharedShoppingViewModel.self) var viewModel
    SharedInvitationsView(viewModel: viewModel)
        .environment(\.dynamicTypeSize, .accessibility5)
}
