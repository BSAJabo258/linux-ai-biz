import Foundation
#if canImport(FoundationNetworking)
import FoundationNetworking
#endif
import XCTest
@testable import StudioCore

final class FakeHTTP: HTTP, @unchecked Sendable {
    var answers: [(Int, String)]
    var sent: [URLRequest] = []
    init(_ answers: [(Int, String)]) { self.answers = answers }
    func send(_ request: URLRequest) async throws -> (Data, Int) {
        sent.append(request)
        let (s, b) = answers.removeFirst()
        return (Data(b.utf8), s)
    }
}

final class StudioTests: XCTestCase {
    let now = Dates.parse("2026-12-23T12:00")!

    func testTenDemosEachUsable() {
        XCTAssertEqual(Demos.all.count, 10)
        XCTAssertEqual(Set(Demos.all.map(\.key)).count, 10)
        for d in Demos.all {
            XCTAssertTrue(d.fields.contains { $0.id == d.titleField }, d.key)
            for f in [d.dateField, d.amountField, d.groupField].compactMap({ $0 }) {
                XCTAssertTrue(d.fields.contains { $0.id == f }, "\(d.key).\(f)")
            }
            for f in d.fields where f.kind == .choice { XCTAssertFalse(f.choices.isEmpty, "\(d.key).\(f.id)") }
        }
    }

    func testSummaryTotalsGroupsAndUpcoming() {
        let d = Demos.spec("booking")!
        let rs = [Record(values: ["client": "Ann", "service": "Standard", "price": "40", "when": "2026-12-24T10:00"]),
                  Record(values: ["client": "Bo", "service": "Standard", "price": "25.5", "when": "2026-12-22T10:00"]),
                  Record(values: ["client": "Cy", "service": "Extended", "price": "x", "when": "2026-12-23T15:00"])]
        let s = d.summary(rs, now: now)
        XCTAssertEqual(s.count, 3)
        XCTAssertEqual(s.total, 65.5)
        XCTAssertEqual(s.groups.first?.0, "Standard")
        XCTAssertEqual(s.upcoming.map { $0["client"] }, ["Cy", "Ann"])
    }

    func testRemindersOnlyAheadAndLeadTime() {
        let d = Demos.spec("booking")!
        let r = d.reminders([Record(id: "a", values: ["client": "Ann", "when": "2026-12-23T12:20"]),
                             Record(id: "b", values: ["client": "Bo", "when": "2026-12-24T09:00"])], now: now)
        XCTAssertEqual(r.map(\.id), ["studio.booking.b"])
        XCTAssertEqual(r[0].at, Dates.parse("2026-12-24T08:30"))
        XCTAssertTrue(Demos.spec("assistant")!.reminders([], now: now).isEmpty)
    }

    func testCsvQuotesAndValidation() {
        let d = Demos.spec("inventory")!
        let csv = d.csv([Record(values: ["item": "Bolts, 10mm", "count": "5"])])
        XCTAssertTrue(csv.hasPrefix("Item,Location,Count"))
        XCTAssertTrue(csv.contains("\"Bolts, 10mm\",,5"))
        XCTAssertEqual(d.problems(Record(values: ["count": "many", "place": "Moon"])).count, 3)
        XCTAssertTrue(d.problems(Record(values: ["item": "Bolts", "count": "5"])).isEmpty)
    }

    func testRecordsSurviveOffline() throws {
        let dir = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        let s = RecordStore(folder: dir, name: "inventory")
        try s.save([Record(values: ["item": "Tape"])])
        XCTAssertEqual(s.load().first?["item"], "Tape")
    }

    func testTheAssistantSendsTheKeyOnlyToItsCompany() async throws {
        let http = FakeHTTP([(200, #"{"choices":[{"message":{"content":" Hello "}}]}"#), (401, "{}")])
        let a = Assistant(http: http)
        let out = try await a.ask([("user", "hi")], provider: Provider.all[0], key: "gsk_test")
        XCTAssertEqual(out, "Hello")
        XCTAssertEqual(http.sent[0].url?.host, "api.groq.com")
        XCTAssertEqual(http.sent[0].value(forHTTPHeaderField: "Authorization"), "Bearer gsk_test")
        do { _ = try await a.ask([("user", "hi")], provider: Provider.all[0], key: "bad"); XCTFail() }
        catch { XCTAssertEqual(error as? AssistantError, .refused(401)) }
        do { _ = try await a.ask([], provider: Provider.all[0], key: " "); XCTFail() }
        catch { XCTAssertEqual(error as? AssistantError, .noKey) }
    }
}
