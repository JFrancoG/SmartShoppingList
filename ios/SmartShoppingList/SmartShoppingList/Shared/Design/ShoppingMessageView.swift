import SwiftUI

struct ShoppingMessageView: View {
    let message: ShoppingMessage
    var title: LocalizedStringResource?
    var busy = false
    var dismiss: (() -> Void)?
    @AccessibilityFocusState(for: .voiceOver) private var resultFocused: Bool
    let action: () -> Void
    @Environment(\.accessibilityReduceMotion) private var reduced

    var body: some View {
        ViewThatFits(in: .horizontal) {
            HStack(spacing: ShoppingGeometry.gap) {
                label
                actions.fixedSize()
            }.fixedSize()
            VStack(spacing: ShoppingGeometry.gap) {
                label
                actions
            }
        }
        .foregroundStyle(.textPrimary)
        .padding(.horizontal, 12).padding(.vertical, 6)
        .accessibilityElement(children: .contain)
    }

    private var actions: some View {
        HStack(spacing: 8) {
            button
            if let dismiss {
                Button("Close", systemImage: "xmark", action: dismiss)
                    .buttonStyle(ShoppingIconButtonStyle()).labelStyle(.iconOnly)
                    .accessibilityIdentifier("addition.close")
            }
        }
    }

    private var label: some View {
        HStack {
            Group {
                switch message {
                case .offline: Image(systemName: "wifi.slash").foregroundStyle(.warning)
                case .storageFailure, .inaccessible: Image(systemName: "exclamationmark.triangle").foregroundStyle(.danger)
                case .removed: Image(systemName: "trash")
                case .added: Image(systemName: "checkmark")
                case .listening:
                    if !reduced { Image(systemName: "waveform").symbolEffect(.variableColor.iterative) }
                case .interpreting:
                    if !reduced { ProgressView() }
                }
            }.accessibilityHidden(true)
            VStack(alignment: .leading) {
                Text(title ?? message.label).fixedSize(horizontal: false, vertical: true)
                    .accessibilityFocused($resultFocused)
                    .task {
                        guard message == .added else { return }
                        do { try await Task.sleep(for: .milliseconds(350)) } catch { return }
                        resultFocused = true
                    }
                if message == .inaccessible {
                    Text("Original kept. New changes are not saved yet.").font(.footnote)
                }
            }
        }
    }

    @ViewBuilder private var button: some View {
        if message == .added {
            Button(action: action) {
                Text(message.action).font(.headline)
                    .padding(.horizontal, 14)
                    .frame(minWidth: 64, minHeight: ShoppingGeometry.target)
                    .foregroundStyle(.onPrimary)
                    .background(.purchaseFill, in: Capsule())
                    .contentShape(Capsule())
            }
            .buttonStyle(.plain)
            .accessibilityHint("Shows the added products and their stores.")
            .accessibilityIdentifier("addition.view")
        } else {
            ShoppingProgressButton(title: message.action, busy: busy, outlined: true, action: action)
        }
    }
}
