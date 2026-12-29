import Foundation

/// Character offsets belong to the immutable text captured before speech started.
struct DictationInsertion: Equatable {
    let text: String
    let range: Range<Int>

    init(_ transcript: String, in original: String, replacing selection: Range<Int>) {
        let start = min(max(selection.lowerBound, 0), original.count)
        let end = min(max(selection.upperBound, start), original.count)
        let prefix = String(original.prefix(start))
        let suffix = String(original.dropFirst(end))
        let phrase = transcript.trimmingCharacters(in: .whitespacesAndNewlines)
        func join(_ left: Character?, _ right: Character?) -> String {
            guard let left, let right, !left.isWhitespace, !right.isWhitespace,
                  !"([{¿¡".contains(left), !".,;:!?)]}".contains(right) else { return "" }
            return " "
        }
        guard !phrase.isEmpty else {
            text = original
            range = start..<start
            return
        }
        let before = prefix + join(prefix.last, phrase.first)
        text = before + phrase + join(phrase.last, suffix.first) + suffix
        range = before.count..<(before.count + phrase.count)
    }
}
