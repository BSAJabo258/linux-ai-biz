// The Career app's core: what the laptop's tracker says (GET /api/learn, src/bau/learn.py
// phone_view), the reminders that follow from it, and the owner's notebook pages with their
// review dates. Plain Foundation: no screens here, so it is tested on Linux.

import Foundation
#if canImport(FoundationNetworking)
import FoundationNetworking
#endif

// MARK: - what the laptop sends

public struct Opportunity: Codable, Sendable, Identifiable, Equatable {
    public var id: String
    public var org: String
    public var title: String
    public var category: String
    public var status: String
    public var link: String
    public var deadline: String
    public var start: String
    public var location: String
    public var workMode: String
    public var pay: String
    public var payKind: String
    public var required: String
    public var documents: String
    public var eligibility: String
    public var nextAction: String
    public var verified: String
    public var conflicts: String

    enum CodingKeys: String, CodingKey {
        case id, org, title, category, status, link, deadline, start, location, pay, required
        case documents, eligibility, verified, conflicts
        case workMode = "work_mode", payKind = "pay_kind", nextAction = "next_action"
    }

    public init(from d: Decoder) throws {
        let c = try d.container(keyedBy: CodingKeys.self)
        func s(_ k: CodingKeys) -> String { (try? c.decode(String.self, forKey: k)) ?? "" }
        id = s(.id); org = s(.org); title = s(.title); category = s(.category)
        status = s(.status); link = s(.link); deadline = s(.deadline); start = s(.start)
        location = s(.location); workMode = s(.workMode); pay = s(.pay); payKind = s(.payKind)
        required = s(.required); documents = s(.documents); eligibility = s(.eligibility)
        nextAction = s(.nextAction); verified = s(.verified); conflicts = s(.conflicts)
    }

    public init(id: String, org: String = "", title: String = "", status: String = "NEW",
                deadline: String = "", nextAction: String = "", category: String = "job") {
        self.id = id; self.org = org; self.title = title; self.status = status
        self.deadline = deadline; self.nextAction = nextAction; self.category = category
        link = ""; start = ""; location = ""; workMode = ""; pay = ""; payKind = ""
        required = ""; documents = ""; eligibility = ""; verified = ""; conflicts = ""
    }

    /// Finished one way or another: no reminders, shown last.
    public var isClosed: Bool { ["CLOSED", "NOT A FIT", "REJECTED", "ACCEPTED"].contains(status) }

    /// A course is not a job, a cloud credit is not cash: said in words on every card.
    public var kindLabel: String {
        switch category {
        case "job": return "Job"
        case "paid-pathway": return "Paid pathway"
        case "free-training": return "Free training (not a job)"
        case "business-resource": return "Business resource (not cash)"
        default: return category.isEmpty ? "Unsorted" : category
        }
    }

    public func daysLeft(from today: Date, calendar: Calendar = .current) -> Int? {
        guard let due = Day.parse(deadline) else { return nil }
        return calendar.dateComponents([.day], from: calendar.startOfDay(for: today),
                                       to: calendar.startOfDay(for: due)).day
    }
}

public struct Topic: Codable, Sendable, Identifiable, Equatable {
    public var id: String
    public var title: String
    public var goal: String
    public var practice: String
    public var done: Bool
    public var lesson: String
}

public struct LearnStatus: Codable, Sendable, Equatable {
    public struct Next: Codable, Sendable, Equatable { public var id, title, goal: String }
    public var topicsDone: Int
    public var topicsTotal: Int
    public var next: Next?
    enum CodingKeys: String, CodingKey {
        case next, topicsDone = "topics_done", topicsTotal = "topics_total"
    }
}

public struct Snapshot: Codable, Sendable, Equatable {
    public var today: String
    public var status: LearnStatus
    public var opportunities: [Opportunity]
    public var statuses: [String]
    public var topics: [Topic]

    /// Open ones, nearest deadline first; those with no date after; closed ones last.
    public func board(today: Date) -> [Opportunity] {
        opportunities.sorted { a, b in
            if a.isClosed != b.isClosed { return !a.isClosed }
            switch (a.daysLeft(from: today), b.daysLeft(from: today)) {
            case let (x?, y?): return x < y
            case (_?, nil): return true
            case (nil, _?): return false
            default: return a.title < b.title
            }
        }
    }

    /// The most urgent open opportunity with a date still ahead.
    public func mostUrgent(today: Date) -> Opportunity? {
        board(today: today).first { !$0.isClosed && ($0.daysLeft(from: today) ?? -1) >= 0 }
    }
}

public enum Day {
    public static func parse(_ s: String) -> Date? {
        let f = DateFormatter()
        f.calendar = Calendar(identifier: .gregorian)
        f.locale = Locale(identifier: "en_US_POSIX")
        f.timeZone = .current
        f.dateFormat = "yyyy-MM-dd"
        return f.date(from: s)
    }
}

// MARK: - talking to the laptop

public protocol HTTP: Sendable {
    func send(_ request: URLRequest) async throws -> (Data, Int)
}

public struct URLSessionHTTP: HTTP {
    public init() {}
    public func send(_ request: URLRequest) async throws -> (Data, Int) {
        let (data, response) = try await URLSession.shared.data(for: request)
        return (data, (response as? HTTPURLResponse)?.statusCode ?? 0)
    }
}

public enum CareerError: Error, Equatable, CustomStringConvertible {
    case noLaptop, wrongKey, unreachable(Int), unreadable, refused(String)
    public var description: String {
        switch self {
        case .noLaptop: return "Set the laptop's https address and Jarvis key in Settings."
        case .wrongKey: return "The laptop refused the key. Check it with bau jarvis url."
        case .unreachable(let s): return "The laptop answered \(s). Is Jarvis running?"
        case .unreadable: return "The laptop's answer could not be read."
        case .refused(let why): return why
        }
    }
}

public struct CareerClient: Sendable {
    let http: HTTP
    public init(http: HTTP = URLSessionHTTP()) { self.http = http }

    /// https only and a real key; the key travels in a header, never in the address.
    public static func endpoint(address: String, key: String, path: String) -> (URL, String)? {
        guard var c = URLComponents(string: address.trimmingCharacters(in: .whitespaces)),
              c.scheme == "https", let host = c.host, !host.isEmpty else { return nil }
        let k = key.isEmpty ? (c.queryItems?.first { $0.name == "k" }?.value ?? "") : key
        guard k.count >= 16, k.allSatisfy({ $0.isLetter || $0.isNumber || $0 == "-" || $0 == "_" })
        else { return nil }
        c.path = path
        c.queryItems = nil
        c.fragment = nil
        guard let url = c.url else { return nil }
        return (url, k)
    }

    func request(_ address: String, _ key: String, _ path: String, body: Data? = nil)
        async throws -> Data {
        guard let (url, k) = Self.endpoint(address: address, key: key, path: path) else {
            throw CareerError.noLaptop
        }
        var req = URLRequest(url: url, timeoutInterval: 20)
        req.setValue(k, forHTTPHeaderField: "X-Jarvis-Key")
        req.setValue("application/json", forHTTPHeaderField: "Accept")
        if let body {
            req.httpMethod = "POST"
            req.httpBody = body
            req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        }
        let (data, status) = try await http.send(req)
        if status == 401 || status == 403 { throw CareerError.wrongKey }
        guard status == 200 else { throw CareerError.unreachable(status) }
        return data
    }

    public func fetch(address: String, key: String) async throws -> Snapshot {
        let data = try await request(address, key, "/api/learn")
        do { return try JSONDecoder().decode(Snapshot.self, from: data) }
        catch { throw CareerError.unreadable }
    }

    /// Change one record's status on the laptop; everything else is changed there.
    public func setStatus(_ id: String, _ status: String, address: String, key: String)
        async throws {
        let body = try JSONSerialization.data(withJSONObject: ["id": id, "status": status])
        let data = try await request(address, key, "/api/learn/opp", body: body)
        let obj = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any]
        if let why = obj?["error"] as? String { throw CareerError.refused(why) }
    }
}

// MARK: - reminders

public struct Reminder: Sendable, Equatable {
    public var id: String
    public var date: Date
    public var title: String
    public var body: String
}

public enum Reminders {
    /// Days before a deadline the phone speaks up, and the hour it does.
    public static let before = [7, 2, 1, 0]
    public static let hour = 9
    public static let limit = 60          // iOS keeps at most 64 pending; leave room

    /// Every reminder still ahead: each open deadline 7, 2 and 1 days before and on the day,
    /// and each notebook page's review days. Soonest first, at most `limit`.
    public static func plan(_ snap: Snapshot?, pages: [Page], now: Date,
                            calendar: Calendar = .current) -> [Reminder] {
        var out: [Reminder] = []
        func at(_ day: Date, _ hour: Int) -> Date? {
            calendar.date(bySettingHour: hour, minute: 0, second: 0, of: day)
        }
        for o in snap?.opportunities ?? [] where !o.isClosed {
            guard let due = Day.parse(o.deadline) else { continue }
            for d in before {
                guard let day = calendar.date(byAdding: .day, value: -d, to: due),
                      let when = at(day, d == 0 ? 8 : hour), when > now else { continue }
                let lead = d == 0 ? "Due TODAY" : d == 1 ? "Due tomorrow" : "Due in \(d) days"
                out.append(Reminder(id: "career.opp.\(o.id).\(d)", date: when,
                                    title: "\(lead): \(o.org)",
                                    body: "\(o.title). Next: \(o.nextAction)"))
            }
        }
        for p in pages {
            for (i, day) in p.reviewDays(calendar: calendar).enumerated() {
                guard let when = at(day, hour + 9), when > now else { continue }
                out.append(Reminder(id: "career.review.\(p.id).\(i)", date: when,
                                    title: "Review: \(p.title)",
                                    body: "Close the notebook and explain it from memory."))
            }
        }
        return Array(out.sorted { $0.date < $1.date }.prefix(limit))
    }
}

// MARK: - the notebook

/// One notebook page in the owner's format; the paper notebook stays the real one.
public struct Page: Codable, Sendable, Identifiable, Equatable {
    public var id: String
    public var created: Date
    public var title: String
    public var purpose = ""
    public var vocabulary = ""
    public var explanation = ""
    public var demonstration = ""
    public var attempt = ""
    public var mistakes = ""
    public var connection = ""
    public var recall = ""
    public var next = ""
    public var reviewed: Int = 0          // review rounds done (next day, 3 days, a week)

    public init(id: String = UUID().uuidString, created: Date = Date(), title: String) {
        self.id = id; self.created = created; self.title = title
    }

    public static let spacing = [1, 3, 7]

    /// The days to review this page again: the next day, three days on, a week on.
    public func reviewDays(calendar: Calendar = .current) -> [Date] {
        Self.spacing.dropFirst(reviewed).compactMap {
            calendar.date(byAdding: .day, value: $0, to: calendar.startOfDay(for: created))
        }
    }

    public func reviewDue(on today: Date, calendar: Calendar = .current) -> Bool {
        guard let next = reviewDays(calendar: calendar).first else { return false }
        return calendar.startOfDay(for: today) >= next
    }
}

public struct Notebook: Sendable {
    let file: URL
    public init(file: URL) { self.file = file }

    public func load() -> [Page] {
        guard let d = try? Data(contentsOf: file) else { return [] }
        let dec = JSONDecoder()
        dec.dateDecodingStrategy = .iso8601
        return (try? dec.decode([Page].self, from: d)) ?? []
    }

    public func save(_ pages: [Page]) throws {
        let enc = JSONEncoder()
        enc.dateEncodingStrategy = .iso8601
        #if os(iOS)
        try enc.encode(pages).write(to: file, options: [.atomic, .completeFileProtection])
        #else
        try enc.encode(pages).write(to: file, options: .atomic)
        #endif
    }
}
