import Foundation
import XCTest
@testable import JarvisCore

final class MansionTests: XCTestCase {
    static let json = """
    {"at": "2026-12-26T12:00:00+00:00",
     "rooms": [{"id": "hq", "name": "Headquarters", "who": "Jarvis"}],
     "agents": [
       {"name": "jarvis", "look": "jarvis", "room": "hq", "state": "idle", "pose": "idle"},
       {"name": "researcher", "look": "researcher", "room": "research", "state": "working",
        "pose": "working", "health": 90, "task": "find mug suppliers"},
       {"name": "finance", "look": "analyst", "room": "repair", "state": "failed", "pose": "idle"},
       {"name": "producer", "look": "producer", "room": "approvals", "state": "waiting for you",
        "pose": "waiting"}],
     "hold": null, "problems": [],
     "pending": [{"id": "p1", "tool": "work_review", "summary": "her report", "form": [],
                  "preview": false, "voice": "", "about": {}},
                 {"id": "p2", "tool": "fanvue_autopost", "summary": "audience",
                  "form": [{"name": "audience"}], "preview": false, "voice": "", "about": {}}],
     "income": {"today_usd": 16.0, "week_usd": 24.5, "all_usd": 74.5,
                "by_channel": {"fanvue": 16.0}},
     "money": {"ready": 4, "of": 6, "next": "face lock"},
     "autopilot": {"paused": false}}
    """

    func testReadsTheLaptopsMansion() throws {
        let m = try JSONDecoder().decode(MansionSnapshot.self, from: Data(Self.json.utf8))
        XCTAssertEqual(m.agents.count, 4)
        XCTAssertEqual(m.income.today_usd, 16.0)
        XCTAssertEqual(m.money?.ready, 4)
        XCTAssertFalse(m.pending[0].needsLaptop)
        XCTAssertTrue(m.pending[1].needsLaptop)
    }

    func testAnimationComesFromHerRealState() throws {
        let m = try JSONDecoder().decode(MansionSnapshot.self, from: Data(Self.json.utf8))
        XCTAssertEqual(m.agents.map(\.animation), ["idle", "work", "blocked", "wait"])
    }

    func testEveryWorldRoomHasAPlotAndPlotsDoNotOverlap() {
        for r in ["hq", "research", "forge", "testing", "innovation", "studio", "finance",
                  "market", "approvals", "repair", "delivery"] {
            XCTAssertEqual(Mansion.plot(r).id, r)
        }
        var used = Set<Int>()
        for p in Mansion.plots {
            for c in p.col..<(p.col + p.w) {
                for r in p.row..<(p.row + p.h) {
                    XCTAssertTrue(used.insert(r * Mansion.width + c).inserted, "\(p.id) overlaps")
                    XCTAssertTrue(c < Mansion.width && r < Mansion.depth)
                }
            }
        }
        XCTAssertEqual(used.count, Mansion.width * Mansion.depth)
    }

    func testSpotsStayInsideHerRoom() {
        let agents = (0..<5).map { MansionAgent(name: "a\($0)", look: "engineer", room: "hq", state: "idle") }
        let s = Mansion.spots(agents)
        XCTAssertEqual(Set(s.keys).count, 5)
        let p = Mansion.plot("hq")
        for (_, v) in s {
            XCTAssertTrue(v.x > Double(p.col) && v.x < Double(p.col + p.w))
            XCTAssertTrue(v.y > Double(p.row) && v.y < Double(p.row + p.h))
        }
        XCTAssertEqual(Mansion.plot("nowhere").id, "hq")
    }

    func testAcceptSendsTheClickWithTheKeyInAHeader() async throws {
        let http = FakeHTTP([(200, "{}")])
        try await MansionClient(http: http).answer(address: "https://lap.example.ts.net",
                                                   key: "abcdefghijklmnop1234", card: "p1", approve: true)
        let r = http.sent[0]
        XCTAssertEqual(r.url?.absoluteString, "https://lap.example.ts.net/api/confirm")
        XCTAssertEqual(r.value(forHTTPHeaderField: "X-Jarvis-Key"), "abcdefghijklmnop1234")
        let body = try JSONSerialization.jsonObject(with: r.httpBody ?? Data()) as? [String: Any]
        XCTAssertEqual(body?["id"] as? String, "p1")
        XCTAssertEqual(body?["approve"] as? Bool, true)
    }

    func testWrongKeyIsSaidPlainly() async {
        do {
            _ = try await MansionClient(http: FakeHTTP([(403, "")])).fetch(
                address: "https://lap.example.ts.net", key: "abcdefghijklmnop1234")
            XCTFail("should throw")
        } catch { XCTAssertEqual(error as? WorkstationError, .wrongKey) }
    }
}
