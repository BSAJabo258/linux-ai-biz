// The My laptop tab: when the laptop's Jarvis is reachable (Tailscale serve, docs/IPHONE.md),
// the phone opens its /world page: cards, the workstation, the business. Only https: the
// owner's key travels in the address, so never over plain http.

import Foundation

public enum Laptop {
    /// The /world page for what the owner pasted: the laptop's address and Jarvis's key, or
    /// the whole address `bau jarvis url` printed (https://NAME/?k=KEY). nil when unusable.
    public static func page(address: String, key: String = "", path: String = "/world") -> URL? {
        guard var c = URLComponents(string: address.trimmingCharacters(in: .whitespaces)),
              c.scheme == "https", let host = c.host, !host.isEmpty else { return nil }
        let k = key.isEmpty ? (c.queryItems?.first { $0.name == "k" }?.value ?? "") : key
        guard k.count >= 16, k.allSatisfy({ $0.isLetter || $0.isNumber || $0 == "-" || $0 == "_" })
        else { return nil }
        c.path = path
        c.queryItems = [URLQueryItem(name: "k", value: k)]
        c.fragment = nil
        return c.url
    }

    /// May the page's web view go to this address? Only the laptop's own host, https.
    public static func allowed(_ url: URL, laptop: URL) -> Bool {
        url.scheme == "https" && url.host == laptop.host && url.port == laptop.port
    }
}
