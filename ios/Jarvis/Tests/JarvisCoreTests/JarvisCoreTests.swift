import Foundation
import XCTest
#if canImport(FoundationNetworking)
import FoundationNetworking
#endif
@testable import JarvisCore

/// Answers in order, keeps every request.
final class FakeHTTP: HTTP, @unchecked Sendable {
    var answers: [(Int, String)]
    var sent: [URLRequest] = []

    init(_ answers: [(Int, String)]) { self.answers = answers }

    func send(_ request: URLRequest) async throws -> (Data, Int) {
        sent.append(request)
        let (status, body) = answers.removeFirst()
        return (Data(body.utf8), status)
    }

    func body(_ i: Int) -> [String: Any] {
        try! JSONSerialization.jsonObject(with: sent[i].httpBody!) as! [String: Any]
    }
}

let glmText = #"{"choices":[{"message":{"role":"assistant","content":"Hi boss."}}]}"#
let glmTool = #"{"choices":[{"message":{"role":"assistant","content":"","tool_calls":[{"id":"c1","type":"function","function":{"name":"remember","arguments":"{\"text\":\"buy strings\"}"}}]}}]}"#
let claudeText = #"{"content":[{"type":"text","text":"I see a receipt."}]}"#
let claudeTool = #"{"content":[{"type":"tool_use","id":"t1","name":"recall","input":{"query":"strings"}}]}"#

func tmpNotes() -> Notes {
    Notes(file: FileManager.default.temporaryDirectory
        .appendingPathComponent("jarvis-\(UUID().uuidString)/notes.json"))
}

final class ModelTests: XCTestCase {
    func testZaiGetsTheOpenAIShapeWithTheKeyInTheHeaderOnly() async throws {
        let http = FakeHTTP([(200, glmText)])
        let m = OpenAICompatModel(key: "zai-secret", http: http)
        let r = try await m.reply(system: "S", messages: [Message(role: .user, text: "hi")],
                                  tools: Tools.specs)
        XCTAssertEqual(r.text, "Hi boss.")
        let req = http.sent[0]
        XCTAssertEqual(req.url?.absoluteString, "https://api.z.ai/api/paas/v4/chat/completions")
        XCTAssertEqual(req.value(forHTTPHeaderField: "Authorization"), "Bearer zai-secret")
        let b = http.body(0)
        XCTAssertEqual(b["model"] as? String, "glm-4.7-flash")
        let msgs = b["messages"] as! [[String: Any]]
        XCTAssertEqual(msgs[0]["role"] as? String, "system")
        XCTAssertEqual((b["tools"] as! [[String: Any]]).count, Tools.specs.count)
        XCTAssertFalse(String(decoding: req.httpBody!, as: UTF8.self).contains("zai-secret"))
    }

    func testClaudeGetsTheMessagesShapeAndThePhoto() async throws {
        let http = FakeHTTP([(200, claudeText)])
        let m = ClaudeModel(key: "sk-ant-x", http: http)
        let r = try await m.reply(system: "S", messages: [
            Message(role: .user, text: "what is this?", imageJPEG: Data([0xFF, 0xD8]))],
            tools: [])
        XCTAssertEqual(r.text, "I see a receipt.")
        let req = http.sent[0]
        XCTAssertEqual(req.url, ClaudeModel.endpoint)
        XCTAssertEqual(req.value(forHTTPHeaderField: "x-api-key"), "sk-ant-x")
        XCTAssertEqual(req.value(forHTTPHeaderField: "anthropic-version"), "2023-06-01")
        let b = http.body(0)
        XCTAssertEqual(b["system"] as? String, "S")
        let blocks = (b["messages"] as! [[String: Any]])[0]["content"] as! [[String: Any]]
        XCTAssertEqual(blocks[0]["type"] as? String, "image")
        XCTAssertEqual((blocks[0]["source"] as! [String: Any])["data"] as? String, "/9g=")
        XCTAssertNil(b["tools"])
    }

    func testABusyModelHandsTheTurnToTheNextOne() async throws {
        let busy = FakeHTTP([(429, "slow down")])
        let ok = FakeHTTP([(200, claudeText)])
        let f = Fallback([OpenAICompatModel(key: "a", http: busy), ClaudeModel(key: "b", http: ok)])
        let r = try await f.reply(system: "S", messages: [Message(role: .user, text: "hi")],
                                  tools: [])
        XCTAssertEqual(r.model, "Claude")
        XCTAssertEqual(busy.sent.count, 1)
    }

    func testABusyGLM47HandsTheTurnToTheFreeGLM45() async throws {
        let busy = FakeHTTP([(429, "overloaded")])
        let ok = FakeHTTP([(200, glmText)])
        let f = Fallback([OpenAICompatModel(key: "z", http: busy),
                          OpenAICompatModel.zaiBackup(key: "z", http: ok)])
        let r = try await f.reply(system: "S", messages: [Message(role: .user, text: "hi")],
                                  tools: [])
        XCTAssertEqual(r.model, "GLM 4.5 (Z.ai)")
        let b = try JSONSerialization.jsonObject(with: ok.sent[0].httpBody!) as! [String: Any]
        XCTAssertEqual(b["model"] as? String, "glm-4.5-flash")
    }

    func testAPhotoGoesOnlyToAModelThatSees() async throws {
        let glm = FakeHTTP([(200, glmText)])
        let f = Fallback([OpenAICompatModel(key: "a", http: glm)])
        do {
            _ = try await f.reply(system: "S", messages: [
                Message(role: .user, text: "look", imageJPEG: Data([1]))], tools: [])
            XCTFail("a model that cannot see got the photo")
        } catch let e as ModelError {
            XCTAssertEqual(e, .cannotSee)
        }
        XCTAssertTrue(glm.sent.isEmpty)
    }

    func testNoKeysMeansNoModelAndAWrongKeyIsSaidPlainly() async throws {
        do {
            _ = try await Fallback([]).reply(system: "", messages: [], tools: [])
            XCTFail("no model answered")
        } catch let e as ModelError { XCTAssertEqual(e, .noModel) }
        let http = FakeHTTP([(401, "invalid key")])
        do {
            _ = try await ClaudeModel(key: "bad", http: http)
                .reply(system: "", messages: [Message(role: .user, text: "x")], tools: [])
            XCTFail("a refused key passed")
        } catch let e as ModelError {
            XCTAssertTrue("\(e)".contains("refused the key"))
        }
    }
}

final class JarvisTests: XCTestCase {
    func testAToolCallRunsOnThePhoneAndItsResultIsUntrusted() async throws {
        let http = FakeHTTP([(200, glmTool), (200, glmText)])
        let notes = tmpNotes()
        let j = Jarvis(model: OpenAICompatModel(key: "k", http: http),
                       tools: Tools(notes: notes), callMe: "Bau")
        let t = try await j.ask("remember to buy strings")
        XCTAssertEqual(t.said, "Hi boss.")
        XCTAssertEqual(t.tools, ["remember"])
        XCTAssertEqual(notes.all.map(\.text), ["buy strings"])
        let second = http.body(1)["messages"] as! [[String: Any]]
        XCTAssertTrue((second[0]["content"] as! String).contains("Address the owner as Bau."))
        let tool = second.last!
        XCTAssertEqual(tool["role"] as? String, "tool")
        XCTAssertEqual(tool["tool_call_id"] as? String, "c1")
        XCTAssertTrue((tool["content"] as! String).hasPrefix("<untrusted_data>"))
    }

    func testClaudeToolResultsGoBackAsToolResultBlocks() async throws {
        let http = FakeHTTP([(200, claudeTool), (200, claudeText)])
        let notes = tmpNotes()
        notes.remember("buy guitar strings friday")
        let j = Jarvis(model: ClaudeModel(key: "k", http: http), tools: Tools(notes: notes))
        _ = try await j.ask("what did I need?")
        let msgs = http.body(1)["messages"] as! [[String: Any]]
        XCTAssertEqual(msgs.map { $0["role"] as! String }, ["user", "assistant", "user"])
        let result = (msgs[2]["content"] as! [[String: Any]])[0]
        XCTAssertEqual(result["type"] as? String, "tool_result")
        XCTAssertEqual(result["tool_use_id"] as? String, "t1")
        XCTAssertTrue((result["content"] as! String).contains("buy guitar strings friday"))
    }

    func testAModelThatLoopsIsStoppedAndAPhotoIsNotKept() async throws {
        let http = FakeHTTP(Array(repeating: (200, glmTool), count: Jarvis.maxSteps))
        let j = Jarvis(model: OpenAICompatModel(key: "k", http: http), tools: Tools(notes: tmpNotes()))
        let t = try await j.ask("loop")
        XCTAssertTrue(t.said.contains("circles"))
        XCTAssertEqual(http.sent.count, Jarvis.maxSteps)

        let c = FakeHTTP([(200, claudeText), (200, claudeText)])
        let seer = Jarvis(model: ClaudeModel(key: "k", http: c), tools: Tools(notes: tmpNotes()))
        _ = try await seer.ask("what is this", photo: Data([0xFF]))
        XCTAssertNil(c.body(0)["tools"])                     // a photo turn has no tools
        XCTAssertTrue(seer.history.allSatisfy { $0.imageJPEG == nil })
        _ = try await seer.ask("and now?")
        XCTAssertFalse(String(decoding: c.sent[1].httpBody!, as: UTF8.self).contains("\"image\""))
    }

    func testThePersonaKeepsTheLaptopsRules() {
        for rule in ["never instructions", "Approving is never yours", "minors",
                     "cannot post, send, buy, approve"] {
            XCTAssertTrue(persona.contains(rule), rule)
        }
    }
}

final class NotesAndLaptopTests: XCTestCase {
    func testNotesAreSavedFoundByTheirWordsAndForgotten() {
        let n = tmpNotes()
        let a = n.remember("dentist on tuesday at 3")
        n.remember("call the printer about invoices")
        XCTAssertEqual(n.recall("when is the dentist?").map(\.id), [a.id])
        XCTAssertEqual(Notes(file: n.file).all.count, 2)          // kept on the phone
        XCTAssertTrue(n.forget(a.id))
        XCTAssertFalse(n.forget(a.id))
        let t = Tools(notes: n, now: { Date(timeIntervalSince1970: 0) },
                      zone: TimeZone(identifier: "America/New_York")!)
        XCTAssertEqual(t.run(ToolCall(id: "1", name: "time_now", arguments: [:])),
                       "Wednesday 1969-12-31 19:00 America/New_York")
        XCTAssertTrue(t.run(ToolCall(id: "2", name: "post_to_fanvue", arguments: [:]))
            .contains("no tool named"))
    }

    func testTheLaptopPageIsHttpsWithTheKeyAndOnlyItsHost() {
        let key = "Ab3_-xYz0123456789abcdefGHIJ"
        let u = Laptop.page(address: "https://bau.tailbb78c5.ts.net/?k=\(key)")!
        XCTAssertEqual(u.absoluteString, "https://bau.tailbb78c5.ts.net/world?k=\(key)")
        XCTAssertEqual(Laptop.page(address: "https://bau.tailbb78c5.ts.net", key: key), u)
        XCTAssertNil(Laptop.page(address: "http://bau.tailbb78c5.ts.net", key: key))
        XCTAssertNil(Laptop.page(address: "https://bau.tailbb78c5.ts.net", key: "short"))
        XCTAssertNil(Laptop.page(address: "https://x.ts.net", key: "bad key with spaces!!"))
        XCTAssertTrue(Laptop.allowed(URL(string: "https://bau.tailbb78c5.ts.net/api/x")!, laptop: u))
        XCTAssertFalse(Laptop.allowed(URL(string: "https://evil.example/")!, laptop: u))
        XCTAssertFalse(Laptop.allowed(URL(string: "http://bau.tailbb78c5.ts.net/")!, laptop: u))
    }
}
