#if canImport(UIKit)
import SwiftUI

struct SettingsView: View {
    @EnvironmentObject var store: Store

    var body: some View {
        NavigationStack {
            Form {
                Section("You") {
                    TextField("What Jarvis calls you", text: store.$callMe)
                    Toggle("Jarvis answers out loud", isOn: store.$speak)
                }
                Section {
                    SecureField("Z.ai API key", text: $store.zaiKey)
                    SecureField("Claude (Anthropic) API key", text: $store.claudeKey)
                    Toggle("Ask Claude first", isOn: store.$claudeFirst)
                } header: {
                    Text("Jarvis's brain")
                } footer: {
                    Text("Keys stay in this iPhone's Keychain and go only to their own company. "
                         + "A busy model hands the question to the other one. Only Claude can "
                         + "look at photos.")
                }
                Section {
                    TextField("https://your-laptop.ts.net", text: store.$laptopAddress)
                        .keyboardType(.URL).textInputAutocapitalization(.never)
                        .autocorrectionDisabled()
                    SecureField("Jarvis's key (k=… in bau jarvis url)", text: $store.laptopKey)
                } header: {
                    Text("My laptop")
                } footer: {
                    Text(store.laptopAddress.isEmpty || store.laptopPage != nil
                         ? "On the laptop, bau jarvis phone prints the address."
                         : "Needs an https address and the key from bau jarvis url.")
                }
                Section("Notes on this phone") {
                    Text("\(store.jarvis.tools.notes.all.count) notes")
                }
            }
            .navigationTitle("Settings")
            .onDisappear { store.refresh() }
        }
    }
}
#endif
