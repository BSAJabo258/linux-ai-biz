// The reusable core every Studio app is built from: records described by fields, kept on the
// phone (works offline), with totals, groups, upcoming dates, CSV export and reminders.

import Foundation

public enum FieldKind: String, Codable, Sendable {
    case text, longText, number, money, date, toggle, choice, photo
}

public struct FieldSpec: Codable, Sendable, Equatable, Identifiable {
    public var id: String
    public var label: String
    public var kind: FieldKind
    public var choices: [String]
    public init(_ id: String, _ label: String, _ kind: FieldKind = .text, choices: [String] = []) {
        self.id = id; self.label = label; self.kind = kind; self.choices = choices
    }
}

/// One saved item. Values are kept as text so any field set fits one store.
public struct Record: Codable, Sendable, Equatable, Identifiable {
    public var id: String
    public var created: Date
    public var values: [String: String]
    public init(id: String = UUID().uuidString, created: Date = Date(), values: [String: String] = [:]) {
        self.id = id; self.created = created; self.values = values
    }
    public subscript(_ key: String) -> String {
        get { values[key] ?? "" }
        set { values[key] = newValue }
    }
}

public enum Dates {
    static let fmt: DateFormatter = {
        let f = DateFormatter()
        f.calendar = Calendar(identifier: .gregorian)
        f.locale = Locale(identifier: "en_US_POSIX")
        f.dateFormat = "yyyy-MM-dd'T'HH:mm"
        return f
    }()
    public static func parse(_ s: String) -> Date? { fmt.date(from: s) }
    public static func text(_ d: Date) -> String { fmt.string(from: d) }
}

public struct RecordStore: Sendable {
    let file: URL
    public init(folder: URL, name: String) {
        file = folder.appendingPathComponent("\(name).json")
    }

    public func load() -> [Record] {
        guard let d = try? Data(contentsOf: file) else { return [] }
        let dec = JSONDecoder()
        dec.dateDecodingStrategy = .iso8601
        return (try? dec.decode([Record].self, from: d)) ?? []
    }

    public func save(_ records: [Record]) throws {
        let enc = JSONEncoder()
        enc.dateEncodingStrategy = .iso8601
        #if os(iOS)
        try enc.encode(records).write(to: file, options: [.atomic, .completeFileProtection])
        #else
        try enc.encode(records).write(to: file, options: .atomic)
        #endif
    }
}

public struct Summary: Sendable, Equatable {
    public var count: Int
    public var total: Double?
    public var groups: [(String, Int)]
    public var upcoming: [Record]
    public static func == (a: Summary, b: Summary) -> Bool {
        a.count == b.count && a.total == b.total && a.upcoming == b.upcoming
            && a.groups.map(\.0) == b.groups.map(\.0) && a.groups.map(\.1) == b.groups.map(\.1)
    }
}

public extension DemoSpec {
    func summary(_ records: [Record], now: Date) -> Summary {
        let total: Double? = amountField.map { f in
            records.reduce(0) { $0 + (Double($1[f]) ?? 0) }
        }
        var counts: [String: Int] = [:]
        if let g = groupField { for r in records { counts[r[g].isEmpty ? "None" : r[g], default: 0] += 1 } }
        let groups = counts.sorted { $0.value != $1.value ? $0.value > $1.value : $0.key < $1.key }
            .map { ($0.key, $0.value) }
        let upcoming = dateField.map { f in
            records.filter { (Dates.parse($0[f]) ?? .distantPast) >= now }
                .sorted { (Dates.parse($0[f]) ?? now) < (Dates.parse($1[f]) ?? now) }
        } ?? []
        return Summary(count: records.count, total: total, groups: groups, upcoming: upcoming)
    }

    /// The records as CSV, every field in order; quotes doubled, photos by file name.
    func csv(_ records: [Record]) -> String {
        func cell(_ s: String) -> String {
            s.contains(where: { ",\"\n".contains($0) }) ? "\"\(s.replacingOccurrences(of: "\"", with: "\"\""))\"" : s
        }
        let head = fields.map { cell($0.label) }.joined(separator: ",")
        let rows = records.map { r in fields.map { cell(r[$0.id]) }.joined(separator: ",") }
        return ([head] + rows).joined(separator: "\n") + "\n"
    }

    /// Reminders for records with a date still ahead: `reminderMinutes` before it.
    func reminders(_ records: [Record], now: Date) -> [(id: String, at: Date, title: String)] {
        guard let f = dateField, let lead = reminderMinutes else { return [] }
        return records.compactMap { r in
            guard let when = Dates.parse(r[f]) else { return nil }
            let at = when.addingTimeInterval(-Double(lead) * 60)
            guard at > now else { return nil }
            return ("studio.\(key).\(r.id)", at, "\(name): \(r[titleField])")
        }.sorted { $0.at < $1.at }
    }

    /// A record must have its title filled; numbers must be numbers; choices from the list.
    func problems(_ r: Record) -> [String] {
        var out: [String] = []
        if r[titleField].trimmingCharacters(in: .whitespaces).isEmpty {
            out.append("\(fields.first { $0.id == titleField }?.label ?? "Title") is empty")
        }
        for f in fields where !r[f.id].isEmpty {
            if [.number, .money].contains(f.kind), Double(r[f.id]) == nil { out.append("\(f.label) must be a number") }
            if f.kind == .choice, !f.choices.contains(r[f.id]) { out.append("\(f.label) must be one of the choices") }
            if f.kind == .date, Dates.parse(r[f.id]) == nil { out.append("\(f.label) is not a date") }
        }
        return out
    }
}
