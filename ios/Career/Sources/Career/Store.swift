// What the Career app remembers and the reminders it sets. The Jarvis key lives only in this
// iPhone's Keychain; the last tracker copy and the notebook stay in the app's files, so it
// still works with no laptop in reach. Reminders are local notifications: they fire with the
// app closed and need no server.
#if canImport(UIKit)
import CareerCore
import Foundation
import Security
import SwiftUI
import UserNotifications

enum Keychain {
    static let service = "bau.career"

    static func get(_ name: String) -> String {
        let q: [String: Any] = [kSecClass as String: kSecClassGenericPassword,
                                kSecAttrService as String: service,
                                kSecAttrAccount as String: name,
                                kSecReturnData as String: true]
        var out: AnyObject?
        guard SecItemCopyMatching(q as CFDictionary, &out) == errSecSuccess,
              let d = out as? Data else { return "" }
        return String(decoding: d, as: UTF8.self)
    }

    static func set(_ name: String, _ value: String) {
        let q: [String: Any] = [kSecClass as String: kSecClassGenericPassword,
                                kSecAttrService as String: service,
                                kSecAttrAccount as String: name]
        SecItemDelete(q as CFDictionary)
        let v = value.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !v.isEmpty else { return }
        var add = q
        add[kSecValueData as String] = Data(v.utf8)
        add[kSecAttrAccessible as String] = kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly
        SecItemAdd(add as CFDictionary, nil)
    }
}

@MainActor final class Store: ObservableObject {
    @AppStorage("laptopAddress") var laptopAddress = ""
    @AppStorage("studyHour") var studyHour = 19
    @AppStorage("studyOn") var studyOn = true
    @Published var laptopKey = Keychain.get("laptop") { didSet { Keychain.set("laptop", laptopKey) } }
    @Published var snapshot: Snapshot?
    @Published var pages: [Page] = []
    @Published var message = ""
    @Published var syncing = false
    @Published var tab = 0

    private let client = CareerClient()
    private let cacheFile: URL
    private let notebook: Notebook

    init() {
        let docs = FileManager.default.urls(for: .documentDirectory, in: .userDomainMask)[0]
        cacheFile = docs.appendingPathComponent("tracker.json")
        notebook = Notebook(file: docs.appendingPathComponent("notebook.json"))
        if let d = try? Data(contentsOf: cacheFile) {
            snapshot = try? JSONDecoder().decode(Snapshot.self, from: d)
        }
        pages = notebook.load()
    }

    var lastSync: String { snapshot.map { "Tracker from \($0.today)" } ?? "Not synced yet" }

    func sync() async {
        syncing = true
        defer { syncing = false }
        do {
            let s = try await client.fetch(address: laptopAddress, key: laptopKey)
            snapshot = s
            try? JSONEncoder().encode(s).write(to: cacheFile, options: .atomic)
            message = ""
        } catch {
            message = "\(error)" + (snapshot == nil ? "" : " Showing the last copy.")
        }
        await reschedule()
    }

    func setStatus(_ o: Opportunity, _ status: String) async {
        do {
            try await client.setStatus(o.id, status, address: laptopAddress, key: laptopKey)
            await sync()
        } catch {
            message = "\(error)"
        }
    }

    func save(_ page: Page) {
        if let i = pages.firstIndex(where: { $0.id == page.id }) { pages[i] = page } else { pages.insert(page, at: 0) }
        try? notebook.save(pages)
        Task { await reschedule() }
    }

    func delete(_ page: Page) {
        pages.removeAll { $0.id == page.id }
        try? notebook.save(pages)
        Task { await reschedule() }
    }

    func askPermission() async {
        _ = try? await UNUserNotificationCenter.current()
            .requestAuthorization(options: [.alert, .sound, .badge])
        await reschedule()
    }

    /// All of this app's reminders, set again from what is known now.
    func reschedule() async {
        let c = UNUserNotificationCenter.current()
        let pending = await c.pendingNotificationRequests()
        c.removePendingNotificationRequests(withIdentifiers:
            pending.map(\.identifier).filter { $0.hasPrefix("career.") })
        for r in Reminders.plan(snapshot, pages: pages, now: Date()) {
            let content = UNMutableNotificationContent()
            content.title = r.title
            content.body = r.body
            content.sound = .default
            let when = Calendar.current.dateComponents([.year, .month, .day, .hour, .minute], from: r.date)
            try? await c.add(UNNotificationRequest(identifier: r.id, content: content,
                trigger: UNCalendarNotificationTrigger(dateMatching: when, repeats: false)))
        }
        if studyOn {
            let content = UNMutableNotificationContent()
            content.title = "Study time"
            content.body = snapshot?.status.next.map { "Next lesson: \($0.title)" }
                ?? "One lesson, one exercise, one notebook page."
            content.sound = .default
            try? await c.add(UNNotificationRequest(identifier: "career.study", content: content,
                trigger: UNCalendarNotificationTrigger(dateMatching: DateComponents(hour: studyHour),
                                                       repeats: true)))
        }
    }
}
#endif
