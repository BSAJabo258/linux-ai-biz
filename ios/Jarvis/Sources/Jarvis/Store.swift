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
        var glm: [Model] = []
        var claude: [Model] = []
        if !zaiKey.isEmpty { glm.append(OpenAICompatModel(key: zaiKey)) }
        if !claudeKey.isEmpty { claude.append(ClaudeModel(key: claudeKey)) }
        jarvis.model = Fallback(claudeFirst ? claude + glm : glm + claude)
        jarvis.callMe = callMe
    }

    var hasModel: Bool { !zaiKey.isEmpty || !claudeKey.isEmpty }
    var laptopPage: URL? { Laptop.page(address: laptopAddress, key: laptopKey) }
}
#endif
