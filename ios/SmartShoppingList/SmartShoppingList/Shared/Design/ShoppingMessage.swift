import SwiftUI

enum ShoppingMessage: Equatable, Identifiable {
    case added, removed, offline, storageFailure, inaccessible, listening, interpreting

    var id: Self { self }

    var priority: Int {
        switch self {
        case .listening, .interpreting: 4
        case .storageFailure, .inaccessible: 3
        case .offline: 2
        case .removed: 1
        case .added: 0
        }
    }

    /// The caller retains pending incidents until resolved. Latest wins ties.
    static func visible(in messages: [Self]) -> Self? {
        messages.reversed().max { $0.priority < $1.priority }
    }

    var label: LocalizedStringResource {
        switch self {
        case .added: "Products added"
        case .removed: "Product removed"
        case .offline: "No connection"
        case .storageFailure: "Unsaved draft"
        case .inaccessible: "Draft unavailable"
        case .listening: "Dictating…"
        case .interpreting: "Interpreting…"
        }
    }

    var action: LocalizedStringKey {
        switch self {
        case .added: "View"
        case .removed: "Undo"
        case .offline, .storageFailure, .inaccessible: "Retry"
        case .listening, .interpreting: "Cancel"
        }
    }

    var tint: Color {
        switch self {
        case .offline: .warning
        case .storageFailure, .inaccessible: .danger
        default: .clear
        }
    }

    var persistent: Bool { self == .storageFailure || self == .inaccessible || self == .offline }
}
