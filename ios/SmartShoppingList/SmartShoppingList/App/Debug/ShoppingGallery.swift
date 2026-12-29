#if DEBUG
import SwiftUI

/// Isolated components for #58. Every interaction is local to this preview.
struct ShoppingGallery: View {
    enum Route: String, Identifiable {
        case settings, review, editor
        var id: String { rawValue }
    }

    struct Product: Identifiable {
        let id: Int
        let name: String
        let amount: String?
    }

    static func products(_ count: Int) -> [Product] {
        let samples = [
            ("Leche", "2 litros"), ("Pan integral", nil), ("Manzanas", "1 kg"),
            ("Café molido", "250 g"), ("Aceite de oliva virgen extra de primera extracción", "2 garrafas de 5 litros cada una")
        ]
        return (0..<count).map { index in
            let sample = samples[index % samples.count]
            return Product(id: index, name: sample.0, amount: sample.1)
        }
    }

    @State var items = products(5)
    @State var selected: Set<Int> = []
    @State var messages: [ShoppingMessage] = []
    @State private var route: Route?
    @State private var text = ""
    @State private var editing = ""
    @State private var alternate = false
    @State private var switching = false
    @State private var hidden = false
    @State private var event: ShoppingFeedbackEvent?
    @State private var menu = false
    @Environment(\.accessibilityReduceMotion) private var reduced
    @Environment(\.dynamicTypeSize) private var size

    var body: some View {
        VStack(spacing: ShoppingGeometry.margin) {
            header
            ScrollView {
                ShoppingStoreSelector(name: alternate || items.isEmpty ? "Día Norte" : "Mercadona Centro", count: items.count) {
                    switching = true
                }
                .disabled(switching)
                .padding(.bottom, ShoppingGeometry.margin)
                if items.isEmpty {
                    if !messages.contains(.offline) {
                        Text("No pending products").foregroundStyle(.textSecondary).padding()
                    }
                } else {
                    rows
                }
            }
            .opacity(hidden ? 0 : 1)
            .offset(y: reduced || !hidden ? 0 : 6)
            controls.fixedSize(horizontal: false, vertical: true)
        }
        .task(id: switching) {
            guard switching else { return }
            if !reduced {
                withAnimation(ShoppingMotion.storeOut.animation(reduced: false)) { hidden = true }
                try? await Task.sleep(for: .milliseconds(ShoppingMotion.storeOut.milliseconds))
            }
            guard !Task.isCancelled else { return }
            alternate.toggle()
            withAnimation(ShoppingMotion.storeIn.animation(reduced: reduced)) { hidden = false }
            switching = false
        }
        .padding(.horizontal, ShoppingGeometry.margin)
        .frame(maxWidth: 850).frame(maxWidth: .infinity)
        .foregroundStyle(.textPrimary).background(.canvas)
        .shoppingFeedback(event)
        .sheet(item: $route) { destination in
            switch destination {
            case .settings:
                ShoppingSheet(title: "Settings") {
                    VStack(spacing: 0) {
                        ShoppingSettingsRow(title: "My account", icon: "person", subtitle: "Apple Account",
                                            showsIcons: !size.isAccessibilitySize) { route = nil }
                        Divider()
                        ShoppingSettingsRow(title: "Subscription", icon: "star",
                                            showsIcons: !size.isAccessibilitySize) { route = nil }
                    }.shoppingCard()
                }
            case .editor:
                ShoppingSheet(title: "Edit product") {
                    VStack(spacing: 16) {
                        TextField("Name", text: $editing).font(.body.weight(.medium)).padding().shoppingCard()
                        ShoppingProgressButton(title: "Save") { route = nil }.frame(maxWidth: 440)
                    }
                }
            case .review:
                ShoppingSheet(title: "Review") {
                    VStack(spacing: 16) {
                        Text(verbatim: "Mercadona Centro").font(.headline)
                        Text(verbatim: text.isEmpty ? "Leche" : text)
                        ShoppingProgressButton(title: "Add products") { route = nil }.frame(maxWidth: 440)
                    }
                }
            }
        }
    }

    private var header: some View {
        ZStack {
            Text(verbatim: alternate ? "Familia" : "Casa").shoppingHeading()
                .accessibilityAddTraits(.isHeader)
            HStack(spacing: 0) {
                Button { route = .settings } label: { Label("Settings", systemImage: "gearshape").shoppingSymbol() }
                Spacer()
                Button { route = .review } label: {
                    HStack(spacing: 3) {
                        Image(systemName: "doc.fill")
                        Text(1, format: .number).font(.subheadline.weight(.semibold))
                    }.shoppingSymbol()
                }.accessibilityLabel("Draft · \(1)")
                Button { messages = [.offline] } label: {
                    Label("Refresh", systemImage: "arrow.clockwise").shoppingSymbol()
                }
            }.labelStyle(.iconOnly).tint(.appPrimary)
        }
    }

    private var rows: some View {
        LazyVStack(spacing: 0) {
            ForEach(items) { item in
                let marked = selected.contains(item.id)
                ShoppingProductRow(name: item.name, quantity: item.amount, selected: marked,
                                   modified: marked && item.id == 1) {
                    if marked {
                        selected.remove(item.id)
                    } else if selected.count < 50 {
                        selected.insert(item.id)
                    } else {
                        if event?.signal != .blockedAction { event = .init(id: UUID(), signal: .blockedAction) }
                        return
                    }
                    event = .init(id: UUID(), signal: .selection)
                } edit: {
                    editing = item.name
                    route = .editor
                }
                .contextMenu {
                    Button("Edit product") {
                        editing = item.name
                        route = .editor
                    }
                }
                if let next = items.first(where: { $0.id > item.id }), selected.contains(next.id) == marked {
                    Divider().padding(.leading, 48)
                }
            }
        }.clipShape(RoundedRectangle(cornerRadius: ShoppingGeometry.radius))
    }

    private var controls: some View {
        VStack(alignment: .leading, spacing: ShoppingGeometry.gap) {
            if menu {
                Button("Add product", systemImage: "pencil") {
                    menu = false
                    editing = ""
                    route = .editor
                }.padding().shoppingFloatingSurface(menu: true)
            }
            ShoppingCommandBar(text: $text, selected: selected.count, message: ShoppingMessage.visible(in: messages),
                               compact: size >= .accessibility4) {
                menu.toggle()
            } dictate: {
                messages.append(.listening)
            } send: {
                route = .review
            } confirm: {
                items.removeAll { selected.contains($0.id) }
                selected.removeAll()
                event = .init(id: UUID(), signal: .purchase)
            } respond: { message in
                messages.removeAll { $0 == message }
            }
        }
    }
}

#Preview("Comprar · ES") {
    ShoppingGallery(selected: [0, 1, 2, 3]).environment(\.locale, Locale(identifier: "es")).preferredColorScheme(.light)
}

#Preview("Sin conexión · EN") {
    ShoppingGallery(messages: [.offline]).environment(\.locale, Locale(identifier: "en")).preferredColorScheme(.dark)
}

#Preview("Contraste claro · AX1") {
    ShoppingContrastPreview(dark: false)
}

#Preview("Contraste oscuro · AX5") {
    ShoppingContrastPreview(dark: true).preferredColorScheme(.dark)
}
#endif
