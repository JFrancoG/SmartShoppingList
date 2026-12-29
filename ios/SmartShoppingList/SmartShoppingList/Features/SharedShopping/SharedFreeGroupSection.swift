import SwiftUI

struct SharedFreeGroupSection: View {
    @State private var info = false
    let viewModel: SharedShoppingViewModel
    @State private var proposedGroup: SharedGroup?
    @State private var confirmsChange = false

    var date = Date()

    var body: some View {
        switch viewModel.freeGroupPresentation(at: date) {
        case .loading:
            Section {
                ProgressView("Loading your groups…")
            }
            .listRowBackground(Color.surface)
        case .unavailable:
            Section {
                Text("Your groups could not be verified. Refresh to see your free group.")
                Button("Refresh") {
                    Task {
                        await viewModel.refresh()
                    }
                }
                .buttonStyle(ShoppingActionButtonStyle(widthFraction: 1, usesCapsule: true))
                .disabled(viewModel.isBusy)
            }
            .listRowBackground(Color.surface)
        case .empty:
            Section {
                Text("You have no groups yet")
                    .font(.headline)
                Text("Create a group or accept an invitation from Settings. With the free plan you can use one group.")
            }
            .listRowBackground(Color.surface)
        case .single(let group):
            Section {
                Text(group.name).font(.headline)
                Text("This is your only group. You do not need to choose: it is your group for use with the free plan.")
            }
            .listRowBackground(Color.surface)
        case let .multiple(selected, premiumActive, transitionEnd, nextChange, alternatives):
            Section {
                HStack {
                    if premiumActive {
                        Text("If Premium ends").font(.headline)
                    } else {
                        Text("Group for shopping").font(.headline)
                    }
                    Spacer()
                    Button("More information", systemImage: "info.circle") { info = true }
                        .labelStyle(.iconOnly).buttonStyle(.borderless).frame(minWidth: 44, minHeight: 44)
                }
                if let selected {
                    HStack {
                        Text(viewModel.groupConfirmationName(selected))
                        Spacer()
                        Image(systemName: "checkmark").foregroundStyle(.appPrimary).accessibilityHidden(true)
                    }.foregroundStyle(.appPrimary).accessibilityAddTraits(.isSelected)
                }
                ForEach(alternatives) { group in
                    Button {
                        proposedGroup = group
                        confirmsChange = true
                    } label: {
                        Text(viewModel.groupConfirmationName(group)).frame(minHeight: 44)
                    }
                    .disabled(!viewModel.canSelectFreeGroup)
                    .accessibilityLabel("Choose as free group: \(viewModel.groupConfirmationName(group))")
                }
            } footer: {
                if let nextChange {
                    Label("Available \(nextChange, format: .dateTime.day().month(.wide).hour().minute())", systemImage: "calendar")
                } else {
                    Text("You can change it every 30 days.")
                }
            }
            .listRowBackground(Color.surface)
            .sheet(isPresented: $info) {
                ShoppingSheet(title: "Free group") {
                    VStack(alignment: .leading, spacing: 16) {
                        Label("Group for shopping", systemImage: "cart").font(.headline).foregroundStyle(.appPrimary)
                        if premiumActive {
                            Text("Premium gives you access to all your groups. Choose which one to keep using if your subscription ends.")
                        } else {
                            Text("With the free plan you can shop in your free group. Your other groups and their data remain available to consult.")
                        }
                        if let transitionEnd {
                            Text("Premium has ended. You can keep shopping in your existing groups until \(transitionEnd, format: .dateTime.day().month(.wide).year().hour().minute()).")
                            Text("Store and product limits already follow each administrator’s current plan.")
                        }
                        if selected == nil {
                            Text("If you do not choose, we keep your previous valid choice or use the group you joined first.")
                        }
                        Label("Changing your group", systemImage: "calendar").font(.headline).foregroundStyle(.appPrimary)
                        Text("You can change your choice once every 30 days. If you leave this group or it closes, you can choose a replacement. Changing your free group does not switch the group you are viewing.")
                    }
                }
            }
            .shoppingAlert(Text("Change free group?"), isPresented: $confirmsChange, presenting: proposedGroup) { group in
                ShoppingAlertActions(primaryTitle: Text("Choose as free group")) {
                    Task {
                        await viewModel.selectFreeGroup(id: group.id)
                    }
                } cancel: {}
            } message: { group in
                Text("\(viewModel.groupConfirmationName(group)) will be your free group on all devices. Ordinary changes follow a 30-day limit; replacing a group keeps the previous change schedule. No membership or content is removed.")
            }
        }
    }
}

#Preview("Free group · ES", traits: .sharedShopping(.premiumTransition)) {
    @Previewable @Environment(SharedShoppingViewModel.self) var viewModel
    NavigationStack {
        Form {
            SharedFreeGroupSection(viewModel: viewModel)
        }
    }
    .environment(\.locale, Locale(identifier: "es"))
}

#Preview("Free group · EN AX5", traits: .sharedShopping(.premiumRestricted)) {
    @Previewable @Environment(SharedShoppingViewModel.self) var viewModel
    NavigationStack {
        Form {
            SharedFreeGroupSection(viewModel: viewModel)
        }
    }
    .environment(\.locale, Locale(identifier: "en"))
    .environment(\.dynamicTypeSize, .accessibility5)
}

#Preview("Duplicate groups · ES", traits: .sharedShopping(.premiumRestricted)) {
    @Previewable @Environment(SharedShoppingViewModel.self) var viewModel
    NavigationStack {
        Form {
            SharedFreeGroupSection(viewModel: viewModel)
        }
        .modifier(ShoppingFormStyle())
    }
    .environment(\.locale, Locale(identifier: "es"))
}
