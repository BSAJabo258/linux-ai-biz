// The intelligence core on the Talk screen: what it shows comes only from real events.
// On the phone: each model call (thinking), each phone tool (its department lights), the
// microphone's real level, Jarvis's voice word by word, an answer or a failure. From the
// laptop, when it is set in Settings: its live activity feed (/api/activity: which department
// is working, read every second) and how many decisions wait (/api/state, read every 8 s).
// Both are read only; the key goes in a header, over https only.

import Foundation
#if canImport(FoundationNetworking)
import FoundationNetworking
#endif

public enum CoreEvent: Equatable, Sendable {
    case thinking, toolStart(String), toolDone(String), answered, failed
}

public enum CoreMood: String, Sendable, CaseIterable {
    case idle, listening, speaking, thinking, executing, coordinating, approval, delivered, error

    public var words: String {
        switch self {
        case .idle: return "Standby"
        case .listening: return "Listening"
        case .speaking: return "Speaking"
        case .thinking: return "Thinking"
        case .executing: return "Executing"
        case .coordinating: return "Coordinating"
        case .approval: return "Awaiting approval"
        case .delivered: return "Delivered"
        case .error: return "Diagnostic"
        }
    }
}

/// The departments around the core: the laptop's activity nodes, in a fixed ring.
public enum Departments {
    public static let ring: [(node: String, name: String)] = [
        ("chief", "Executive"), ("strategist", "Business dev"), ("researcher", "Research"),
        ("scout", "Scout lab"), ("producer", "Forge"), ("studio", "Studio"),
        ("publisher", "Marketing"), ("finance", "Finance"), ("compliance", "Quality"),
        ("memory", "Memory"), ("watchdog", "Watchdog"), ("godseye", "God's eye"),
        ("workstation", "Workstation"), ("models", "Models"), ("usage", "Usage"),
    ]
    /// The phone's own tools light the department they belong to.
    public static func node(forPhoneTool tool: String) -> String {
        switch tool {
        case "remember", "recall", "list_notes", "forget_note": return "memory"
        default: return "chief"
        }
    }
    public static func name(_ node: String) -> String {
        ring.first { $0.node == node }?.name ?? node
    }
}

/// Everything the core reads, and the one state it shows. Highest first: a fresh failure,
/// the microphone, Jarvis's voice, several departments, one department, thinking, decisions
/// waiting, a fresh answer, standby.
public struct CoreSignals: Equatable, Sendable {
    public var listening = false
    public var speaking = false
    public var thinking = false
    public var phoneTools: [String: String] = [:]      // node -> tool running on the phone
    public var laptopBusy: [String: String] = [:]      // node -> what the laptop says it does
    public var pending = 0
    public var flash: CoreMood?                         // .delivered or .error, for a moment
    public var flashUntil = Date.distantPast
    public var lastError = ""

    public init() {}

    public var busy: [String: String] {
        laptopBusy.filter { $0.key != "mind" }.merging(phoneTools) { a, _ in a }
    }

    public func mood(at now: Date = Date()) -> CoreMood {
        let fresh = now < flashUntil
        if fresh && flash == .error { return .error }
        if listening { return .listening }
        if speaking { return .speaking }
        if busy.count >= 2 { return .coordinating }
        if busy.count == 1 { return .executing }
        if thinking || laptopBusy["mind"] != nil { return .thinking }
        if pending > 0 { return .approval }
        if fresh && flash == .delivered { return .delivered }
        return .idle
    }

    /// One real event from the phone's conversation loop.
    public mutating func apply(_ e: CoreEvent, at now: Date = Date()) {
        switch e {
        case .thinking: thinking = true
        case .toolStart(let t): thinking = false; phoneTools[Departments.node(forPhoneTool: t)] = t
        case .toolDone(let t): phoneTools[Departments.node(forPhoneTool: t)] = nil
        case .answered:
            thinking = false; phoneTools = [:]
            flash = .delivered; flashUntil = now.addingTimeInterval(2.6)
        case .failed:
            thinking = false; phoneTools = [:]
            flash = .error; flashUntil = now.addingTimeInterval(3.5)
        }
    }

    /// What the words under the core say.
    public func detail(at now: Date = Date()) -> String {
        switch mood(at: now) {
        case .executing, .coordinating:
            return busy.sorted { $0.key < $1.key }
                .map { "\(Departments.name($0.key)): \($0.value)" }.joined(separator: " · ")
        case .thinking: return laptopBusy["mind"] ?? "Writing the answer"
        case .approval: return pending == 1 ? "1 decision waits for you on My laptop"
            : "\(pending) decisions wait for you on My laptop"
        case .error: return lastError
        case .listening: return "Speak now"
        default: return ""
        }
    }
}

// MARK: - the laptop's live feed

public struct ActivityEvent: Decodable, Equatable, Sendable {
    public var seq: Int
    public var node: String
    public var kind: String                 // start | progress | done | error
    public var text: String
}

public struct ActivityFeed: Decodable, Equatable, Sendable {
    public var seq: Int
    public var events: [ActivityEvent]
    public var busy: [String: String]

    public init(from d: Decoder) throws {
        let c = try d.container(keyedBy: K.self)
        seq = (try? c.decode(Int.self, forKey: .seq)) ?? 0
        events = (try? c.decode([ActivityEvent].self, forKey: .events)) ?? []
        busy = (try? c.decode([String: String].self, forKey: .busy)) ?? [:]
    }
    enum K: String, CodingKey { case seq, events, busy }
}

struct StateBrief: Decodable {
    var pending: Int
    init(from d: Decoder) throws {
        let c = try d.container(keyedBy: K.self)
        pending = (try? c.decode([JSONValue].self, forKey: .pending))?.count ?? 0
    }
    enum K: String, CodingKey { case pending }
}

public struct LaptopPulse: Sendable {
    let http: HTTP
    public init(http: HTTP = URLSessionHTTP()) { self.http = http }

    /// What happened on the laptop since `since`, and what is running now.
    public func activity(since: Int, address: String, key: String) async throws -> ActivityFeed {
        let data = try await get("/api/activity", address: address, key: key, query: since)
        do { return try JSONDecoder().decode(ActivityFeed.self, from: data) }
        catch { throw WorkstationError.unreadable }
    }

    /// How many decisions wait for the owner on the laptop.
    public func pending(address: String, key: String) async throws -> Int {
        let data = try await get("/api/state", address: address, key: key, query: nil)
        do { return try JSONDecoder().decode(StateBrief.self, from: data).pending }
        catch { throw WorkstationError.unreadable }
    }

    private func get(_ path: String, address: String, key: String, query since: Int?) async throws -> Data {
        guard let page = Laptop.page(address: address, key: key, path: path),
              var c = URLComponents(url: page, resolvingAgainstBaseURL: false),
              let k = c.queryItems?.first(where: { $0.name == "k" })?.value else {
            throw WorkstationError.noLaptop
        }
        c.queryItems = since.map { [URLQueryItem(name: "since", value: String($0))] }
        guard let url = c.url else { throw WorkstationError.noLaptop }
        var req = URLRequest(url: url, timeoutInterval: 10)
        req.setValue(k, forHTTPHeaderField: "X-Jarvis-Key")
        req.setValue("application/json", forHTTPHeaderField: "Accept")
        let (data, status) = try await http.send(req)
        if status == 401 || status == 403 { throw WorkstationError.wrongKey }
        guard status == 200 else { throw WorkstationError.unreachable(status) }
        return data
    }
}
