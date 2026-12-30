// The Personal AI Assistant demonstration: a chat with the AI company the customer picks, the
// key in this iPhone's Keychain, sent only to that company.
#if canImport(UIKit)
import Security
import StudioCore
import SwiftUI

enum Keychain {
    static func get(_ name: String) -> String {
        let q: [String: Any] = [kSecClass as String: kSecClassGenericPassword, kSecAttrService as String: "bau.studio",
                                kSecAttrAccount as String: name, kSecReturnData as String: true]
        var out: AnyObject?
        guard SecItemCopyMatching(q as CFDictionary, &out) == errSecSuccess, let d = out as? Data else { return "" }
        return String(decoding: d, as: UTF8.self)
    }
    static func set(_ name: String, _ value: String) {
        let q: [String: Any] = [kSecClass as String: kSecClassGenericPassword, kSecAttrService as String: "bau.studio",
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

struct AssistantView: View {
    let spec: DemoSpec
    @AppStorage("assistantProvider") private var providerID = "groq"
    @State private var key = ""
    @State private var history: [(role: String, text: String)] = []
    @State private var input = ""
    @State private var busy = false
    @State private var error = ""

    var provider: Provider { Provider.all.first { $0.id == providerID } ?? Provider.all[0] }

    var body: some View {
        VStack(spacing: 0) {
            List {
                Section {
                    Text(spec.problem).font(.caption)
                    Picker("AI company", selection: $providerID) { ForEach(Provider.all) { Text($0.name).tag($0.id) } }
                    SecureField("Key for \(provider.name)", text: $key)
                        .onSubmit { Keychain.set(providerID, key) }
                }
                ForEach(Array(history.enumerated()), id: \.offset) { _, m in
                    Text(m.text).textSelection(.enabled)
                        .frame(maxWidth: .infinity, alignment: m.role == "user" ? .trailing : .leading)
                        .foregroundStyle(m.role == "user" ? .mint : .primary)
                }
                if busy { ProgressView() }
                if !error.isEmpty { Text(error).foregroundStyle(.orange) }
            }
            HStack {
                TextField("Ask something", text: $input, axis: .vertical).textFieldStyle(.roundedBorder)
                Button("Send") { send() }.disabled(input.isEmpty || busy)
            }.padding()
        }
        .navigationTitle(spec.name)
        .navigationBarTitleDisplayMode(.inline)
        .onAppear { key = Keychain.get(providerID) }
        .onChange(of: providerID) { _, p in key = Keychain.get(p) }
    }

    func send() {
        Keychain.set(providerID, key)
        history.append(("user", input))
        input = ""
        busy = true
        error = ""
        let h = history, p = provider, k = key
        Task {
            do { history.append(("assistant", try await Assistant().ask(h, provider: p, key: k))) }
            catch { self.error = "\(error)" }
            busy = false
        }
    }
}
#endif
