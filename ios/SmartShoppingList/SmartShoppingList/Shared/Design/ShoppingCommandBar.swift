import SwiftUI

struct ShoppingCommandBar: View {
    @Binding var text: String
    let selected: Int
    var busy = false
    var message: ShoppingMessage?
    var additionNotice: LocalizedStringResource?
    var dismissAddition: (() -> Void)?
    @Environment(\.homeFocus) private var homeFocus
    var compact = false
    var startsMediaSession = false
    var failedInput = false
    var allowMixedInput = false
    var cursor: Binding<TextSelection?>?
    var inputFocus: FocusState<Bool>.Binding?
    var reviewCount = 0
    var canConfirm = true
    var canAdd = true
    @State private var fallbackCursor: TextSelection?
    @FocusState private var fallbackFocus: Bool
    let add: () -> Void
    let dictate: () -> Void
    let send: () -> Void
    let confirm: () -> Void
    let respond: (ShoppingMessage) -> Void
    @Environment(\.accessibilityReduceMotion) private var reduced
    @Environment(\.accessibilityReduceTransparency) private var solid
    @Environment(\.colorSchemeContrast) private var contrast
    @Environment(\.dynamicTypeSize) private var size

    private var integrated: Bool {
        message?.persistent == true || compact || (solid && contrast == .increased && message?.persistent == true)
    }

    var body: some View {
        VStack(spacing: ShoppingGeometry.gap) {
            if let message, !integrated {
                notice(message)
                    .shoppingFloatingSurface(tint: message.tint, notice: true)
                    .transition(reduced ? .identity : .offset(y: 8).combined(with: .opacity))
            }
            VStack(spacing: ShoppingGeometry.gap) {
                if let message, integrated { notice(message) }
                ViewThatFits(in: .horizontal) {
                    if selected > 0 {
                        horizontalButton(short: false)
                        horizontalButton(short: true)
                        VStack(spacing: 4) {
                            sides {
                                Text(selected == 50 ? "50/50" : String(selected)).font(.headline)
                                    .frame(maxWidth: .infinity)
                                    .accessibilityLabel("Selected products · \(selected)")
                            }
                            ShoppingProgressButton(title: reviewCount > 0 ? "Review changes" : "Confirm", busy: busy, action: confirm)
                                .disabled(!canConfirm)
                                .accessibilityIdentifier("home.purchase")
                                .accessibilityLabel(reviewCount > 0 ? Text("Review changes · \(reviewCount)") : Text("Mark as bought · \(selected)"))
                        }
                    } else {
                        sides {
                            TextField("Add…", text: $text, selection: cursor ?? $fallbackCursor,
                                      prompt: Text("Add…").foregroundColor(.textTertiary), axis: .vertical)
                                .focused(inputFocus ?? $fallbackFocus)
                                .accessibilityLabel("Shopping text")
                                .accessibilityIdentifier("home.input")
                                .homeFocusTarget(.input, binding: homeFocus)
                                .lineLimit(1...(compact || size.isAccessibilitySize ? 2 : 4))
                                .frame(maxWidth: .infinity, minHeight: ShoppingGeometry.target, alignment: .leading)
                        }
                    }
                }
            }
            .padding(6)
            .shoppingFloatingSurface(tint: integrated ? message?.tint ?? .clear : .clear,
                                     notice: integrated && message != nil)
        }
        .onChange(of: message) { _, latest in
            if let latest, latest != .added {
                AccessibilityNotification.Announcement(String(localized: label(for: latest))).post()
            }
        }
        .animation((message == nil ? ShoppingMotion.noticeOut : .noticeIn).animation(reduced: reduced),
                   value: message)
        .animation(ShoppingMotion.selection.animation(reduced: reduced), value: selected)
    }

    private func label(for message: ShoppingMessage) -> LocalizedStringResource {
        if message == .added, let additionNotice { return additionNotice }
        return message.label
    }

    private func notice(_ message: ShoppingMessage) -> some View {
        ShoppingMessageView(message: message, title: label(for: message), dismiss: message == .added ? dismissAddition : nil) { respond(message) }
    }

    private func horizontalButton(short: Bool) -> some View {
        sides {
            let title: LocalizedStringKey = reviewCount > 0 ? "Review changes · \(reviewCount)" : selected == 50
                ? (short ? "Confirm · 50/50" : "Mark as bought · 50/50")
                : short ? "Confirm · \(selected)" : "Mark as bought · \(selected)"
            ShoppingProgressButton(title: title, busy: busy, action: confirm)
                .disabled(!canConfirm)
                .accessibilityIdentifier("home.purchase")
                .fixedSize(horizontal: true, vertical: false)
                .frame(maxWidth: .infinity)
                .accessibilityLabel(reviewCount > 0 ? Text("Review changes · \(reviewCount)") : Text("Mark as bought · \(selected)"))
                .contentTransition(reduced ? .identity : .numericText())
                .transition(reduced ? .identity : .modifier(active: ShoppingBarEntry(fraction: 0.75), identity: ShoppingBarEntry(fraction: 1)).combined(with: .opacity))
        }
    }

    private func sides<Center: View>(@ViewBuilder center: () -> Center) -> some View {
        HStack(spacing: 4) {
            Button(action: add) {
                Label("Add product", systemImage: "plus").shoppingSymbol()
            }
            .accessibilityIdentifier("home.plus")
            .disabled(!canAdd)
            center()
            if failedInput && selected == 0 {
                Button("Clear", systemImage: "xmark.circle.fill") { text = "" }
                    .buttonStyle(ShoppingIconButtonStyle())
            }
            if text.isEmpty || selected > 0 || allowMixedInput {
                Button(action: dictate) {
                    Label("Start dictation", systemImage: "mic").shoppingSymbol()
                }
                .accessibilityIdentifier("home.mic")
                .accessibilityAddTraits(startsMediaSession ? .startsMediaSession : [])
                .accessibilityHint(startsMediaSession
                    ? (UIDevice.current.userInterfaceIdiom == .phone
                        ? Text("Speak after the vibration.") : Text("Get ready to speak."))
                    : Text(""))
            }
            if !text.isEmpty && selected == 0 {
                Button(action: send) {
                    Label("Send", systemImage: "arrow.up.circle.fill").shoppingSymbol()
                }.accessibilityIdentifier("home.send")
                .accessibilityHint("Opens the review before adding products.")
            }
        }
        .labelStyle(.iconOnly)
        .tint(.appPrimary)
    }
}

private struct ShoppingBarEntry: ViewModifier {
    let fraction: CGFloat

    func body(content: Content) -> some View {
        content.scaleEffect(x: fraction, y: 1)
    }
}
