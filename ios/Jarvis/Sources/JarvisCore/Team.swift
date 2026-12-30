// The team as the app (the owner, 2026-12-26: the AI assistants are the whole application, full
// screen): Jarvis and the four workers, each with her name and character from the laptop's floor
// and her own work. Each piece of work is a prompt from Business plus what code adds to the
// answer. The same team as the tablet's (android/appcore/.../Team.java).

import Foundation

public struct TeamJob: Sendable, Identifiable {
    public var id: String { label }
    public let label: String
    public let prompt: String
    public let finish: @Sendable (String) -> String
    public let campaign: DeskCampaign?          // set: the answer is hook lines, each a caption
}

public struct TeamMember: Sendable, Identifiable {
    public var id: String { role }
    public let role: String, name: String, job: String, look: String, health: Int, next: String
    public var jobs: [TeamJob] = []
}

public enum Team {
    /// Her character on the world's sprite sheet when the desk does not say (src/bau/world.py LOOK).
    public static func defaultLook(_ role: String) -> String {
        switch role {
        case "jarvis", "researcher", "producer": return role
        case "marketer": return "coordinator"
        case "finance": return "analyst"
        default: return "engineer"
        }
    }

    public static func roster(_ d: Desk) -> [TeamMember] {
        var j = TeamMember(role: "jarvis", name: "Jarvis", job: "lead", look: "jarvis", health: 100,
                           next: Business.briefing(d).components(separatedBy: "\n").first ?? "")
        j.jobs = [TeamJob(label: "Plan my business day", prompt: Business.planDay(d), finish: { $0 }, campaign: nil)]

        var r = member(d, "researcher", "sales researcher", "sales")
        r.jobs = d.leads.map { l in
            TeamJob(label: "First message to \(l.name)", prompt: Business.pitch(d, l), finish: { $0 }, campaign: nil)
        }
        var p = member(d, "producer", "producer", "affiliate")
        p.jobs = d.offers.map { o in
            TeamJob(label: "Video for \(o.merchant)", prompt: Business.script(o),
                    finish: { Business.withDisclosure($0, o) }, campaign: nil)
        } + d.campaigns.map { c in
            TeamJob(label: "Captions for \(c.name)", prompt: Business.hooks(c), finish: { $0 }, campaign: c)
        }
        var m = member(d, "marketer", "marketer", "products")
        m.jobs = d.products.map { pr in
            TeamJob(label: "Posts for \(pr.name)", prompt: Business.post(pr), finish: { Business.withLink($0, pr) },
                    campaign: nil)
        }
        var f = member(d, "finance", "finance", "services")
        f.jobs = [TeamJob(label: "My money report", prompt: Business.moneyReport(d), finish: { $0 }, campaign: nil)]
        return [j, r, p, m, f]
    }

    static func member(_ d: Desk, _ role: String, _ job: String, _ dept: String) -> TeamMember {
        let w = d.workers.last { $0.role == role }
        return TeamMember(role: role, name: w?.name ?? role.prefix(1).uppercased() + role.dropFirst(), job: job,
                          look: (w?.look).flatMap { $0.isEmpty ? nil : $0 } ?? defaultLook(role),
                          health: w?.health ?? 0, next: d.next[dept] ?? "")
    }
}

/// One frame of her animation on the sprite sheet (characters.json, scripts/world_sprites.py).
public struct SpriteSheet: Decodable, Sendable {
    public struct Anim: Decodable, Sendable { public let row: Int; public let frames: Int }
    public struct Who: Decodable, Sendable { public let animations: [String: Anim] }
    public let frame: [Int]
    public let characters: [String: Who]

    /// The rectangles of one animation, in pixels of the sheet.
    public func frames(_ look: String, _ anim: String) -> [(x: Int, y: Int, w: Int, h: Int)] {
        guard frame.count == 2, let a = characters[look]?.animations[anim] else { return [] }
        return (0..<a.frames).map { (x: $0 * frame[0], y: a.row * frame[1], w: frame[0], h: frame[1]) }
    }
}
