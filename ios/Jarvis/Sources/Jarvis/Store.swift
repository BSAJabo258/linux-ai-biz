// What the app remembers. Keys live only in the iPhone's Keychain (this device only, after
// first unlock); the rest in UserDefaults. Nothing is ever sent anywhere but the model the
// owner picked, with that model's own key.
#if canImport(UIKit)
import Foundation
import JarvisCore
import Security
import SwiftUI

enum Keychain {
    static let service = "bau.jarvis"

    static func get(_ name: String) -> String {
        let q: [String: Any] = [kSecClass as String: kSecClassGenericPassword,
                                kSecAttrService as String: service,
                                kSecAttrAccount as String: name,
                                kSecReturnData as String: true]
        var out: AnyObject?
        guard SecItemCopyMatching(q as CFDictionary, &out) == errSecSuccess,
              let d = out as? Data else { return "" }
        return String(decoding: d, as: UTF8.self)
    }

    static func set(_ name: String, _ value: String) {
        let q: [String: Any] = [kSecClass as String: kSecClassGenericPassword,
                                kSecAttrService as String: service,
                                kSecAttrAccount as String: name]
        SecItemDelete(q as CFDictionary)
        let v = value.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !v.isEmpty else { return }
        var add = q
        add[kSecValueData as String] = Data(v.utf8)
        add[kSecAttrAccessible as String] = kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly
        SecItemAdd(add as CFDictionary, nil)
    }
}

@MainActor final class Store: ObservableObject {
    @AppStorage("callMe") var callMe = "boss"
    @AppStorage("speak") var speak = true
    @AppStorage("claudeFirst") var claudeFirst = false
    @AppStorage("laptopAddress") var laptopAddress = ""
    @Published var tab = -1                      // over the team: 0 Talk, 1 Workstation, 2 My laptop, 3 Settings; -1 none
    @AppStorage("geminiModel") var geminiModel = "gemini-flash-latest"
    @AppStorage("groqModel") var groqModel = "llama-3.3-70b-versatile"
    @Published var geminiKey = Keychain.get("gemini") {
        didSet { Keychain.set("gemini", geminiKey) }
    }
    @Published var groqKey = Keychain.get("groq") { didSet { Keychain.set("groq", groqKey) } }
    @Published var zaiKey = Keychain.get("zai") { didSet { Keychain.set("zai", zaiKey) } }
    @Published var claudeKey = Keychain.get("claude") {
        didSet { Keychain.set("claude", claudeKey) }
    }
    @Published var laptopKey = Keychain.get("laptop") {
        didSet { Keychain.set("laptop", laptopKey) }
    }

    let jarvis: Jarvis

    init() {
        let docs = FileManager.default.urls(for: .documentDirectory, in: .userDomainMask)[0]
        jarvis = Jarvis(model: Fallback([]),
                        tools: Tools(notes: Notes(file: docs.appendingPathComponent("notes.json"))))
        refresh()
    }

    /// The owner's order of brains, from the keys there are.
    func refresh() {
        // free brains first (Gemini sees photos, Groq is the fast backup), then any paid keys
        var free: [Model] = []
        var glm: [Model] = []
        var claude: [Model] = []
        if !geminiKey.isEmpty { free.append(OpenAICompatModel.gemini(key: geminiKey, model: geminiModel)) }
        if !groqKey.isEmpty { free.append(OpenAICompatModel.groq(key: groqKey, model: groqModel)) }
        if !zaiKey.isEmpty { glm += [OpenAICompatModel(key: zaiKey), OpenAICompatModel.zaiBackup(key: zaiKey)] }
        if !claudeKey.isEmpty { claude.append(ClaudeModel(key: claudeKey)) }
        jarvis.model = Fallback(claudeFirst ? claude + free + glm : free + glm + claude)
        jarvis.callMe = callMe
    }

    var hasModel: Bool { !(geminiKey + groqKey + zaiKey + claudeKey).isEmpty }
    var laptopPage: URL? { Laptop.page(address: laptopAddress, key: laptopKey) }
}
#endif
