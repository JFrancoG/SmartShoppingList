import SwiftUI

struct ShoppingMessageView: View {
    let message: ShoppingMessage
    var busy = false
    let action: () -> Void
    @Environment(\.accessibilityReduceMotion) private var reduced

    var body: some View {
        ViewThatFits(in: .horizontal) {
            HStack(spacing: ShoppingGeometry.gap) {
                label
                button.fixedSize()
            }.fixedSize()
            VStack(spacing: ShoppingGeometry.gap) {
                label
                button
            }
        }
        .foregroundStyle(.textPrimary)
        .padding(.horizontal, 12).padding(.vertical, 6)
        .accessibilityElement(children: .contain)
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
                Text(message.label).fixedSize(horizontal: false, vertical: true)
                if message == .inaccessible {
                    Text("Original kept. New changes are not saved yet.").font(.footnote)
                }
            }
        }
    }

    private var button: some View {
        ShoppingProgressButton(title: message.action, busy: busy, outlined: true, action: action)
    }
}
