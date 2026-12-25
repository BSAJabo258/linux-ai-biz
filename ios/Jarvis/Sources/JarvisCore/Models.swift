// The brains Jarvis can use on the phone: hosted models reached with the owner's own keys,
// kept in the iPhone's Keychain. Endpoints and shapes, read on the official pages:
//  - Z.ai (GLM): https://api.z.ai/api/paas/v4/chat/completions, "Authorization: Bearer KEY",
//    OpenAI-compatible messages, tools and tool_calls (docs.z.ai, also the laptop's record
//    in src/bau/data/registry_defaults.yaml).
//  - Anthropic (Claude): https://api.anthropic.com/v1/messages, headers x-api-key and
//    anthropic-version: 2023-06-01; system as a top-level field; tool_use / tool_result
//    blocks; images as base64 image blocks (docs.anthropic.com, Messages API).
// A model that is busy (HTTP 429) or down hands the turn to the next one in the owner's order.

import Foundation
#if canImport(FoundationNetworking)
import FoundationNetworking
#endif

public struct ToolCall: Equatable, Codable, Sendable {
    public var id: String
    public var name: String
    public var arguments: [String: String]

    public init(id: String, name: String, arguments: [String: String]) {
        self.id = id
        self.name = name
        self.arguments = arguments
    }
}

public enum Role: String, Codable, Sendable { case user, assistant, tool }

public struct Message: Equatable, Codable, Sendable {
    public var role: Role
    public var text: String
    public var toolCalls: [ToolCall] = []
    public var toolCallID: String? = nil
    public var imageJPEG: Data? = nil          // one photo, only ever sent to a model that sees

    public init(role: Role, text: String, toolCalls: [ToolCall] = [], toolCallID: String? = nil,
                imageJPEG: Data? = nil) {
        self.role = role
        self.text = text
        self.toolCalls = toolCalls
        self.toolCallID = toolCallID
        self.imageJPEG = imageJPEG
    }
}

public struct ToolSpec: Sendable {
    public var name: String
    public var description: String
    public var parameters: [String: String]     // name -> what it is (all strings)
    public var required: [String]

    public init(name: String, description: String, parameters: [String: String],
                required: [String]) {
        self.name = name
        self.description = description
        self.parameters = parameters
        self.required = required
    }

    var schema: [String: Any] {
        ["type": "object",
         "properties": parameters.mapValues { ["type": "string", "description": $0] },
         "required": required]
    }
}

public struct Reply: Equatable, Sendable {
    public var text: String
    public var toolCalls: [ToolCall]
    public var model: String
}

public enum ModelError: Error, Equatable, CustomStringConvertible {
    case busy(String)                 // 429: try the next model
    case refused(String)              // 401/403: the key is wrong
    case failed(String)
    case noModel
    case cannotSee

    public var description: String {
        switch self {
        case .busy(let s): return "busy: \(s)"
        case .refused(let s): return "refused the key: \(s)"
        case .failed(let s): return s
        case .noModel: return "No model is set up yet. Add a key in Settings."
        case .cannotSee: return "This brain cannot see photos. Add a free Gemini key in Settings."
        }
    }
}

/// One HTTP exchange; the app uses URLSession, tests a fake.
public protocol HTTP: Sendable {
    func send(_ request: URLRequest) async throws -> (Data, Int)
}

public struct URLSessionHTTP: HTTP {
    public init() {}

    public func send(_ request: URLRequest) async throws -> (Data, Int) {
        let (data, response) = try await URLSession.shared.data(for: request)
        return (data, (response as? HTTPURLResponse)?.statusCode ?? 0)
    }
}

public protocol Model: Sendable {
    var name: String { get }
    var seesImages: Bool { get }
    func reply(system: String, messages: [Message], tools: [ToolSpec]) async throws -> Reply
}

func check(_ status: Int, _ data: Data, _ who: String) throws {
    if (200..<300).contains(status) { return }
    let said = String(decoding: data.prefix(300), as: UTF8.self)
    switch status {
    case 429, 503, 529: throw ModelError.busy("\(who) is busy (HTTP \(status))")
    case 401, 403: throw ModelError.refused("\(who) (HTTP \(status)): \(said)")
    default: throw ModelError.failed("\(who) answered HTTP \(status): \(said)")
    }
}

func object(_ data: Data) throws -> [String: Any] {
    guard let o = try JSONSerialization.jsonObject(with: data) as? [String: Any] else {
        throw ModelError.failed("the answer was not JSON")
    }
    return o
}

func stringArgs(_ any: Any?) -> [String: String] {
    var dict: [String: Any] = [:]
    if let s = any as? String, let d = s.data(using: .utf8),
       let o = try? JSONSerialization.jsonObject(with: d) as? [String: Any] {
        dict = o
    } else if let o = any as? [String: Any] {
        dict = o
    }
    return dict.mapValues { "\($0)" }
}

/// Z.ai's GLM, or any other OpenAI-compatible chat endpoint.
public struct OpenAICompatModel: Model {
    public let name: String
    public let seesImages: Bool
    let endpoint: URL
    let model: String
    let key: String
    let http: HTTP

    public static let zaiEndpoint = URL(string: "https://api.z.ai/api/paas/v4/chat/completions")!
    /// Google's Gemini API, OpenAI-compatible layer (ai.google.dev/gemini-api/docs/openai).
    /// Free key, no card: aistudio.google.com/apikey. Sees photos.
    public static let geminiEndpoint = URL(
        string: "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions")!
    /// GroqCloud, OpenAI-compatible (console.groq.com/docs/openai). Free key, no card:
    /// console.groq.com/keys.
    public static let groqEndpoint = URL(string: "https://api.groq.com/openai/v1/chat/completions")!

    public init(name: String = "GLM (Z.ai)", endpoint: URL = OpenAICompatModel.zaiEndpoint,
                model: String = "glm-4.7-flash", key: String, seesImages: Bool = false,
                http: HTTP = URLSessionHTTP()) {
        self.name = name
        self.endpoint = endpoint
        self.model = model
        self.key = key
        self.seesImages = seesImages
        self.http = http
    }

    /// Gemini (free tier). The model is the owner's to change in Settings when Google renames it.
    public static func gemini(key: String, model: String = "gemini-flash-latest",
                              http: HTTP = URLSessionHTTP()) -> OpenAICompatModel {
        OpenAICompatModel(name: "Gemini (Google)", endpoint: geminiEndpoint,
                          model: model.isEmpty ? "gemini-flash-latest" : model, key: key,
                          seesImages: true, http: http)
    }

    /// Z.ai's older free model, the backup when GLM-4.7-Flash is overloaded (HTTP 429, the
    /// owner's phone and tablet 2026-12-20). docs.z.ai/guides/overview/pricing, read
    /// 2026-12-20: GLM-4.7-Flash and GLM-4.5-Flash both Free for input and output.
    public static func zaiBackup(key: String, http: HTTP = URLSessionHTTP()) -> OpenAICompatModel {
        OpenAICompatModel(name: "GLM 4.5 (Z.ai)", model: "glm-4.5-flash", key: key, http: http)
    }

    /// Groq (free tier): fast text answers, a backup when Gemini is busy.
    public static func groq(key: String, model: String = "llama-3.3-70b-versatile",
                            http: HTTP = URLSessionHTTP()) -> OpenAICompatModel {
        OpenAICompatModel(name: "Groq", endpoint: groqEndpoint,
                          model: model.isEmpty ? "llama-3.3-70b-versatile" : model, key: key,
                          http: http)
    }

    public func reply(system: String, messages: [Message], tools: [ToolSpec]) async throws -> Reply {
        var msgs: [[String: Any]] = [["role": "system", "content": system]]
        for m in messages {
            switch m.role {
            case .user:
                if seesImages, let jpeg = m.imageJPEG {
                    msgs.append(["role": "user", "content": [
                        ["type": "text", "text": m.text],
                        ["type": "image_url", "image_url":
                            ["url": "data:image/jpeg;base64," + jpeg.base64EncodedString()]],
                    ]])
                } else {
                    msgs.append(["role": "user", "content": m.text])
                }
            case .tool: msgs.append(["role": "tool", "tool_call_id": m.toolCallID ?? "",
                                     "content": m.text])
            case .assistant:
                var a: [String: Any] = ["role": "assistant", "content": m.text]
                if !m.toolCalls.isEmpty {
                    a["tool_calls"] = m.toolCalls.map { c -> [String: Any] in
                        let args = (try? JSONSerialization.data(withJSONObject: c.arguments))
                            .map { String(decoding: $0, as: UTF8.self) } ?? "{}"
                        return ["id": c.id, "type": "function",
                                "function": ["name": c.name, "arguments": args]]
                    }
                }
                msgs.append(a)
            }
        }
        var body: [String: Any] = ["model": model, "messages": msgs]
        if !tools.isEmpty {
            body["tools"] = tools.map {
                ["type": "function", "function": ["name": $0.name, "description": $0.description,
                                                  "parameters": $0.schema]]
            }
        }
        var req = URLRequest(url: endpoint, timeoutInterval: 120)
        req.httpMethod = "POST"
        req.setValue("Bearer \(key)", forHTTPHeaderField: "Authorization")
        req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        req.httpBody = try JSONSerialization.data(withJSONObject: body)
        let (data, status) = try await http.send(req)
        try check(status, data, name)
        let o = try object(data)
        guard let choice = (o["choices"] as? [[String: Any]])?.first,
              let msg = choice["message"] as? [String: Any] else {
            throw ModelError.failed("\(name) sent no answer")
        }
        let calls = (msg["tool_calls"] as? [[String: Any]] ?? []).compactMap { c -> ToolCall? in
            guard let f = c["function"] as? [String: Any], let n = f["name"] as? String else {
                return nil
            }
            return ToolCall(id: c["id"] as? String ?? UUID().uuidString, name: n,
                            arguments: stringArgs(f["arguments"]))
        }
        return Reply(text: msg["content"] as? String ?? "", toolCalls: calls, model: name)
    }
}

/// Anthropic's Messages API (Claude): the one brain that can look at a photo.
public struct ClaudeModel: Model {
    public let name: String
    public let seesImages = true
    let model: String
    let key: String
    let http: HTTP

    public static let endpoint = URL(string: "https://api.anthropic.com/v1/messages")!

    public init(name: String = "Claude", model: String = "claude-sonnet-5-5", key: String,
                http: HTTP = URLSessionHTTP()) {
        self.name = name
        self.model = model
        self.key = key
        self.http = http
    }

    public func reply(system: String, messages: [Message], tools: [ToolSpec]) async throws -> Reply {
        var msgs: [[String: Any]] = []
        func add(_ role: String, _ blocks: [[String: Any]]) {
            if let last = msgs.last, last["role"] as? String == role,   // results join one turn
               var prev = last["content"] as? [[String: Any]] {
                prev += blocks
                msgs[msgs.count - 1]["content"] = prev
            } else {
                msgs.append(["role": role, "content": blocks])
            }
        }
        for m in messages {
            switch m.role {
            case .user:
                var blocks: [[String: Any]] = []
                if let jpeg = m.imageJPEG {
                    blocks.append(["type": "image", "source": [
                        "type": "base64", "media_type": "image/jpeg",
                        "data": jpeg.base64EncodedString()]])
                }
                blocks.append(["type": "text", "text": m.text])
                add("user", blocks)
            case .tool:
                add("user", [["type": "tool_result", "tool_use_id": m.toolCallID ?? "",
                              "content": m.text]])
            case .assistant:
                var blocks: [[String: Any]] = []
                if !m.text.isEmpty { blocks.append(["type": "text", "text": m.text]) }
                for c in m.toolCalls {
                    blocks.append(["type": "tool_use", "id": c.id, "name": c.name,
                                   "input": c.arguments])
                }
                add("assistant", blocks)
            }
        }
        var body: [String: Any] = ["model": model, "max_tokens": 1024, "system": system,
                                   "messages": msgs]
        if !tools.isEmpty {
            body["tools"] = tools.map {
                ["name": $0.name, "description": $0.description, "input_schema": $0.schema]
            }
        }
        var req = URLRequest(url: ClaudeModel.endpoint, timeoutInterval: 120)
        req.httpMethod = "POST"
        req.setValue(key, forHTTPHeaderField: "x-api-key")
        req.setValue("2023-06-01", forHTTPHeaderField: "anthropic-version")
        req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        req.httpBody = try JSONSerialization.data(withJSONObject: body)
        let (data, status) = try await http.send(req)
        try check(status, data, name)
        let o = try object(data)
        var text = ""
        var calls: [ToolCall] = []
        for b in o["content"] as? [[String: Any]] ?? [] {
            if b["type"] as? String == "text" { text += b["text"] as? String ?? "" }
            if b["type"] as? String == "tool_use", let n = b["name"] as? String {
                calls.append(ToolCall(id: b["id"] as? String ?? UUID().uuidString, name: n,
                                      arguments: stringArgs(b["input"])))
            }
        }
        return Reply(text: text, toolCalls: calls, model: name)
    }
}

/// The owner's order: the first model that answers wins; a busy or broken one hands over.
/// A photo goes only to a model that sees; any other turn may go to any of them.
public struct Fallback: Model {
    public let models: [Model]
    public var name: String { models.map(\.name).joined(separator: " → ") }
    public var seesImages: Bool { models.contains { $0.seesImages } }

    public init(_ models: [Model]) { self.models = models }

    public func reply(system: String, messages: [Message], tools: [ToolSpec]) async throws -> Reply {
        let photo = messages.contains { $0.imageJPEG != nil }
        let usable = photo ? models.filter(\.seesImages) : models
        if models.isEmpty { throw ModelError.noModel }
        if usable.isEmpty { throw ModelError.cannotSee }
        var why: [String] = []
        for m in usable {
            do {
                return try await m.reply(system: system, messages: messages, tools: tools)
            } catch let e as ModelError {
                why.append("\(e)")
            } catch {
                why.append("\(m.name): \(error.localizedDescription)")
            }
        }
        throw ModelError.failed(why.joined(separator: "; "))
    }
}
