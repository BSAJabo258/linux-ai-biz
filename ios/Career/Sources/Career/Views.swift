// The Career app's screens. Everything shown comes from the laptop's tracker (bau learn) or
// the owner's own notebook pages; nothing is invented on the phone.
#if canImport(UIKit)
import CareerCore
import SwiftUI

struct Banner: View {
    @EnvironmentObject var store: Store
    var body: some View {
        if !store.message.isEmpty {
            Text(store.message).font(.footnote).foregroundStyle(.orange)
        }
    }
}

func daysText(_ d: Int?) -> String {
    guard let d else { return "no date" }
    return d < 0 ? "date passed" : d == 0 ? "due today" : d == 1 ? "1 day left" : "\(d) days left"
}

struct TodayView: View {
    @EnvironmentObject var store: Store
    var body: some View {
        NavigationStack {
            List {
                Banner()
                if let s = store.snapshot {
                    if let o = s.mostUrgent(today: Date()) {
                        Section("Most urgent") {
                            NavigationLink { OpportunityDetail(o: o) } label: {
                                VStack(alignment: .leading, spacing: 4) {
                                    Text(daysText(o.daysLeft(from: Date()))).font(.title2.bold())
                                        .foregroundStyle((o.daysLeft(from: Date()) ?? 99) <= 7 ? .red : .orange)
                                    Text("\(o.org): \(o.title)").font(.headline)
                                    Text("Next: \(o.nextAction)").font(.subheadline)
                                }
                            }
                        }
                    }
                    Section("Waiting on you") {
                        ForEach(s.board(today: Date()).filter { !$0.isClosed && !$0.nextAction.isEmpty }.prefix(4)) { o in
                            NavigationLink { OpportunityDetail(o: o) } label: {
                                VStack(alignment: .leading) {
                                    Text(o.nextAction)
                                    Text("\(o.org) · \(daysText(o.daysLeft(from: Date())))")
                                        .font(.caption).foregroundStyle(.secondary)
                                }
                            }
                        }
                    }
                    if let n = s.status.next {
                        Section("Next lesson (\(s.status.topicsDone) of \(s.status.topicsTotal) done)") {
                            Text(n.title).font(.headline)
                            Text(n.goal).font(.subheadline)
                        }
                    }
                }
                let due = store.pages.filter { $0.reviewDue(on: Date()) }
                if !due.isEmpty {
                    Section("Review from memory today") {
                        ForEach(due) { p in NavigationLink(p.title) { PageEditor(page: p) } }
                    }
                }
                if store.snapshot == nil {
                    Text("Add the laptop in Settings, then pull down to sync.")
                }
            }
            .navigationTitle("Today")
            .refreshable { await store.sync() }
        }
    }
}

struct OpportunitiesView: View {
    @EnvironmentObject var store: Store
    var body: some View {
        NavigationStack {
            List {
                Banner()
                ForEach(store.snapshot?.board(today: Date()) ?? []) { o in
                    NavigationLink { OpportunityDetail(o: o) } label: {
                        VStack(alignment: .leading, spacing: 3) {
                            Text("\(o.org): \(o.title)").font(.headline)
                                .foregroundStyle(o.isClosed ? .secondary : .primary)
                            HStack {
                                Text(o.status).font(.caption.bold())
                                Text("· \(o.kindLabel)").font(.caption)
                                Spacer()
                                Text(daysText(o.daysLeft(from: Date()))).font(.caption)
                            }.foregroundStyle(.secondary)
                        }
                    }
                }
            }
            .navigationTitle("Opportunities")
            .refreshable { await store.sync() }
        }
    }
}

struct OpportunityDetail: View {
    @EnvironmentObject var store: Store
    let o: Opportunity
    var body: some View {
        List {
            Banner()
            Section {
                Text(o.title).font(.title3.bold())
                Text("\(o.org) · \(o.kindLabel)")
                Text(daysText(o.daysLeft(from: Date())) + (o.deadline.isEmpty ? "" : " (\(o.deadline))"))
            }
            Section("Next step") { Text(o.nextAction.isEmpty ? "None set" : o.nextAction) }
            Section("Status") {
                Picker("Status", selection: Binding(get: { o.status },
                                                    set: { s in Task { await store.setStatus(o, s) } })) {
                    ForEach(store.snapshot?.statuses ?? [o.status], id: \.self) { Text($0).tag($0) }
                }
            }
            Section("Details") {
                row("Where", o.location); row("How", o.workMode); row("Pay", o.pay)
                row("Pay kind", o.payKind); row("Starts", o.start); row("Must have", o.required)
                row("Documents", o.documents); row("Eligibility", o.eligibility)
                row("Checked", o.verified); row("Conflicts", o.conflicts)
            }
            if let url = URL(string: o.link), o.link.hasPrefix("https://") {
                Section { Link("Open the official page", destination: url) }
            }
        }
        .navigationTitle(o.org)
    }

    @ViewBuilder func row(_ k: String, _ v: String) -> some View {
        if !v.isEmpty {
            VStack(alignment: .leading) {
                Text(k).font(.caption).foregroundStyle(.secondary)
                Text(v)
            }
        }
    }
}

struct LearnView: View {
    @EnvironmentObject var store: Store
    var body: some View {
        NavigationStack {
            List(store.snapshot?.topics ?? []) { t in
                NavigationLink {
                    ScrollView {
                        VStack(alignment: .leading, spacing: 12) {
                            Text(t.title).font(.title2.bold())
                            Text("Goal: \(t.goal)")
                            Text("Practice: \(t.practice)").foregroundStyle(.orange)
                            Divider()
                            Text(t.lesson.isEmpty
                                 ? "No lesson yet. On the laptop: bau learn lesson \(t.id)"
                                 : t.lesson).textSelection(.enabled)
                        }.padding()
                    }
                } label: {
                    Label(t.title, systemImage: t.done ? "checkmark.circle.fill" : "circle")
                }
            }
            .navigationTitle("Learn")
            .refreshable { await store.sync() }
        }
    }
}

struct NotebookView: View {
    @EnvironmentObject var store: Store
    var body: some View {
        NavigationStack {
            List {
                ForEach(store.pages) { p in
                    NavigationLink { PageEditor(page: p) } label: {
                        VStack(alignment: .leading) {
                            Text(p.title)
                            Text(p.reviewDue(on: Date()) ? "Review due" : "Reviews done: \(p.reviewed) of 3")
                                .font(.caption).foregroundStyle(p.reviewDue(on: Date()) ? .orange : .secondary)
                        }
                    }
                }
                .onDelete { idx in idx.map { store.pages[$0] }.forEach(store.delete) }
            }
            .navigationTitle("Notebook")
            .toolbar {
                NavigationLink { PageEditor(page: Page(title: "")) } label: { Image(systemName: "plus") }
            }
        }
    }
}

struct PageEditor: View {
    @EnvironmentObject var store: Store
    @Environment(\.dismiss) var dismiss
    @State var page: Page
    var body: some View {
        Form {
            TextField("Lesson title", text: $page.title)
            field("Purpose: why an employer needs this", $page.purpose)
            field("Vocabulary", $page.vocabulary)
            field("My explanation", $page.explanation)
            field("Demonstration", $page.demonstration)
            field("My attempt", $page.attempt)
            field("Mistakes and fixes", $page.mistakes)
            field("Real-world connection", $page.connection)
            field("Recall: what I can explain without looking", $page.recall)
            field("Next step", $page.next)
            if page.reviewDue(on: Date()) {
                Button("I reviewed it from memory") { page.reviewed += 1; store.save(page) }
            }
            Button("Save") { store.save(page); dismiss() }.disabled(page.title.isEmpty)
        }
        .navigationTitle(page.title.isEmpty ? "New page" : page.title)
    }

    func field(_ label: String, _ text: Binding<String>) -> some View {
        Section(label) { TextField(label, text: text, axis: .vertical).lineLimit(2...8) }
    }
}

struct SettingsView: View {
    @EnvironmentObject var store: Store
    var body: some View {
        NavigationStack {
            Form {
                Section("Laptop (Tailscale)") {
                    TextField("https://… address from bau jarvis url", text: $store.laptopAddress)
                        .textInputAutocapitalization(.never).autocorrectionDisabled()
                    SecureField("Jarvis key", text: $store.laptopKey)
                    Button(store.syncing ? "Syncing…" : "Sync now") { Task { await store.sync() } }
                    Text(store.lastSync).font(.caption)
                    Banner()
                }
                Section("Reminders") {
                    Toggle("Daily study reminder", isOn: $store.studyOn)
                    Stepper("At \(store.studyHour):00", value: $store.studyHour, in: 5...23)
                    Button("Set reminders again") { Task { await store.askPermission() } }
                    Text("Deadlines warn you 7 days, 2 days and 1 day before and on the morning of. Notebook pages come back the next day, 3 days and a week later.")
                        .font(.caption)
                }
            }
            .navigationTitle("Settings")
            .onChange(of: store.studyOn) { _, _ in Task { await store.reschedule() } }
            .onChange(of: store.studyHour) { _, _ in Task { await store.reschedule() } }
        }
    }
}
#endif
