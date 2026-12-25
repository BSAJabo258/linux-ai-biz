// The Workstation tab: the laptop's AI workstation, live, drawn natively on the phone. It
// reads GET /api/workstation from the laptop's Jarvis (src/bau/workstation.py view_from)
// with the key in the X-Jarvis-Key header, over https only. Read-only: assigning work,
// suspending workers and approvals stay on the full workstation page, which the tab opens.

import Foundation
#if canImport(FoundationNetworking)
import FoundationNetworking
#endif

public struct WorkstationPace: Decodable, Sendable, Equatable {
    public var doneToday: Int
    enum CodingKeys: String, CodingKey { case doneToday = "done_today" }
    public init(from d: Decoder) throws {
        let c = try d.container(keyedBy: CodingKeys.self)
        doneToday = (try? c.decode(Int.self, forKey: .doneToday)) ?? 0
    }
    public init(doneToday: Int) { self.doneToday = doneToday }
}

public struct Worker: Decodable, Sendable, Identifiable, Equatable {
    public var id: String
    public var name: String
    public var role: String
    public var health: Double
    public var mood: String
    public var status: String
    public var generation: Int
    public var tasks: [String]
    public var pace: WorkstationPace
    public var suspended: Bool

    enum CodingKeys: String, CodingKey {
        case id, name, role, health, mood, status, generation, tasks, pace, suspended
    }

    public init(from d: Decoder) throws {
        let c = try d.container(keyedBy: CodingKeys.self)
        role = (try? c.decode(String.self, forKey: .role)) ?? "worker"
        id = (try? c.decode(String.self, forKey: .id)) ?? role
        name = (try? c.decode(String.self, forKey: .name)) ?? role
        health = (try? c.decode(Double.self, forKey: .health)) ?? 0
        mood = (try? c.decode(String.self, forKey: .mood)) ?? ""
        status = (try? c.decode(String.self, forKey: .status)) ?? ""
        generation = (try? c.decode(Int.self, forKey: .generation)) ?? 1
        tasks = (try? c.decode([String].self, forKey: .tasks)) ?? []
        pace = (try? c.decode(WorkstationPace.self, forKey: .pace)) ?? WorkstationPace(doneToday: 0)
        // the laptop sends {} when not suspended, a {by, why, at} object when it is
        let s = try? c.decode([String: JSONValue].self, forKey: .suspended)
        suspended = !(s ?? [:]).isEmpty
    }

    /// Health as 0...1 whether the laptop counts 0-1 or 0-100.
    public var healthFraction: Double {
        let h = health > 1 ? health / 100 : health
        return min(max(h, 0), 1)
    }
}

public struct WorkTask: Decodable, Sendable, Identifiable, Equatable {
    public var id: String
    public var role: String
    public var objective: String
    public var kind: String
    public var state: String
    public var deadline: String

    enum CodingKeys: String, CodingKey { case id, role, objective, kind, state, deadline }

    public init(from d: Decoder) throws {
        let c = try d.container(keyedBy: CodingKeys.self)
        id = (try? c.decode(String.self, forKey: .id)) ?? UUID().uuidString
        role = (try? c.decode(String.self, forKey: .role)) ?? ""
        objective = (try? c.decode(String.self, forKey: .objective)) ?? ""
        kind = (try? c.decode(String.self, forKey: .kind)) ?? ""
        state = (try? c.decode(String.self, forKey: .state)) ?? ""
        deadline = (try? c.decode(String.self, forKey: .deadline)) ?? ""
    }

    /// Work the owner has to look at: approval, review or a held task.
    public var needsOwner: Bool {
        ["waiting_owner", "review", "held", "needs_owner"].contains(state)
    }
}

public struct WorkstationSnapshot: Decodable, Sendable, Equatable {
    public var workers: [Worker]
    public var tasks: [WorkTask]
    public var doneToday: Int
    public var delivered: Int

    enum CodingKeys: String, CodingKey { case workers, tasks, doneToday = "done_today", outbox }

    public init(from d: Decoder) throws {
        let c = try d.container(keyedBy: CodingKeys.self)
        workers = (try? c.decode([Worker].self, forKey: .workers)) ?? []
        tasks = (try? c.decode([WorkTask].self, forKey: .tasks)) ?? []
        doneToday = (try? c.decode(Int.self, forKey: .doneToday)) ?? 0
        delivered = (try? c.decode(Int.self, forKey: .outbox)) ?? 0
    }

    public var waitingOnOwner: [WorkTask] { tasks.filter(\.needsOwner) }
    public func tasks(for w: Worker) -> [WorkTask] { tasks.filter { $0.role == w.role } }
}

/// Any JSON value, only so that odd fields never break the decode.
public enum JSONValue: Decodable, Sendable, Equatable {
    case s(String), n(Double), b(Bool), a([JSONValue]), o([String: JSONValue]), null
    public init(from d: Decoder) throws {
        let c = try d.singleValueContainer()
        if c.decodeNil() { self = .null }
        else if let v = try? c.decode(Bool.self) { self = .b(v) }
        else if let v = try? c.decode(Double.self) { self = .n(v) }
        else if let v = try? c.decode(String.self) { self = .s(v) }
        else if let v = try? c.decode([JSONValue].self) { self = .a(v) }
        else { self = .o(try c.decode([String: JSONValue].self)) }
    }
}

public enum WorkstationError: Error, Equatable, CustomStringConvertible {
    case noLaptop, wrongKey, unreachable(Int), unreadable
    public var description: String {
        switch self {
        case .noLaptop: return "Set the laptop's https address and key in Settings."
        case .wrongKey: return "The laptop refused the key. Check it with bau jarvis url."
        case .unreachable(let s): return "The laptop answered \(s). Is Jarvis running?"
        case .unreadable: return "The laptop's answer could not be read."
        }
    }
}

public struct WorkstationClient: Sendable {
    let http: HTTP
    public init(http: HTTP = URLSessionHTTP()) { self.http = http }

    /// The API address and key for what the owner set; nil unless https and a valid key.
    public static func endpoint(address: String, key: String) -> (URL, String)? {
        guard let page = Laptop.page(address: address, key: key, path: "/api/workstation"),
              var c = URLComponents(url: page, resolvingAgainstBaseURL: false),
              let k = c.queryItems?.first(where: { $0.name == "k" })?.value else { return nil }
        c.queryItems = nil                      // the key goes in a header, not the address
        guard let url = c.url else { return nil }
        return (url, k)
    }

    public func fetch(address: String, key: String) async throws -> WorkstationSnapshot {
        guard let (url, k) = Self.endpoint(address: address, key: key) else {
            throw WorkstationError.noLaptop
        }
        var req = URLRequest(url: url, timeoutInterval: 20)
        req.setValue(k, forHTTPHeaderField: "X-Jarvis-Key")
        req.setValue("application/json", forHTTPHeaderField: "Accept")
        let (data, status) = try await http.send(req)
        if status == 401 || status == 403 { throw WorkstationError.wrongKey }
        guard status == 200 else { throw WorkstationError.unreachable(status) }
        do { return try JSONDecoder().decode(WorkstationSnapshot.self, from: data) }
        catch { throw WorkstationError.unreadable }
    }
}
