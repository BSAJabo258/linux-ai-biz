// The mansion floor (the owner's ask 2026-12-26: "i wanna see those ai ladies working and
// creating income; the floor is the full-screen iPhone application; I control Jarvis from there
// and accept and review work"). An original night-time mansion seen from above, cut open so every
// room shows, in the operations world's palette (docs/visual/VISUAL_ART_DIRECTION.md). Each
// assistant stands in the room her latest real job puts her in and moves only when that job
// changes; the money is the ledger's money kept; the cards are the ones waiting on the laptop.
// All of it comes from the laptop's Jarvis (GET /api/mansion, src/bau/world.py `mansion`).
// Accept and Not now go back through /api/confirm, the same click as on the laptop's page.

import Foundation
#if canImport(FoundationNetworking)
import FoundationNetworking
#endif

public struct MansionAgent: Decodable, Sendable, Equatable, Identifiable {
    public var name: String
    public var look: String
    public var room: String
    public var state: String
    public var pose: String
    public var health: Int?
    public var task: String?
    public var quiet_minutes: Int?
    public var id: String { name }

    /// Her animation on the sprite sheet, from her real state only.
    public var animation: String {
        switch pose {
        case "working": return "work"
        case "waiting": return "wait"
        case "done": return "done"
        default: return room == "repair" ? "blocked" : "idle"      // Stopped: her job failed
        }
    }

    public init(name: String, look: String, room: String, state: String, pose: String = "idle",
                health: Int? = nil, task: String? = nil, quiet_minutes: Int? = nil) {
        self.name = name; self.look = look; self.room = room; self.state = state; self.pose = pose
        self.health = health; self.task = task; self.quiet_minutes = quiet_minutes
    }
}

public struct MansionCard: Decodable, Sendable, Equatable, Identifiable {
    public var id: String
    public var tool: String
    public var summary: String
    public var form: [JSONValue]?

    /// A card with boxes to fill (an audience, a price) is answered on the laptop's page; the
    /// phone shows it and opens My laptop, it never fills an owner-only choice itself.
    public var needsLaptop: Bool { !(form ?? []).isEmpty }
}

public struct MansionIncome: Decodable, Sendable, Equatable {
    public var today_usd: Double = 0
    public var week_usd: Double = 0
    public var all_usd: Double = 0
    public var by_channel: [String: Double] = [:]
    public init() {}
}

public struct MansionMoney: Decodable, Sendable, Equatable {
    public var ready: Int?
    public var of: Int?
    public var next: String?
}

public struct MansionRoom: Decodable, Sendable, Equatable {
    public var id: String
    public var name: String
    public var who: String
}

public struct MansionSnapshot: Decodable, Sendable, Equatable {
    public var at: String = ""
    public var rooms: [MansionRoom] = []
    public var agents: [MansionAgent] = []
    public var hold: String?
    public var problems: [String] = []
    public var pending: [MansionCard] = []
    public var income = MansionIncome()
    public var money: MansionMoney?
    public init() {}
}

/// Where each room sits in the mansion, in floor tiles (12 wide, 10 deep). Pure numbers, so the
/// layout is tested on Linux and drawn by the app.
public enum Mansion {
    public static let width = 12, depth = 10

    public struct Plot: Sendable, Equatable {
        public let id: String, col: Int, row: Int, w: Int, h: Int
        public let label: String
        public let rgb: (Int, Int, Int)
        public static func == (a: Plot, b: Plot) -> Bool { a.id == b.id }
    }

    /// The rooms, back to front. Colours are the world's (the art direction's table); the pool
    /// deck is the building's own, so it holds no one and never signals work.
    public static let plots: [Plot] = [
        Plot(id: "research", col: 0, row: 0, w: 4, h: 3, label: "Library", rgb: (63, 214, 255)),
        Plot(id: "hq", col: 4, row: 0, w: 4, h: 4, label: "Grand Hall · Jarvis", rgb: (120, 160, 255)),
        Plot(id: "studio", col: 8, row: 0, w: 4, h: 3, label: "Creative Studio", rgb: (255, 110, 200)),
        Plot(id: "forge", col: 0, row: 3, w: 4, h: 3, label: "Forge", rgb: (255, 140, 40)),
        Plot(id: "innovation", col: 4, row: 4, w: 4, h: 2, label: "Workshop", rgb: (169, 139, 255)),
        Plot(id: "testing", col: 8, row: 3, w: 4, h: 3, label: "Testing Lab", rgb: (70, 242, 164)),
        Plot(id: "finance", col: 0, row: 6, w: 3, h: 2, label: "Finance Office", rgb: (255, 207, 77)),
        Plot(id: "market", col: 3, row: 6, w: 3, h: 2, label: "Market", rgb: (80, 220, 200)),
        Plot(id: "approvals", col: 6, row: 6, w: 3, h: 2, label: "Your Review", rgb: (255, 179, 64)),
        Plot(id: "repair", col: 9, row: 6, w: 3, h: 2, label: "Stopped", rgb: (255, 77, 94)),
        Plot(id: "delivery", col: 0, row: 8, w: 6, h: 2, label: "Delivered", rgb: (140, 200, 90)),
        Plot(id: "pool", col: 6, row: 8, w: 6, h: 2, label: "Pool Deck", rgb: (60, 140, 255)),
    ]

    public static func plot(_ room: String) -> Plot {
        plots.first { $0.id == room } ?? plots[1]          // an unknown room: the Grand Hall
    }

    /// Her spot in tiles (fractions allowed): spread across her room, in arrival order.
    public static func spot(room: String, index: Int, count: Int) -> (x: Double, y: Double) {
        let p = plot(room)
        let n = max(count, 1)
        let cols = min(n, max(p.w - 1, 1))
        let rows = (n + cols - 1) / cols
        let c = index % cols, r = index / cols
        let x = Double(p.col) + Double(p.w) * (Double(c) + 1) / Double(cols + 1)
        let y = Double(p.row) + Double(p.h) * (Double(r) + 1) / Double(rows + 1)
        return (x, y)
    }

    /// Every assistant's spot, grouped by room in the order the laptop sent them.
    public static func spots(_ agents: [MansionAgent]) -> [String: (x: Double, y: Double)] {
        var out: [String: (x: Double, y: Double)] = [:]
        let byRoom = Dictionary(grouping: agents, by: { plot($0.room).id })
        for (room, list) in byRoom {
            for (i, a) in list.enumerated() { out[a.name] = spot(room: room, index: i, count: list.count) }
        }
        return out
    }

    /// Tiles to screen points, isometric 2:1 (the world's camera), origin at the back corner.
    public static func iso(x: Double, y: Double, tile: Double) -> (x: Double, y: Double) {
        ((x - y) * tile / 2, (x + y) * tile / 4)
    }

    public static func dollars(_ v: Double) -> String {
        v >= 1000 ? String(format: "$%.1fk", v / 1000) : String(format: "$%.2f", v)
    }
}

public struct MansionClient: Sendable {
    let http: HTTP
    public init(http: HTTP = URLSessionHTTP()) { self.http = http }

    private func request(_ address: String, _ key: String, _ path: String) throws -> URLRequest {
        guard let page = Laptop.page(address: address, key: key, path: path),
              var c = URLComponents(url: page, resolvingAgainstBaseURL: false),
              let k = c.queryItems?.first(where: { $0.name == "k" })?.value else {
            throw WorkstationError.noLaptop
        }
        c.queryItems = nil                          // the key goes in a header, not the address
        guard let url = c.url else { throw WorkstationError.noLaptop }
        var req = URLRequest(url: url, timeoutInterval: 30)
        req.setValue(k, forHTTPHeaderField: "X-Jarvis-Key")
        req.setValue("application/json", forHTTPHeaderField: "Accept")
        return req
    }

    public func fetch(address: String, key: String) async throws -> MansionSnapshot {
        let (data, status) = try await http.send(try request(address, key, "/api/mansion"))
        if status == 401 || status == 403 { throw WorkstationError.wrongKey }
        guard status == 200 else { throw WorkstationError.unreachable(status) }
        do { return try JSONDecoder().decode(MansionSnapshot.self, from: data) }
        catch { throw WorkstationError.unreadable }
    }

    /// The owner's Accept (approve true) or Not now on one card, as a click on the laptop.
    public func answer(address: String, key: String, card: String, approve: Bool) async throws {
        var req = try request(address, key, "/api/confirm")
        req.httpMethod = "POST"
        req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        req.httpBody = try JSONSerialization.data(withJSONObject: ["id": card, "approve": approve])
        let (_, status) = try await http.send(req)
        if status == 401 || status == 403 { throw WorkstationError.wrongKey }
        guard status == 200 else { throw WorkstationError.unreachable(status) }
    }
}
