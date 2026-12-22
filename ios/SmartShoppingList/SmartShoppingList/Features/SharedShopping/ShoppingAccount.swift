import SwiftUI

struct ShoppingAvatar: View {
    let name: String?

    static func initials(_ name: String?) -> String {
        (name ?? "").split(whereSeparator: \.isWhitespace).prefix(2)
            .compactMap(\.first).map(String.init).joined().uppercased().prefix(2).description
    }

    var body: some View {
        let initials = Self.initials(name)
        Circle().fill(.selectedProduct).frame(width: 48, height: 48)
            .overlay {
                if initials.isEmpty {
                    Image(systemName: "person.fill")
                } else {
                    Text(verbatim: initials).font(.headline).lineLimit(1).minimumScaleFactor(0.7)
                }
            }
            .dynamicTypeSize(...DynamicTypeSize.xxxLarge)
            .foregroundStyle(.appPrimary)
            .accessibilityHidden(true)
    }
}

struct ShoppingAccountLabel: View {
    let name: String?
    var centered = false

    var body: some View {
        let layout = centered ? AnyLayout(VStackLayout(spacing: 12)) : AnyLayout(HStackLayout(spacing: 12))
        layout {
            ShoppingAvatar(name: name)
            VStack(alignment: centered ? .center : .leading, spacing: 3) {
                if let name, !name.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
                    Text(verbatim: name).font(.headline)
                } else {
                    Text("My account").font(.headline)
                }
                Text("Apple Account").font(.subheadline).foregroundStyle(.textSecondary)
            }
        }
        .fixedSize(horizontal: false, vertical: true)
        .accessibilityElement(children: .combine)
    }
}

struct ShoppingAccount: View {
    let model: SharedShoppingViewModel
    @Environment(\.dismiss) private var dismiss
    @State private var signingOut = false

    var body: some View {
        Form {
            if let user = model.session?.user {
                Section {
                    ShoppingAccountLabel(name: user.displayName, centered: true)
                        .frame(maxWidth: .infinity).padding(.vertical, 16)
                }.listRowBackground(Color.surface)
                Section {
                    Button("Sign out") { signingOut = true }
                        .disabled(model.isBusy)
                        .accessibilityIdentifier("account.logout")
                } footer: {
                    if !model.draft.items.isEmpty || !model.draft.text.isEmpty || !model.draft.overflow.isEmpty || !model.draft.discarded.isEmpty {
                        Text("Your draft stays on this device.")
                    }
                }.listRowBackground(Color.surface)
            }
            SharedAccountDeletionSection(viewModel: model)
        }
        .modifier(ShoppingFormStyle())
        .navigationTitle("My account")
        .navigationBarTitleDisplayMode(.inline)
        .onChange(of: model.session?.user.id) {
            if model.accountDeletion.pending == nil { dismiss() }
        }
        .alert("Sign out?", isPresented: $signingOut) {
            Button("Sign out") { Task { await model.logout() } }
            Button("Cancel", role: .cancel) {}
        }
    }
}

extension SharedShoppingViewModel {
    var showsMyGroups: Bool {
        groups.count != 1 || group == nil || !savedDraftSources.isEmpty ||
            session?.user.accountCapabilities?.canCreateGroup == true || membershipAccess?.premiumActive == true
    }

    func awaitingTransfer(at date: Date) -> Bool {
        guard let transfer = administration?.pendingTransfer else { return false }
        return administration?.capabilities.canAcceptTransfer == true && transfer.status == .pending
            && transfer.recipientUserId == session?.user.id && transfer.expiresAt > date
    }
}
