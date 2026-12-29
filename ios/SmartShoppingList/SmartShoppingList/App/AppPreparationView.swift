import SwiftUI

struct AppPreparationView: View {
    let state: AppBootstrap.State
    let retry: () -> Void
    var cancel: () -> Void = {}
    @State private var showsProgress = false
    @State private var retrying = false

    var body: some View {
        ScrollView {
            VStack(spacing: ShoppingGeometry.sectionGap) {
                if case .recovery(let reason) = state {
                    Text(reason == .cancelled ? "Setup paused" : "Couldn’t open Smart List")
                        .font(.title2.weight(.semibold))
                        .accessibilityAddTraits(.isHeader)
                    Text(recoveryMessage(reason))
                        .foregroundStyle(.textSecondary)
                    ShoppingProgressButton(title: "Retry", busy: retrying) {
                        guard !retrying else { return }
                        retrying = true
                        retry()
                    }
                    .frame(maxWidth: 440)
                } else if showsProgress {
                    ProgressView("Preparing the app…")
                    Button("Cancel", action: cancel)
                        .frame(minHeight: ShoppingGeometry.target)
                }
            }
            .foregroundStyle(.textPrimary)
            .multilineTextAlignment(.center)
            .frame(maxWidth: .infinity)
            .padding(ShoppingGeometry.margin)
        }
        .contentMargins(.vertical, 48)
        .background(.canvas)
        .task(id: state) {
            showsProgress = false
            retrying = false
            guard state == .resolving else { return }
            do {
                try await Task.sleep(for: .milliseconds(300))
                showsProgress = true
            } catch { return }
        }
    }

    private func recoveryMessage(_ reason: AppBootstrapError) -> LocalizedStringKey {
        switch reason {
        case .unavailable: "Check your connection. Your saved data is safe."
        case .cancelled: "Your saved data is safe."
        case .unverified, .unsupportedEnvironment, .configuration:
            "This installation couldn’t be verified. Your saved data is safe."
        }
    }
}

#Preview("Preparing") {
    AppPreparationView(state: .resolving, retry: {})
}

#Preview("Recovery") {
    AppPreparationView(state: .recovery(.unavailable), retry: {})
}

#Preview("Cancelled") {
    AppPreparationView(state: .recovery(.cancelled), retry: {})
}
