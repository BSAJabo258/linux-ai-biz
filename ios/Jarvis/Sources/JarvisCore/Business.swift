// The Business tab (the owner's ask 2026-12-26: the phone app does the business work). It reads
// the department desk from the laptop's Jarvis (GET /api/desk, src/bau/desk.py, docs/DESK.md)
// the same way the Workstation tab reads its page, and asks the phone's own brains for the words:
// the first message to a lead, a video for an affiliate offer, hook lines for a campaign clip,
// posts for a product, the day's plan. What must be in a text (the disclosure, the campaign's
// own caption and hashtags, the product's link) is put there by this code, never left to the
// model. Nothing is sent or posted from here: the owner copies each text and sends it himself.
// The same rules as the tablet's coach (android/appcore/.../Business.java).

import Foundation
#if canImport(FoundationNetworking)
import FoundationNetworking
#endif

public struct DeskLead: Decodable, Sendable, Identifiable, Equatable {
    public var id: String, name: String, url: String, trade: String, city: String
    public var score: Int, offer: String, offerPrice: String, gaps: [String]
    enum K: String, CodingKey { case id, name, url, trade, city, score, offer, offer_price, gaps }
    public init(from d: Decoder) throws {
        let c = try d.container(keyedBy: K.self)
        name = (try? c.decode(String.self, forKey: .name)) ?? ""
        id = (try? c.decode(String.self, forKey: .id)) ?? name
        url = (try? c.decode(String.self, forKey: .url)) ?? ""
        trade = (try? c.decode(String.self, forKey: .trade)) ?? ""
        city = (try? c.decode(String.self, forKey: .city)) ?? ""
        score = (try? c.decode(Int.self, forKey: .score)) ?? 0
        offer = (try? c.decode(String.self, forKey: .offer)) ?? ""
        offerPrice = (try? c.decode(String.self, forKey: .offer_price)) ?? ""
        gaps = ((try? c.decode([String?].self, forKey: .gaps)) ?? []).compactMap { $0 }
    }
}

public struct DeskOffer: Decodable, Sendable, Identifiable, Equatable {
    public var id: String, merchant: String, product: String, commission: String
    public var link: String, disclosure: String, channels: [String], keywords: [String]
    enum K: String, CodingKey { case id, merchant, product, commission, link, disclosure, channels, keywords }
    public init(from d: Decoder) throws {
        let c = try d.container(keyedBy: K.self)
        merchant = (try? c.decode(String.self, forKey: .merchant)) ?? ""
        id = (try? c.decode(String.self, forKey: .id)) ?? merchant
        product = (try? c.decode(String.self, forKey: .product)) ?? ""
        commission = (try? c.decode(String.self, forKey: .commission)) ?? ""
        link = (try? c.decode(String.self, forKey: .link)) ?? ""
        disclosure = (try? c.decode(String.self, forKey: .disclosure)) ?? ""
        channels = (try? c.decode([String].self, forKey: .channels)) ?? []
        keywords = (try? c.decode([String].self, forKey: .keywords)) ?? []
    }
}

public struct DeskCampaign: Decodable, Sendable, Identifiable, Equatable {
    public var id: String, name: String, network: String, caption: String
    public var hashtags: [String], platforms: [String], seconds: Int, ratePer1k: Double
    enum K: String, CodingKey { case id, name, network, caption, hashtags, platforms, seconds, rate_per_1k }
    public init(from d: Decoder) throws {
        let c = try d.container(keyedBy: K.self)
        name = (try? c.decode(String.self, forKey: .name)) ?? ""
        id = (try? c.decode(String.self, forKey: .id)) ?? name
        network = (try? c.decode(String.self, forKey: .network)) ?? ""
        caption = (try? c.decode(String.self, forKey: .caption)) ?? ""
        hashtags = (try? c.decode([String].self, forKey: .hashtags)) ?? []
        platforms = (try? c.decode([String].self, forKey: .platforms)) ?? []
        seconds = (try? c.decode(Int.self, forKey: .seconds)) ?? 0
        ratePer1k = (try? c.decode(Double.self, forKey: .rate_per_1k)) ?? 0
    }
}

public struct DeskProduct: Decodable, Sendable, Identifiable, Equatable {
    public var name: String, price: String, link: String, published: Bool, sales: Int
    public var id: String { link.isEmpty ? name : link }
    enum K: String, CodingKey { case name, formatted_price, short_url, published, sales_count }
    public init(from d: Decoder) throws {
        let c = try d.container(keyedBy: K.self)
        name = (try? c.decode(String.self, forKey: .name)) ?? ""
        price = (try? c.decode(String.self, forKey: .formatted_price)) ?? ""
        link = (try? c.decode(String.self, forKey: .short_url)) ?? ""
        published = (try? c.decode(Bool.self, forKey: .published)) ?? false
        sales = (try? c.decode(Int.self, forKey: .sales_count)) ?? 0
    }
}

public struct DeskWorker: Decodable, Sendable, Equatable {
    public var name: String, role: String, look: String, health: Int
    enum K: String, CodingKey { case name, role, look, health }
    public init(from d: Decoder) throws {
        let c = try d.container(keyedBy: K.self)
        role = (try? c.decode(String.self, forKey: .role)) ?? ""
        name = (try? c.decode(String.self, forKey: .name)) ?? role
        look = (try? c.decode(String.self, forKey: .look)) ?? ""
        health = Int((try? c.decode(Double.self, forKey: .health)) ?? 0)
    }
}

/// The whole desk as the laptop sends it: department -> {next, state}.
public struct Desk: Decodable, Sendable, Equatable {
    public static let order = ["sales", "services", "affiliate", "clips", "products", "platforms", "floor"]
    public var next: [String: String] = [:]
    public var leads: [DeskLead] = []
    public var offers: [DeskOffer] = []
    public var campaigns: [DeskCampaign] = []
    public var products: [DeskProduct] = []
    public var offerNames: [String: String] = [:]
    public var offerPrices: [String: String] = [:]
    public var orders = 0
    public var workers: [DeskWorker] = []

    struct Named: Decodable { var name: String?; var price: String? }
    struct Dept<S: Decodable>: Decodable { var next: String?; var state: S? }
    struct Sales: Decodable { var top_leads: [DeskLead]? }
    struct Services: Decodable { var offers: [String: Named]?; var orders: [JSONValue]? }
    struct Floor: Decodable { var workers: [DeskWorker]? }
    struct Affiliate: Decodable { var offers: [DeskOffer]? }
    struct Clips: Decodable { var campaigns: [DeskCampaign]? }
    struct Products: Decodable { var on_gumroad: [DeskProduct]? }
    struct AnyDept: Decodable { var next: String? }
    struct Dyn: CodingKey {
        var stringValue: String; var intValue: Int? { nil }
        init(stringValue s: String) { stringValue = s }
        init?(intValue: Int) { nil }
    }

    public init(from d: Decoder) throws {
        let c = try d.container(keyedBy: Dyn.self)
        for k in c.allKeys { next[k.stringValue] = (try? c.decode(AnyDept.self, forKey: k))?.next ?? "" }
        leads = (try? c.decode(Dept<Sales>.self, forKey: Dyn(stringValue: "sales")))?.state?.top_leads ?? []
        offers = (try? c.decode(Dept<Affiliate>.self, forKey: Dyn(stringValue: "affiliate")))?.state?.offers ?? []
        campaigns = (try? c.decode(Dept<Clips>.self, forKey: Dyn(stringValue: "clips")))?.state?.campaigns ?? []
        products = ((try? c.decode(Dept<Products>.self, forKey: Dyn(stringValue: "products")))?.state?.on_gumroad ?? [])
            .filter(\.published)
        let services = (try? c.decode(Dept<Services>.self, forKey: Dyn(stringValue: "services")))?.state
        offerNames = (services?.offers ?? [:]).compactMapValues(\.name)
        offerPrices = (services?.offers ?? [:]).compactMapValues(\.price)
        orders = services?.orders?.count ?? 0
        workers = (try? c.decode(Dept<Floor>.self, forKey: Dyn(stringValue: "floor")))?.state?.workers ?? []
    }

    public func offerName(_ key: String) -> String { offerNames[key] ?? key }
}

public enum Business {
    public static let rules =
        "You are the owner's business helper on his phone. Plain words, short. Use only the facts given "
        + "to you: never invent prices, results, reviews, numbers, clients or promises. You draft; the owner "
        + "sends, posts and sells, so never say you sent or posted anything. Adults only."

    static let risky = try! NSRegularExpression(
        pattern: "\\b(guarantee[ds]?|risk[- ]free|get rich|passive income|make \\$\\d[\\d,]*|minors?|kids?|child(ren)?|teens?|underage)\\b",
        options: [.caseInsensitive])

    /// Each department's next step, in the desk's own words.
    public static func briefing(_ d: Desk) -> String {
        Desk.order.compactMap { k in
            guard let n = d.next[k], !n.isEmpty else { return nil }
            return k.prefix(1).uppercased() + k.dropFirst() + ": " + n
        }.joined(separator: "\n")
    }

    /// Risky words in a draft, for the owner to look at before he sends it.
    public static func warnings(_ text: String) -> [String] {
        var out: [String] = []
        let ns = text as NSString
        for m in risky.matches(in: text, range: NSRange(location: 0, length: ns.length)) {
            let w = ns.substring(with: m.range).lowercased()
            if !out.contains(w) { out.append(w) }
        }
        return out
    }

    public static func planDay(_ d: Desk) -> String {
        var b = "The business today:\n" + briefing(d)
        for l in d.leads.prefix(5) { b += "\nLead: \(l.name) (\(l.trade), score \(l.score))" }
        for o in d.offers { b += "\nAffiliate offer: \(o.merchant), \(o.product)" }
        for p in d.products { b += "\nProduct: \(p.name) \(p.price)" }
        return b + "\nMake my business plan for today: at most 5 steps, the step closest to money first, "
            + "each something I can finish today in under an hour. Use only what is above. Numbered list, one line each."
    }

    public static func pitch(_ d: Desk, _ l: DeskLead) -> String {
        var b = "Business: \(l.name), a \(l.trade) in \(l.city).\nTheir website: \(l.url)\nWhat their own pages lack, as checked:\n"
        for g in l.gaps { b += "- \(g)\n" }
        b += "My package: \(d.offerName(l.offer))" + (l.offerPrice.isEmpty ? "" : ", $\(l.offerPrice)") + ".\n"
        return b + "Write my first message to the owner of this business: 60 to 140 words, friendly and plain, name "
            + "the business, mention one or two of the gaps above exactly as facts, say what my package fixes, ask if "
            + "they want it. No promises of results, no numbers that are not above, no phone numbers or emails. End with: [your name]."
    }

    public static func script(_ o: DeskOffer) -> String {
        "Affiliate offer: \(o.merchant), \(o.product).\nKeywords people search: \(o.keywords.joined(separator: ", ")).\n"
            + "Write one original short video for \(o.channels.joined(separator: ", ")): a hook for the first two seconds, "
            + "a script under 45 seconds (a demonstration, a comparison or a practical tip), on-screen text, and a caption. "
            + "No invented results, prices, reviews or earnings claims."
    }

    /// The script with the disclosure as the caption's required first line and the link at the end.
    public static func withDisclosure(_ text: String, _ o: DeskOffer) -> String {
        var b = o.disclosure.isEmpty ? "" : "CAPTION FIRST LINE (required): \(o.disclosure)\n\n"
        b += text.trimmingCharacters(in: .whitespacesAndNewlines)
        if !o.link.isEmpty { b += "\n\nLink: \(o.link)" }
        return b
    }

    public static func hooks(_ c: DeskCampaign) -> String {
        "Campaign: \(c.name). Clips are \(c.seconds) seconds, vertical, for \(c.platforms.joined(separator: ", ")).\n"
            + "Their required caption: \(c.caption)\nWrite 5 different hook lines to put before that caption, each under 80 "
            + "characters, that make someone stop scrolling. No spoilers, no false claims. One per line, numbered."
    }

    /// The numbered lines of the model's answer.
    public static func lines(_ text: String) -> [String] {
        text.split(separator: "\n").compactMap { raw in
            let l = raw.trimmingCharacters(in: .whitespaces)
            guard let r = l.range(of: "^\\d+[.)]\\s*", options: .regularExpression) else { return nil }
            let rest = l[r.upperBound...].trimmingCharacters(in: .whitespaces)
            return rest.isEmpty ? nil : rest
        }
    }

    /// One hook with the campaign's own caption, hashtags and the paid-clip label, as it must be posted.
    public static func caption(_ hook: String, _ c: DeskCampaign) -> String {
        let h = hook.replacingOccurrences(of: "^\\s*\\d+[.)]\\s*", with: "", options: .regularExpression)
            .trimmingCharacters(in: .whitespaces)
        let tags = c.hashtags.map { "#" + ($0.hasPrefix("#") ? String($0.dropFirst()) : $0) } + ["#ad"]
        return h + "\n" + c.caption.trimmingCharacters(in: .whitespaces) + "\n" + tags.joined(separator: " ")
    }

    public static func post(_ p: DeskProduct) -> String {
        "My product: \(p.name), \(p.price) on Gumroad.\nWrite three short posts that share it: one for TikTok, one for "
            + "Instagram, one for X. Each says plainly what it is and who it helps. No promises of money or results. "
            + "Do not add a link: I add it."
    }

    /// Where the money stands, from the desk's own numbers only.
    public static func moneyReport(_ d: Desk) -> String {
        var b = "The numbers on the desk:\nService orders: \(d.orders)\n"
        for k in d.offerNames.keys.sorted() { b += "Package \(d.offerNames[k]!): $\(d.offerPrices[k] ?? "")\n" }
        for p in d.products { b += "Product \(p.name) \(p.price), \(p.sales) sold\n" }
        return b + "Write my money report: what is earning, what is not yet, and the one thing that would bring "
            + "the first or next dollar soonest. Use only these numbers. Short, plain."
    }

    /// A free question to one assistant, with the business as her context.
    public static func askHer(_ d: Desk, name: String, job: String, question: String) -> String {
        planDay(d).components(separatedBy: "\nMake my business plan").first! + "\nYou are \(name), the team's \(job). "
            + "Answer as her, briefly.\nMy question: \(question)"
    }

    public static func withLink(_ text: String, _ p: DeskProduct) -> String {
        text.trimmingCharacters(in: .whitespacesAndNewlines) + (p.link.isEmpty ? "" : "\n\nLink: \(p.link)")
    }

    /// One text from the phone's brains: no tools, just the words.
    public static func write(_ prompt: String, model: Model) async throws -> String {
        try await model.reply(system: rules, messages: [Message(role: .user, text: prompt)], tools: []).text
    }
}

public struct DeskClient: Sendable {
    let http: HTTP
    public init(http: HTTP = URLSessionHTTP()) { self.http = http }

    public func fetch(address: String, key: String) async throws -> Desk {
        guard let page = Laptop.page(address: address, key: key, path: "/api/desk"),
              var c = URLComponents(url: page, resolvingAgainstBaseURL: false),
              let k = c.queryItems?.first(where: { $0.name == "k" })?.value else {
            throw WorkstationError.noLaptop
        }
        c.queryItems = nil                      // the key goes in a header, not the address
        guard let url = c.url else { throw WorkstationError.noLaptop }
        var req = URLRequest(url: url, timeoutInterval: 30)
        req.setValue(k, forHTTPHeaderField: "X-Jarvis-Key")
        req.setValue("application/json", forHTTPHeaderField: "Accept")
        let (data, status) = try await http.send(req)
        if status == 401 || status == 403 { throw WorkstationError.wrongKey }
        guard status == 200 else { throw WorkstationError.unreachable(status) }
        do { return try JSONDecoder().decode(Desk.self, from: data) }
        catch { throw WorkstationError.unreadable }
    }
}
