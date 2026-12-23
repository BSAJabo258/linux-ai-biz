import Foundation
#if canImport(FoundationNetworking)
import FoundationNetworking
#endif
import XCTest
@testable import CareerCore

final class FakeHTTP: HTTP, @unchecked Sendable {
    var answers: [(Int, String)]
    var sent: [URLRequest] = []
    init(_ answers: [(Int, String)]) { self.answers = answers }
    func send(_ request: URLRequest) async throws -> (Data, Int) {
        sent.append(request)
        let (status, body) = answers.removeFirst()
        return (Data(body.utf8), status)
    }
}

final class CareerTests: XCTestCase {
    let key = "abcdefghijklmnop1234"
    let sample = #"""
    {"today":"2026-12-23","statuses":["NEW","PREPARING","CLOSED"],
     "status":{"topics_done":1,"topics_total":12,"next":{"id":"http-apis","title":"HTTP","goal":"g"},
               "goals":[],"quiz_answers":0,"quiz_average":null},
     "opportunities":[
       {"id":"later","org":"Per Scholas","title":"IT Support","category":"free-training",
        "status":"PREPARING","deadline":"2027-03-29","next_action":"Apply","days_left":96},
       {"id":"soon","org":"Anthropic","title":"Associate Applied AI","category":"job",
        "status":"QUALIFICATION REVIEW","deadline":"2027-01-03","next_action":"Map evidence",
        "days_left":11,"extra":"ignored"},
       {"id":"gone","org":"OpenAI","title":"Emerging Talent","category":"job","status":"CLOSED"},
       {"id":"watch","org":"Microsoft","title":"Leap","category":"paid-pathway",
        "status":"MONITOR FOR NEXT COHORT"}],
     "topics":[{"id":"read-python","title":"Reading Python","goal":"g","practice":"p",
                "done":true,"lesson":"# text"}]}
    """#

    func day(_ s: String, _ h: Int = 12) -> Date {
        Calendar.current.date(bySettingHour: h, minute: 0, second: 0, of: Day.parse(s)!)!
    }

    func snap() throws -> Snapshot { try JSONDecoder().decode(Snapshot.self, from: Data(sample.utf8)) }

    func testTheKeyGoesInAHeaderOverHttpsOnly() async throws {
        let http = FakeHTTP([(200, sample)])
        let s = try await CareerClient(http: http).fetch(address: "https://bau.ts.net/?k=\(key)", key: "")
        XCTAssertEqual(http.sent[0].url?.absoluteString, "https://bau.ts.net/api/learn")
        XCTAssertEqual(http.sent[0].value(forHTTPHeaderField: "X-Jarvis-Key"), key)
        XCTAssertEqual(s.opportunities.count, 4)
        XCTAssertNil(CareerClient.endpoint(address: "http://bau.ts.net", key: key, path: "/"))
        XCTAssertNil(CareerClient.endpoint(address: "https://bau.ts.net", key: "short", path: "/"))
    }

    func testAWrongKeyAndARefusedChangeSaySo() async {
        let http = FakeHTTP([(403, "{}"), (200, #"{"error":"status must be one of ..."}"#)])
        let c = CareerClient(http: http)
        do { _ = try await c.fetch(address: "https://x.ts.net", key: key); XCTFail() }
        catch { XCTAssertEqual(error as? CareerError, .wrongKey) }
        do { try await c.setStatus("soon", "HOT", address: "https://x.ts.net", key: key); XCTFail() }
        catch { XCTAssertEqual(error as? CareerError, .refused("status must be one of ...")) }
        XCTAssertEqual(http.sent[1].httpMethod, "POST")
    }

    func testTheBoardPutsTheNearestDeadlineFirstAndClosedLast() throws {
        let b = try snap().board(today: day("2026-12-23"))
        XCTAssertEqual(b.map(\.id), ["soon", "later", "watch", "gone"])
        XCTAssertEqual(try snap().mostUrgent(today: day("2026-12-23"))?.id, "soon")
        XCTAssertEqual(b[0].daysLeft(from: day("2026-12-23")), 11)
        XCTAssertEqual(b[1].kindLabel, "Free training (not a job)")
    }

    func testDeadlinesWarnAWeekTwoDaysTheDayBeforeAndTheMorningOf() throws {
        let r = Reminders.plan(try snap(), pages: [], now: day("2026-12-23"))
        let soon = r.filter { $0.id.hasPrefix("career.opp.soon.") }
        XCTAssertEqual(soon.map(\.id), ["career.opp.soon.7", "career.opp.soon.2",
                                        "career.opp.soon.1", "career.opp.soon.0"])
        XCTAssertEqual(soon.last?.date, day("2027-01-03", 8))
        XCTAssertTrue(soon.last!.title.hasPrefix("Due TODAY"))
        XCTAssertFalse(r.contains { $0.id.contains(".gone.") })        // closed: quiet
        let late = Reminders.plan(try snap(), pages: [], now: day("2027-01-02", 10))
        XCTAssertEqual(late.filter { $0.id.hasPrefix("career.opp.soon.") }.count, 1)
    }

    func testNotebookPagesComeBackTheNextDayThreeDaysAndAWeekOn() throws {
        var p = Page(created: day("2026-12-23"), title: "What an applied AI engineer does")
        XCTAssertEqual(p.reviewDays(), [day("2026-12-24", 0), day("2026-12-26", 0), day("2026-12-30", 0)])
        XCTAssertFalse(p.reviewDue(on: day("2026-12-23")))
        XCTAssertTrue(p.reviewDue(on: day("2026-12-24")))
        p.reviewed = 1
        XCTAssertFalse(p.reviewDue(on: day("2026-12-25")))
        p.reviewed = 3
        XCTAssertTrue(p.reviewDays().isEmpty)
        let r = Reminders.plan(nil, pages: [Page(created: day("2026-12-23"), title: "x")],
                               now: day("2026-12-23"))
        XCTAssertEqual(r.count, 3)
    }

    func testTheNotebookIsSavedAndReadBack() throws {
        let f = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        let nb = Notebook(file: f)
        var p = Page(title: "Lesson 001")
        p.vocabulary = "API: a way for programs to talk"
        try nb.save([p])
        XCTAssertEqual(nb.load().first?.vocabulary, p.vocabulary)
    }
}
