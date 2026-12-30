// The AI assistant module: one OpenAI-compatible chat call to the company the customer picks
// (Groq and Google Gemini both offer free keys). The key goes only to that company, in a
// header, over https.

import Foundation
#if canImport(FoundationNetworking)
import FoundationNetworking
#endif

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

public struct Provider: Sendable, Equatable, Identifiable {
    public var id: String
    public var name: String
    public var url: String
    public var model: String
    public static let all = [
        Provider(id: "groq", name: "Groq (free key)", url: "https://api.groq.com/openai/v1/chat/completions",
                 model: "openai/gpt-oss-120b"),
        Provider(id: "gemini", name: "Google Gemini (free key)",
                 url: "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
                 model: "gemini-flash-latest"),
    ]
}

public enum AssistantError: Error, Equatable, CustomStringConvertible {
    case noKey, refused(Int), unreadable
    public var description: String {
        switch self {
        case .noKey: return "Add a key for the AI company in this demo's settings."
        case .refused(let s): return "The AI company answered \(s). Check the key."
        case .unreadable: return "The answer could not be read."
        }
    }
}

public struct Assistant: Sendable {
    let http: HTTP
    public init(http: HTTP = URLSessionHTTP()) { self.http = http }

    public func ask(_ history: [(role: String, text: String)], provider: Provider, key: String,
                    system: String = "You are a helpful assistant on the user's iPhone. Be brief and clear.")
        async throws -> String {
        let k = key.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !k.isEmpty, let url = URL(string: provider.url), url.scheme == "https" else { throw AssistantError.noKey }
        var req = URLRequest(url: url, timeoutInterval: 60)
        req.httpMethod = "POST"
        req.setValue("Bearer \(k)", forHTTPHeaderField: "Authorization")
        req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        req.setValue("bau-studio/1", forHTTPHeaderField: "User-Agent")
        let msgs = [["role": "system", "content": system]] + history.suffix(20).map { ["role": $0.role, "content": $0.text] }
        req.httpBody = try JSONSerialization.data(withJSONObject: ["model": provider.model, "messages": msgs,
                                                                   "max_tokens": 800])
        let (data, status) = try await http.send(req)
        guard status == 200 else { throw AssistantError.refused(status) }
        guard let obj = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
              let msg = ((obj["choices"] as? [[String: Any]])?.first?["message"] as? [String: Any])?["content"] as? String
        else { throw AssistantError.unreadable }
        return msg.trimmingCharacters(in: .whitespacesAndNewlines)
    }
}
