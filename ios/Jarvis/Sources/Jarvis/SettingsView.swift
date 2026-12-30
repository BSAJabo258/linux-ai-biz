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
                    SecureField("Gemini key (free)", text: $store.geminiKey)
                    SecureField("Groq key (free)", text: $store.groqKey)
                } header: {
                    Text("Jarvis's brain (free)")
                } footer: {
                    Text("Gemini: free key at aistudio.google.com/apikey (sign in with Google, "
                         + "Create API key). It can look at photos. Groq: free key at "
                         + "console.groq.com/keys, a fast backup when Gemini is busy. Keys stay "
                         + "in this iPhone's Keychain and go only to their own company.")
                }
                Section {
                    TextField("Gemini model", text: store.$geminiModel)
                        .textInputAutocapitalization(.never).autocorrectionDisabled()
                    TextField("Groq model", text: store.$groqModel)
                        .textInputAutocapitalization(.never).autocorrectionDisabled()
                    SecureField("Z.ai API key (optional)", text: $store.zaiKey)
                    SecureField("Claude API key (optional, paid)", text: $store.claudeKey)
                    Toggle("Ask Claude first", isOn: store.$claudeFirst)
                } header: {
                    Text("More brains")
                } footer: {
                    Text("Change a model name only if the company renames it. A busy brain "
                         + "hands the question to the next one.")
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
