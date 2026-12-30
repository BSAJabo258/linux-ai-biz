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
                    Text("Opens over the whole screen, like the tablet: World, Workstation, "
                         + "Tasks and Jarvis. Exit full screen (top corner) shows the bar.")
                        .foregroundStyle(.secondary)
                    Button { showWorld = true } label: {
                        Label("Open the laptop full screen", systemImage: "arrow.up.left.and.arrow.down.right")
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
                LaptopScreen()
            }
        }
    }
}

struct LaptopPage: UIViewRepresentable {
    let url: URL
    var edgeToEdge = false
    /// Said back to the screen: (live, what happened), like the tablet's status line.
    var onStatus: (Bool, String) -> Void = { _, _ in }

    func makeUIView(context: Context) -> WKWebView {
        let cfg = WKWebViewConfiguration()
        cfg.websiteDataStore = .nonPersistent()       // nothing of the page kept on the phone
        cfg.allowsInlineMediaPlayback = true
        let web = WKWebView(frame: .zero, configuration: cfg)
        web.navigationDelegate = context.coordinator
        web.uiDelegate = context.coordinator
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

    func makeCoordinator() -> Guard { Guard(laptop: url, onStatus: onStatus) }

    final class Guard: NSObject, WKNavigationDelegate, WKUIDelegate {
        let laptop: URL
        let onStatus: (Bool, String) -> Void
        init(laptop: URL, onStatus: @escaping (Bool, String) -> Void) {
            self.laptop = laptop
            self.onStatus = onStatus
        }

        func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction,
                     decisionHandler: @escaping @MainActor (WKNavigationActionPolicy) -> Void) {
            guard let u = action.request.url else { return decisionHandler(.cancel) }
            decisionHandler(Laptop.allowed(u, laptop: laptop) || u.scheme == "about"
                            ? .allow : .cancel)
        }

        func webView(_ webView: WKWebView, decidePolicyFor response: WKNavigationResponse,
                     decisionHandler: @escaping @MainActor (WKNavigationResponsePolicy) -> Void) {
            if let h = response.response as? HTTPURLResponse, response.isForMainFrame,
               h.statusCode != 200 {
                onStatus(false, h.statusCode == 403
                         ? "the laptop refused the key (403): check it in Settings"
                         : "the laptop answered \(h.statusCode)")
            }
            decisionHandler(.allow)
        }

        func webView(_ webView: WKWebView, didFinish nav: WKNavigation!) {
            if webView.url?.scheme == "https" { onStatus(true, "live · Tailscale") }
        }

        // The laptop's own Jarvis page may use the microphone (hold to talk); nothing else may,
        // and never the camera from here. iOS still asks once for the app's own permission.
        func webView(_ webView: WKWebView, requestMediaCapturePermissionFor origin: WKSecurityOrigin,
                     initiatedByFrame frame: WKFrameInfo, type: WKMediaCaptureType,
                     decisionHandler: @escaping @MainActor (WKPermissionDecision) -> Void) {
            let own = origin.protocol == "https" && origin.host == laptop.host
            decisionHandler(own && type == .microphone ? .grant : .deny)
        }

        // A link the page opens in a new window (window.open) opens here instead, if it is
        // the laptop's own; anything else is refused, as for a click.
        func webView(_ webView: WKWebView, createWebViewWith cfg: WKWebViewConfiguration,
                     for action: WKNavigationAction, windowFeatures: WKWindowFeatures) -> WKWebView? {
            if let u = action.request.url, Laptop.allowed(u, laptop: laptop) {
                webView.load(URLRequest(url: u))
            }
            return nil
        }

        func webView(_ webView: WKWebView, didFailProvisionalNavigation nav: WKNavigation!,
                     withError error: Error) { failed(webView, error) }

        func webView(_ webView: WKWebView, didFail nav: WKNavigation!, withError error: Error) {
            failed(webView, error)
        }

        private func failed(_ webView: WKWebView, _ error: Error) {
            let why = error.localizedDescription
            onStatus(false, "not connected: \(why) · retrying")
            let safe = why.replacingOccurrences(of: "&", with: "&amp;")
                .replacingOccurrences(of: "<", with: "&lt;")
            let html = "<body style='background:#080b12;color:#dce7f7;font:17px -apple-system;"
                + "padding:24px'><h3>The laptop did not answer</h3><p>Is it on, with Tailscale "
                + "running on it and on this phone? Trying again every 15 seconds.</p>"
                + "<p style='color:#8797ae'>\(safe)</p></body>"
            webView.loadHTMLString(html, baseURL: nil)
        }
    }
}
#endif
