// The laptop's Jarvis page (/world): cards to accept, the workstation, the business. Only
// when the owner set its https address and key; the view never leaves the laptop's host.
#if canImport(UIKit)
import JarvisCore
import SwiftUI
import WebKit

struct LaptopView: View {
    @EnvironmentObject var store: Store
    @State private var reload = 0

    var body: some View {
        NavigationStack {
            Group {
                if let page = store.laptopPage {
                    LaptopPage(url: page).id(reload)
                } else {
                    VStack(alignment: .leading, spacing: 12) {
                        Text("Your laptop's Jarvis").font(.title2.bold())
                        Text("When the laptop is on and Tailscale is running on both, this tab "
                             + "shows its Jarvis: cards to accept, the workstation and the money. "
                             + "On the laptop, run bau jarvis phone, then put the https address "
                             + "and Jarvis's key in Settings.")
                            .foregroundStyle(.secondary)
                    }
                    .padding()
                }
            }
            .navigationTitle("My laptop")
            .toolbar {
                if store.laptopPage != nil {
                    Button { reload += 1 } label: { Image(systemName: "arrow.clockwise") }
                        .accessibilityLabel("Reload")
                }
            }
        }
    }
}

struct LaptopPage: UIViewRepresentable {
    let url: URL

    func makeUIView(context: Context) -> WKWebView {
        let cfg = WKWebViewConfiguration()
        cfg.websiteDataStore = .nonPersistent()       // nothing of the page kept on the phone
        let web = WKWebView(frame: .zero, configuration: cfg)
        web.navigationDelegate = context.coordinator
        web.isOpaque = false
        web.backgroundColor = .black
        web.load(URLRequest(url: url))
        return web
    }

    func updateUIView(_ web: WKWebView, context: Context) {}

    func makeCoordinator() -> Guard { Guard(laptop: url) }

    final class Guard: NSObject, WKNavigationDelegate {
        let laptop: URL
        init(laptop: URL) { self.laptop = laptop }

        func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction,
                     decisionHandler: @escaping @MainActor (WKNavigationActionPolicy) -> Void) {
            guard let u = action.request.url else { return decisionHandler(.cancel) }
            decisionHandler(Laptop.allowed(u, laptop: laptop) || u.scheme == "about"
                            ? .allow : .cancel)
        }

        func webView(_ webView: WKWebView, didFailProvisionalNavigation nav: WKNavigation!,
                     withError error: Error) {
            let html = "<body style='background:#000;color:#ccc;font:17px -apple-system;"
                + "padding:24px'><h3>The laptop did not answer</h3><p>Is it on, with Tailscale "
                + "running on it and on this phone? Then press reload.</p></body>"
            webView.loadHTMLString(html, baseURL: nil)
        }
    }
}
#endif
