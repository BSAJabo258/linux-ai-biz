// The core shows only real events (Core.swift).
import XCTest
@testable import JarvisCore

final class EventBox: @unchecked Sendable {
    var all: [CoreEvent] = []
    let lock = NSLock()
    func add(_ e: CoreEvent) { lock.lock(); all.append(e); lock.unlock() }
}

final class CoreTests: XCTestCase {
    private let glmTool = #"{"model":"glm","choices":[{"message":{"content":"","tool_calls":[{"id":"c1","type":"function","function":{"name":"remember","arguments":"{\"text\":\"milk\"}"}}]}}]}"#
    private let glmText = #"{"model":"glm","choices":[{"message":{"content":"Saved."}}]}"#

    private func notes() -> Notes {
        Notes(file: FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString + ".json"))
    }

    func testEveryStepOfATurnIsReportedInOrder() async throws {
        let http = FakeHTTP([(200, glmTool), (200, glmText)])
        let j = Jarvis(model: OpenAICompatModel(key: "k", http: http), tools: Tools(notes: notes()))
        let box = EventBox()
        j.onEvent = { box.add($0) }
        _ = try await j.ask("remember milk")
        XCTAssertEqual(box.all, [.thinking, .toolStart("remember"), .toolDone("remember"),
                                 .thinking, .answered])
    }

    func testAFailedModelEndsInFailedNotEndlessThinking() async {
        let http = FakeHTTP([(500, "down")])
        let j = Jarvis(model: OpenAICompatModel(key: "k", http: http), tools: Tools(notes: notes()))
        let box = EventBox()
        j.onEvent = { box.add($0) }
        _ = try? await j.ask("hi")
        XCTAssertEqual(box.all, [.thinking, .failed])
        var s = CoreSignals()
        let now = Date()
        box.all.forEach { s.apply($0, at: now) }
        XCTAssertEqual(s.mood(at: now), .error)
        XCTAssertFalse(s.thinking)
        XCTAssertEqual(s.mood(at: now.addingTimeInterval(4)), .idle)   // the red fades by itself
    }

    func testMoodFollowsTheRealSignalsInPriorityOrder() {
        var s = CoreSignals()
        let now = Date()
        XCTAssertEqual(s.mood(at: now), .idle)
        s.pending = 2
        XCTAssertEqual(s.mood(at: now), .approval)
        s.laptopBusy = ["mind": "Writing the answer"]
        XCTAssertEqual(s.mood(at: now), .thinking)           // "mind" is thinking, not a department
        s.laptopBusy["scout"] = "Searching"
        XCTAssertEqual(s.mood(at: now), .executing)
        s.apply(.toolStart("recall"), at: now)
        XCTAssertEqual(s.mood(at: now), .coordinating)
        XCTAssertEqual(s.detail(at: now), "Memory: recall · Scout lab: Searching")
        s.speaking = true
        XCTAssertEqual(s.mood(at: now), .speaking)
        s.listening = true
        XCTAssertEqual(s.mood(at: now), .listening)
    }

    func testTheLaptopFeedIsReadWithTheKeyInAHeader() async throws {
        let http = FakeHTTP([
            (200, #"{"seq":7,"events":[{"seq":7,"node":"scout","kind":"start","text":"Searching","at":"x"}],"busy":{"scout":"Searching"}}"#),
            (200, #"{"call_me":"boss","pending":[{"id":"a"},{"id":"b"}],"look":{}}"#),
            (403, ""),
        ])
        let p = LaptopPulse(http: http)
        let link = "https://bau.example.ts.net/?k=abcdefghijklmnop1234"
        let feed = try await p.activity(since: 3, address: link, key: "")
        XCTAssertEqual(feed.seq, 7)
        XCTAssertEqual(feed.busy, ["scout": "Searching"])
        XCTAssertEqual(feed.events.first?.kind, "start")
        XCTAssertEqual(http.sent[0].url?.absoluteString, "https://bau.example.ts.net/api/activity?since=3")
        XCTAssertEqual(http.sent[0].value(forHTTPHeaderField: "X-Jarvis-Key"), "abcdefghijklmnop1234")
        let waiting = try await p.pending(address: link, key: "")
        XCTAssertEqual(waiting, 2)
        XCTAssertFalse(http.sent[1].url!.absoluteString.contains("k="))
        do { _ = try await p.pending(address: link, key: ""); XCTFail("403 must not pass") }
        catch { XCTAssertEqual(error as? WorkstationError, .wrongKey) }
    }

    func testNoLaptopSendsNothing() async {
        let http = FakeHTTP([])
        do { _ = try await LaptopPulse(http: http).activity(since: 0, address: "http://x", key: "abcdefghijklmnop1234") }
        catch { XCTAssertEqual(error as? WorkstationError, .noLaptop) }
        XCTAssertTrue(http.sent.isEmpty)
    }
}
