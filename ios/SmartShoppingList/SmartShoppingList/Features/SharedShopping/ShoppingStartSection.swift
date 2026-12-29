import AuthenticationServices
import SwiftUI

struct ShoppingStartSection: View {
    @Bindable var model: SharedShoppingViewModel
    let open: (ShoppingPanel) -> Void
    @Environment(\.colorScheme) private var scheme
    @Environment(\.scenePhase) private var phase
    @ScaledMetric private var height = ShoppingGeometry.target

    var body: some View {
        if model.pendingInvitation != nil {
            Button("Invitation", systemImage: "envelope") { open(.settings) }
        } else if model.needsGroupSetup && !model.accountDeletion.blocksAccountUse && !model.requiresDeletedAccountCleanup {
            if model.session == nil && model.isConfigured {
                VStack(spacing: 16) {
                    SignInWithAppleButton(.signIn) { request in
                        model.configureAppleRequest(request)
                    } onCompletion: { result in
                        model.receiveAppleAuthorization(result)
                    }
                    .signInWithAppleButtonStyle(scheme == .dark ? .white : .black)
                    .frame(maxWidth: 375).frame(height: max(44, height))
                    .disabled(phase != .active || !model.canRequestAppleLogin)
                    if let error = model.appleLoginFailure, model.appleLoginPreparationError == nil {
                        Text(error).foregroundStyle(.warning).font(.subheadline)
                    }
                    if let error = model.appleLoginPreparationError {
                        Text(error).foregroundStyle(.textSecondary)
                        Button { model.retryAppleLoginPreparation() } label: {
                            Text("Retry")
                                .frame(minWidth: ShoppingGeometry.target, minHeight: ShoppingGeometry.target)
                                .contentShape(Rectangle())
                        }
                        .buttonStyle(.borderless)
                        .accessibilityIdentifier("signin.retry")
                    }
                }
                .frame(maxWidth: .infinity)
                .task(id: phase == .active && model.shouldMaintainAppleLogin && model.windows.settingsOwner == nil) {
                    guard phase == .active, model.shouldMaintainAppleLogin, model.windows.settingsOwner == nil else { return }
                    await model.maintainAppleLogin()
                }
            } else if model.session != nil {
                ShoppingProgressButton(title: "Create group") {
                    open(.createGroup)
                }.disabled(!model.canCreateGroup)
                if let message = model.groupAccessMessage { Text(message).foregroundStyle(.textSecondary) }
            }
        } else if model.groupsAreVerified && model.group == nil {
            SharedGroupSelector(viewModel: model)
        }
    }
}

struct ShoppingCreateGroupSheet: View {
    @Bindable var model: SharedShoppingViewModel
    @Environment(\.dismiss) private var dismiss
    @State private var submitting = false

    var body: some View {
        ShoppingSheet(title: "Create group") {
            VStack(alignment: .leading, spacing: 16) {
                TextField("Group name", text: $model.groupName)
                    .textInputAutocapitalization(.sentences)
                    .textFieldStyle(.roundedBorder)
                    .disabled(!model.canCreateGroup)
                if let message = model.notice {
                    Text(message).foregroundStyle(.textSecondary)
                }
                ShoppingProgressButton(title: "Create group", busy: submitting) {
                    submitting = true
                    Task {
                        await model.createGroup()
                        submitting = false
                        if model.group != nil { dismiss() }
                    }
                }
                .disabled(submitting || !model.canCreateGroup || model.groupName.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)
            }
        }
        .interactiveDismissDisabled(submitting)
    }
}
