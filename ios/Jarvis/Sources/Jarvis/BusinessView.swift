// The Business tab: the laptop's department desk (GET /api/desk), and the phone's own brains
// writing the texts that make money: the first message to a lead, a video for an affiliate
// offer, hook lines for a campaign clip, posts for a product, the day's plan. What must be in a
// text is put there by JarvisCore's Business, not by the model. The owner copies and sends.
#if canImport(UIKit)
import JarvisCore
import SwiftUI

struct BusinessView: View {
    @EnvironmentObject var store: Store
    @State private var desk: Desk?
    @State private var problem: String?
    @State private var loading = false
    @State private var plan = ""
    private let client = DeskClient()

    var body: some View {
        NavigationStack {
            List {
                if let d = desk {
                    Section("Today") {
                        Text(Business.briefing(d)).font(.callout)
                        Writer(title: "Plan my business day", prompt: Business.planDay(d), finish: { $0 })
                    }
                    Section("Leads: write the first message") {
                        ForEach(d.leads) { l in
                            NavigationLink {
                                LeadScreen(desk: d, lead: l)
                            } label: {
                                Row(title: l.name, sub: "\(l.trade) · score \(l.score) · \(d.offerName(l.offer))")
                            }
                        }
                        if d.leads.isEmpty { Text("No leads yet.").foregroundStyle(.secondary) }
                    }
                    Section("Affiliate offers: write a video") {
                        ForEach(d.offers) { o in
                            NavigationLink {
                                DraftScreen(title: o.merchant, facts: [o.product, o.commission],
                                            button: "Write a video", prompt: Business.script(o),
                                            note: "The caption's first line is your disclosure; the link is added at the end.",
                                            finish: { Business.withDisclosure($0, o) })
                            } label: { Row(title: o.merchant, sub: o.product) }
                        }
                    }
                    Section("Clip campaigns: write captions") {
                        ForEach(d.campaigns) { c in
                            NavigationLink { CampaignScreen(campaign: c) } label: {
                                Row(title: c.name, sub: "\(c.network) · $\(c.ratePer1k, specifier: "%.2f") per 1,000 views")
                            }
                        }
                    }
                    Section("Products: write posts") {
                        ForEach(d.products) { p in
                            NavigationLink {
                                DraftScreen(title: p.name, facts: [p.price, p.link], button: "Write posts",
                                            prompt: Business.post(p), note: "The link is added at the end.",
                                            finish: { Business.withLink($0, p) })
                            } label: { Row(title: p.name, sub: "\(p.price) · \(p.sales) sold") }
                        }
                    }
                } else if let p = problem {
                    Label(p, systemImage: "exclamationmark.triangle").foregroundStyle(.orange)
                } else {
                    ProgressView("Asking the laptop…")
                }
            }
            .refreshable { await load() }
            .navigationTitle("Business")
            .task { if desk == nil { await load() } }
        }
    }

    private func load() async {
        guard !loading else { return }
        loading = true
        defer { loading = false }
        do {
            desk = try await client.fetch(address: store.laptopAddress, key: store.laptopKey)
            problem = nil
        } catch let e as WorkstationError {
            problem = e.description
        } catch {
            problem = "The laptop did not answer. Is it on, with Tailscale running on both?"
        }
    }
}

private struct Row: View {
    let title: String
    let sub: String
    var body: some View {
        VStack(alignment: .leading, spacing: 2) {
            Text(title).font(.subheadline.bold())
            Text(sub).font(.caption).foregroundStyle(.secondary)
        }
    }
}

/// A button that asks the phone's brains for one text, then shows it with Copy and any warning.
private struct Writer: View {
    @EnvironmentObject var store: Store
    let title: String
    let prompt: String
    let finish: (String) -> String
    @State private var text = ""
    @State private var busy = false
    @State private var problem: String?

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            Button {
                Task { await write() }
            } label: {
                Label(busy ? "Writing…" : title, systemImage: "sparkles")
            }
            .disabled(busy || !store.hasModel)
            if !store.hasModel { Text("Add a model key in Settings first.").font(.caption).foregroundStyle(.orange) }
            if let p = problem { Text(p).font(.caption).foregroundStyle(.orange) }
            if !text.isEmpty {
                Text(text).font(.callout).textSelection(.enabled)
                let w = Business.warnings(text)
                if !w.isEmpty {
                    Text("Check before sending, it says: " + w.joined(separator: ", "))
                        .font(.caption).foregroundStyle(.orange)
                }
                Button { UIPasteboard.general.string = text } label: { Label("Copy", systemImage: "doc.on.doc") }
            }
        }
    }

    private func write() async {
        busy = true
        defer { busy = false }
        do {
            text = finish(try await Business.write(prompt, model: store.jarvis.model))
            problem = nil
        } catch {
            problem = "\(error)"
        }
    }
}

private struct LeadScreen: View {
    let desk: Desk
    let lead: DeskLead
    var body: some View {
        List {
            Section {
                if let u = URL(string: lead.url) { Link(lead.url, destination: u) }
                Text("\(lead.trade) · \(lead.city)").foregroundStyle(.secondary)
                ForEach(lead.gaps, id: \.self) { Text("• " + $0) }
            }
            Section {
                Writer(title: "Write my first message", prompt: Business.pitch(desk, lead), finish: { $0 })
            } footer: {
                Text("You send it yourself, from your own email or the business's contact page.")
            }
        }
        .navigationTitle(lead.name)
    }
}

private struct DraftScreen: View {
    let title: String
    let facts: [String]
    let button: String
    let prompt: String
    let note: String
    let finish: (String) -> String
    var body: some View {
        List {
            Section { ForEach(facts.filter { !$0.isEmpty }, id: \.self) { Text($0) } }
            Section {
                Writer(title: button, prompt: prompt, finish: finish)
            } footer: { Text(note + " You post it yourself.") }
        }
        .navigationTitle(title)
    }
}

private struct CampaignScreen: View {
    @EnvironmentObject var store: Store
    let campaign: DeskCampaign
    @State private var captions: [String] = []
    @State private var busy = false
    @State private var problem: String?

    var body: some View {
        List {
            Section { Text(campaign.caption).font(.callout) }
            Section {
                Button {
                    Task { await write() }
                } label: { Label(busy ? "Writing…" : "Write hook lines", systemImage: "sparkles") }
                    .disabled(busy || !store.hasModel)
                if let p = problem { Text(p).font(.caption).foregroundStyle(.orange) }
            } footer: { Text("Each caption keeps the campaign's own caption, its hashtags and #ad.") }
            ForEach(captions, id: \.self) { c in
                Section {
                    Text(c).font(.callout).textSelection(.enabled)
                    Button { UIPasteboard.general.string = c } label: { Label("Copy this caption", systemImage: "doc.on.doc") }
                }
            }
        }
        .navigationTitle(campaign.name)
    }

    private func write() async {
        busy = true
        defer { busy = false }
        do {
            let text = try await Business.write(Business.hooks(campaign), model: store.jarvis.model)
            captions = Business.lines(text).map { Business.caption($0, campaign) }
            problem = captions.isEmpty ? "The answer had no numbered lines. Try again." : nil
        } catch {
            problem = "\(error)"
        }
    }
}
#endif
