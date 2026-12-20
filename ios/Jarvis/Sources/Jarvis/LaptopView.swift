// The laptop's Jarvis page (/world): cards to accept, the workstation, the business. Only
// when the owner set its https address and key; the view never leaves the laptop's host.
#if canImport(UIKit)
import JarvisCore
import SwiftUI
import WebKit

struct LaptopView: View {
    @EnvironmentObject var store: Store
    @State private var showWorld = false

    var body: some View {
        NavigationStack {
            VStack(alignment: .leading, spacing: 12) {
                Text("Your laptop's Jarvis").font(.title2.bold())
                if store.laptopPage != nil {
                    Text("The virtual AI world opens over the whole screen. Close it with the "
                         + "x in the top corner.")
                        .foregroundStyle(.secondary)
                    Button { showWorld = true } label: {
                        Label("Open the world full screen", systemImage: "arrow.up.left.and.arrow.down.right")
                            .frame(maxWidth: .infinity)
                    }
                    .buttonStyle(.borderedProminent)
                } else {
                    Text("When the laptop is on and Tailscale is running on both, this tab "
                         + "shows its Jarvis: cards to accept, the workstation and the money. "
                         + "On the laptop, run bau jarvis phone, then put the https address "
                         + "and Jarvis's key in Settings.")
                        .foregroundStyle(.secondary)
                }
                Spacer()
            }
            .padding()
            .navigationTitle("My laptop")
            .onAppear { if store.laptopPage != nil { showWorld = true } }
            .fullScreenCover(isPresented: $showWorld) {
                if let page = store.laptopPage { WorldScreen(url: page) }
            }
        }
    }
}

struct LaptopPage: UIViewRepresentable {
    let url: URL
    var edgeToEdge = false

    func makeUIView(context: Context) -> WKWebView {
        let cfg = WKWebViewConfiguration()
        cfg.websiteDataStore = .nonPersistent()       // nothing of the page kept on the phone
        cfg.allowsInlineMediaPlayback = true
        let web = WKWebView(frame: .zero, configuration: cfg)
        web.navigationDelegate = context.coordinator
        web.isOpaque = false
        web.backgroundColor = .black
        web.scrollView.backgroundColor = .black
        if edgeToEdge {
            // the page handles the notch and home bar itself (env(safe-area-inset-*))
            web.scrollView.contentInsetAdjustmentBehavior = .never
            web.scrollView.bounces = false
        }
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
