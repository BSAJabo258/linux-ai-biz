// One screen set for every record demo: the summary at the top (count, total, groups, what's
// next), the list, a form built from the demo's fields, photos, CSV export and reminders.
#if canImport(UIKit)
import PhotosUI
import StudioCore
import SwiftUI
import UserNotifications

@MainActor final class DemoModel: ObservableObject {
    let spec: DemoSpec
    let store: RecordStore
    let folder: URL
    @Published var records: [Record] = []

    init(spec: DemoSpec) {
        self.spec = spec
        folder = FileManager.default.urls(for: .documentDirectory, in: .userDomainMask)[0]
            .appendingPathComponent(spec.key, isDirectory: true)
        try? FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        store = RecordStore(folder: folder, name: "records")
        records = store.load()
    }

    func save(_ r: Record) {
        if let i = records.firstIndex(where: { $0.id == r.id }) { records[i] = r } else { records.insert(r, at: 0) }
        persist()
    }

    func delete(_ r: Record) {
        records.removeAll { $0.id == r.id }
        persist()
    }

    func photoURL(_ name: String) -> URL { folder.appendingPathComponent(name) }

    func savePhoto(_ data: Data) -> String {
        let name = "\(UUID().uuidString).jpg"
        try? data.write(to: photoURL(name), options: [.atomic, .completeFileProtection])
        return name
    }

    var csvFile: URL {
        let u = FileManager.default.temporaryDirectory.appendingPathComponent("\(spec.key).csv")
        try? spec.csv(records).write(to: u, atomically: true, encoding: .utf8)
        return u
    }

    private func persist() {
        try? store.save(records)
        let c = UNUserNotificationCenter.current()
        let prefix = "studio.\(spec.key)."
        let plan = spec.reminders(records, now: Date())
        Task {
            let pending = await c.pendingNotificationRequests()
            c.removePendingNotificationRequests(withIdentifiers: pending.map(\.identifier).filter { $0.hasPrefix(prefix) })
            for r in plan.prefix(20) {
                let content = UNMutableNotificationContent()
                content.title = r.title
                content.sound = .default
                let when = Calendar.current.dateComponents([.year, .month, .day, .hour, .minute], from: r.at)
                try? await c.add(UNNotificationRequest(identifier: r.id, content: content,
                    trigger: UNCalendarNotificationTrigger(dateMatching: when, repeats: false)))
            }
        }
    }
}

struct DemoView: View {
    @StateObject private var model: DemoModel
    init(spec: DemoSpec) { _model = StateObject(wrappedValue: DemoModel(spec: spec)) }

    var body: some View {
        let s = model.spec.summary(model.records, now: Date())
        List {
            Section {
                Text(model.spec.problem).font(.callout)
                HStack {
                    stat("\(s.count)", model.spec.itemName + (s.count == 1 ? "" : "s"))
                    if let t = s.total, let f = model.spec.fields.first(where: { $0.id == model.spec.amountField }) {
                        stat(f.kind == .money ? t.formatted(.currency(code: "USD")) : t.formatted(), f.label)
                    }
                    if let n = s.upcoming.first { stat(n[model.spec.titleField], "Next up") }
                }
                if !s.groups.isEmpty {
                    Text(s.groups.map { "\($0.0) \($0.1)" }.joined(separator: " · ")).font(.caption).foregroundStyle(.secondary)
                }
            }
            Section(model.spec.itemName + "s") {
                ForEach(model.records) { r in
                    NavigationLink { RecordForm(model: model, record: r) } label: { RecordRow(model: model, record: r) }
                }
                .onDelete { idx in idx.map { model.records[$0] }.forEach(model.delete) }
                if model.records.isEmpty { Text("Nothing yet. Tap + to add one.").foregroundStyle(.secondary) }
            }
        }
        .navigationTitle(model.spec.name)
        .navigationBarTitleDisplayMode(.inline)
        .toolbar {
            ToolbarItem(placement: .topBarTrailing) {
                NavigationLink { RecordForm(model: model, record: Record()) } label: { Image(systemName: "plus") }
            }
            ToolbarItem(placement: .topBarLeading) {
                ShareLink(item: model.csvFile) { Image(systemName: "square.and.arrow.up") }
            }
        }
    }

    func stat(_ value: String, _ label: String) -> some View {
        VStack(alignment: .leading) {
            Text(value).font(.headline).lineLimit(1)
            Text(label).font(.caption2).foregroundStyle(.secondary)
        }.frame(maxWidth: .infinity, alignment: .leading)
    }
}

struct RecordRow: View {
    @ObservedObject var model: DemoModel
    let record: Record
    var body: some View {
        HStack {
            if let p = model.spec.fields.first(where: { $0.kind == .photo }), !record[p.id].isEmpty,
               let img = UIImage(contentsOfFile: model.photoURL(record[p.id]).path) {
                Image(uiImage: img).resizable().scaledToFill().frame(width: 44, height: 44).clipShape(RoundedRectangle(cornerRadius: 6))
            }
            VStack(alignment: .leading) {
                Text(record[model.spec.titleField]).font(.body)
                Text(model.spec.fields.filter { $0.id != model.spec.titleField && ![.photo, .longText].contains($0.kind) && !record[$0.id].isEmpty }
                    .prefix(3).map { f in f.kind == .toggle ? (record[f.id] == "yes" ? f.label : "") : record[f.id].replacingOccurrences(of: "T", with: " ") }
                    .filter { !$0.isEmpty }.joined(separator: " · "))
                    .font(.caption).foregroundStyle(.secondary)
            }
        }
    }
}

struct RecordForm: View {
    @ObservedObject var model: DemoModel
    @State var record: Record
    @State private var problems: [String] = []
    @State private var pick: PhotosPickerItem?
    @State private var photoField = ""
    @State private var camera = false
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        Form {
            ForEach(model.spec.fields) { f in field(f) }
            if !problems.isEmpty {
                Section { ForEach(problems, id: \.self) { Text($0).foregroundStyle(.orange) } }
            }
            Button("Save") {
                problems = model.spec.problems(record)
                if problems.isEmpty { model.save(record); dismiss() }
            }
        }
        .navigationTitle(record[model.spec.titleField].isEmpty ? "New \(model.spec.itemName.lowercased())" : record[model.spec.titleField])
        .onChange(of: pick) { _, item in
            Task {
                if let data = try? await item?.loadTransferable(type: Data.self) { record[photoField] = model.savePhoto(data) }
            }
        }
        .sheet(isPresented: $camera) {
            CameraPicker { data in record[photoField] = model.savePhoto(data) }.ignoresSafeArea()
        }
    }

    @ViewBuilder func field(_ f: FieldSpec) -> some View {
        let text = Binding(get: { record[f.id] }, set: { record[f.id] = $0 })
        switch f.kind {
        case .text: TextField(f.label, text: text)
        case .longText: TextField(f.label, text: text, axis: .vertical).lineLimit(2...6)
        case .number, .money: TextField(f.label, text: text).keyboardType(.decimalPad)
        case .toggle: Toggle(f.label, isOn: Binding(get: { record[f.id] == "yes" }, set: { record[f.id] = $0 ? "yes" : "" }))
        case .choice:
            Picker(f.label, selection: text) {
                Text("Choose").tag("")
                ForEach(f.choices, id: \.self) { Text($0).tag($0) }
            }
        case .date:
            DatePicker(f.label, selection: Binding(get: { Dates.parse(record[f.id]) ?? Date() },
                                                   set: { record[f.id] = Dates.text($0) }))
        case .photo:
            Section(f.label) {
                if !record[f.id].isEmpty, let img = UIImage(contentsOfFile: model.photoURL(record[f.id]).path) {
                    Image(uiImage: img).resizable().scaledToFit().frame(maxHeight: 200)
                }
                if UIImagePickerController.isSourceTypeAvailable(.camera) {
                    Button("Take photo") { photoField = f.id; camera = true }
                }
                PhotosPicker("Choose photo", selection: Binding(get: { pick }, set: { photoField = f.id; pick = $0 }), matching: .images)
            }
        }
    }
}

struct CameraPicker: UIViewControllerRepresentable {
    let done: (Data) -> Void
    @Environment(\.dismiss) private var dismiss

    func makeUIViewController(context: Context) -> UIImagePickerController {
        let p = UIImagePickerController()
        p.sourceType = .camera
        p.delegate = context.coordinator
        return p
    }
    func updateUIViewController(_ vc: UIImagePickerController, context: Context) {}
    func makeCoordinator() -> Coordinator { Coordinator(self) }

    final class Coordinator: NSObject, UIImagePickerControllerDelegate, UINavigationControllerDelegate {
        let parent: CameraPicker
        init(_ p: CameraPicker) { parent = p }
        func imagePickerController(_ picker: UIImagePickerController,
                                   didFinishPickingMediaWithInfo info: [UIImagePickerController.InfoKey: Any]) {
            if let img = info[.originalImage] as? UIImage, let data = img.jpegData(compressionQuality: 0.7) { parent.done(data) }
            parent.dismiss()
        }
        func imagePickerControllerDidCancel(_ picker: UIImagePickerController) { parent.dismiss() }
    }
}
#endif
