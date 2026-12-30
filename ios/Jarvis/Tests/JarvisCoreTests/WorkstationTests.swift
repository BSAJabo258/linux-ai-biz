import Foundation
import XCTest
@testable import JarvisCore

final class WorkstationTests: XCTestCase {
    let key = "abcdefghijklmnop1234"
    let sample = #"""
    {"auto":true,"done_today":3,"outbox":7,
     "workers":[{"id":"w1","name":"Nova","role":"writer","generation":2,"health":82,
                 "mood":"happy","status":"working","tasks":["t1"],"suspended":{},
                 "pace":{"done_today":2,"running":null},"stats":{"x":1},"extra":[1,"a",null]},
                {"id":"w2","name":"Rex","role":"scout","health":0.4,"suspended":{"by":"human:owner"}}],
     "tasks":[{"id":"t1","role":"writer","objective":"Draft the launch post","kind":"draft",
               "state":"waiting_owner","deadline":"2026-12-20"},
              {"id":"t2","role":"scout","objective":"Find 10 leads","state":"running"}],
     "floor":{"rooms":[]},"events":[]}
    """#

    func testTheKeyTravelsInAHeaderOverHttpsToTheWorkstationApi() async throws {
        let http = FakeHTTP([(200, sample)])
        _ = try await WorkstationClient(http: http).fetch(address: "https://bau.ts.net", key: key)
        let req = http.sent[0]
        XCTAssertEqual(req.url?.absoluteString, "https://bau.ts.net/api/workstation")
        XCTAssertEqual(req.value(forHTTPHeaderField: "X-Jarvis-Key"), key)
        XCTAssertFalse(req.url!.absoluteString.contains(key))
    }

    func testThePastedJarvisLinkWorksToo() {
        let e = WorkstationClient.endpoint(address: "https://bau.ts.net/?k=\(key)", key: "")
        XCTAssertEqual(e?.0.absoluteString, "https://bau.ts.net/api/workstation")
        XCTAssertEqual(e?.1, key)
    }

    func testPlainHttpOrAShortKeyIsNeverUsed() async {
        XCTAssertNil(WorkstationClient.endpoint(address: "http://bau.ts.net", key: key))
        XCTAssertNil(WorkstationClient.endpoint(address: "https://bau.ts.net", key: "short"))
        let http = FakeHTTP([])
        do {
            _ = try await WorkstationClient(http: http).fetch(address: "http://x", key: key)
            XCTFail("should refuse")
        } catch { XCTAssertEqual(error as? WorkstationError, .noLaptop) }
        XCTAssertTrue(http.sent.isEmpty)
    }

    func testWorkersTasksAndWhatWaitsOnTheOwnerAreRead() async throws {
        let s = try await WorkstationClient(http: FakeHTTP([(200, sample)]))
            .fetch(address: "https://bau.ts.net", key: key)
        XCTAssertEqual(s.doneToday, 3)
        XCTAssertEqual(s.delivered, 7)
        XCTAssertEqual(s.workers.map(\.name), ["Nova", "Rex"])
        XCTAssertEqual(s.workers[0].healthFraction, 0.82, accuracy: 0.001)
        XCTAssertEqual(s.workers[1].healthFraction, 0.4, accuracy: 0.001)
        XCTAssertFalse(s.workers[0].suspended)
        XCTAssertTrue(s.workers[1].suspended)
        XCTAssertEqual(s.workers[0].pace.doneToday, 2)
        XCTAssertEqual(s.waitingOnOwner.map(\.id), ["t1"])
        XCTAssertEqual(s.tasks(for: s.workers[1]).map(\.objective), ["Find 10 leads"])
    }

    func testARefusedKeyAndADownLaptopSayWhatToDo() async {
        for (status, want) in [(403, WorkstationError.wrongKey), (502, .unreachable(502))] {
            do {
                _ = try await WorkstationClient(http: FakeHTTP([(status, "no")]))
                    .fetch(address: "https://bau.ts.net", key: key)
                XCTFail("should throw")
            } catch { XCTAssertEqual(error as? WorkstationError, want) }
        }
    }
}

final class FreeBrainTests: XCTestCase {
    let ok = #"{"choices":[{"message":{"role":"assistant","content":"Hi boss."}}]}"#

    func testGeminiUsesGooglesOpenAIEndpointWithTheKeyAsBearer() async throws {
        let http = FakeHTTP([(200, ok)])
        let r = try await OpenAICompatModel.gemini(key: "AIzaFREE", http: http)
            .reply(system: "s", messages: [Message(role: .user, text: "hi")], tools: [])
        XCTAssertEqual(r.text, "Hi boss.")
        XCTAssertEqual(http.sent[0].url?.absoluteString,
                       "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions")
        XCTAssertEqual(http.sent[0].value(forHTTPHeaderField: "Authorization"), "Bearer AIzaFREE")
        XCTAssertEqual(http.body(0)["model"] as? String, "gemini-flash-latest")
    }

    func testGeminiSeesThePhotoAndGroqNeverGetsIt() async throws {
        let photo = Data([0xFF, 0xD8, 0xFF])
        let msg = Message(role: .user, text: "what is this", imageJPEG: photo)
        let g = FakeHTTP([(200, ok)])
        _ = try await OpenAICompatModel.gemini(key: "k", http: g)
            .reply(system: "s", messages: [msg], tools: [])
        let parts = ((g.body(0)["messages"] as! [[String: Any]])[1]["content"]) as! [[String: Any]]
        XCTAssertEqual(parts[1]["type"] as? String, "image_url")
        XCTAssertEqual((parts[1]["image_url"] as! [String: Any])["url"] as? String,
                       "data:image/jpeg;base64," + photo.base64EncodedString())
        let q = FakeHTTP([(200, ok)])
        let groq = OpenAICompatModel.groq(key: "gsk", http: q)
        XCTAssertFalse(groq.seesImages)
        _ = try await groq.reply(system: "s", messages: [msg], tools: [])
        XCTAssertEqual(q.sent[0].url?.absoluteString, "https://api.groq.com/openai/v1/chat/completions")
        XCTAssertEqual((q.body(0)["messages"] as! [[String: Any]])[1]["content"] as? String, "what is this")
    }

    func testABusyGeminiHandsTheQuestionToGroq() async throws {
        let http = FakeHTTP([(429, "{}"), (200, ok)])
        let r = try await Fallback([OpenAICompatModel.gemini(key: "a", http: http),
                                    OpenAICompatModel.groq(key: "b", http: http)])
            .reply(system: "s", messages: [Message(role: .user, text: "hi")], tools: [])
        XCTAssertEqual(r.model, "Groq")
        XCTAssertEqual(http.sent.count, 2)
    }
}
