import Foundation
import XCTest
@testable import JarvisCore

final class TeamTests: XCTestCase {
    func desk() throws -> Desk {
        let s = BusinessTests.deskJSON.replacingOccurrences(
            of: #""floor":{"next":"low health: Sable","state":{"workers":[]}}"#,
            with: #""floor":{"next":"low health: Sable","state":{"workers":[{"name":"Tess","role":"researcher","look":"researcher","health":90},{"name":"Sable","role":"marketer","look":"architect","health":25.0}]}}"#)
        return try JSONDecoder().decode(Desk.self, from: Data(s.utf8))
    }

    func testTheTeamIsJarvisAndTheFourWorkersWithTheirOwnNamesAndLooks() throws {
        let t = Team.roster(try desk())
        XCTAssertEqual(t.map(\.role), ["jarvis", "researcher", "producer", "marketer", "finance"])
        XCTAssertEqual(t[1].name, "Tess")
        XCTAssertEqual(t[1].health, 90)
        XCTAssertEqual(t[3].look, "architect")
        XCTAssertEqual(t[4].look, "analyst")
        XCTAssertEqual(t[2].name, "Producer")
    }

    func testEachOneHasHerOwnWork() throws {
        let t = Team.roster(try desk())
        XCTAssertEqual(t[0].jobs.first?.label, "Plan my business day")
        XCTAssertEqual(t[1].jobs.first?.label, "First message to Bobson Construction")
        XCTAssertEqual(t[1].next, "review 30 leads")
        XCTAssertTrue(t[2].jobs[0].finish("x").hasPrefix("CAPTION FIRST LINE (required): #ad"))
        XCTAssertEqual(t[2].jobs[1].campaign?.name, "Xmas")
        XCTAssertTrue(t[3].jobs[0].finish("x").hasSuffix("Link: https://g.example/l/a"))
        XCTAssertTrue(t[4].jobs[0].prompt.contains("Package Receptionist Knowledge Pack: $129.00"))
        XCTAssertTrue(Business.askHer(try desk(), name: "Tess", job: "sales researcher", question: "Who first?")
            .contains("You are Tess, the team's sales researcher."))
    }

    func testHerFramesComeFromTheWorldsOwnSheet() throws {
        let url = URL(fileURLWithPath: #filePath).deletingLastPathComponent()
            .appendingPathComponent("../../Sources/Jarvis/World/characters.json")
        let sheet = try JSONDecoder().decode(SpriteSheet.self, from: Data(contentsOf: url))
        for look in ["jarvis", "researcher", "producer", "coordinator", "analyst", "architect", "engineer"] {
            XCTAssertEqual(sheet.frames(look, "idle").count, 2, look)
            XCTAssertEqual(sheet.frames(look, "work").count, 4, look)
        }
        XCTAssertEqual(sheet.frames("jarvis", "idle")[1].x, 96)
    }
}
