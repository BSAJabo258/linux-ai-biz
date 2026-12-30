// The ten demonstrations (the owner's brief, 2026-12-23). Each is described, not coded: its
// fields, title, date, money and grouping drive the same screens. These are demonstrations, not
// promises that every feature a customer needs already exists. src/bau/appstudio.py DEMOS
// names the same ten.

import Foundation

public struct DemoSpec: Sendable, Identifiable, Equatable {
    public var key: String
    public var name: String
    public var symbol: String
    public var problem: String
    public var itemName: String
    public var fields: [FieldSpec]
    public var titleField: String
    public var dateField: String?
    public var amountField: String?
    public var groupField: String?
    public var reminderMinutes: Int?
    public var isAssistant = false
    public var id: String { key }
}

public enum Demos {
    public static let all: [DemoSpec] = [
        DemoSpec(key: "command-center", name: "Small Business Command Center", symbol: "building.2",
                 problem: "Sales, jobs and follow-ups live in a notebook and a head. Here they are in one list with today's money.",
                 itemName: "Entry",
                 fields: [FieldSpec("what", "What"), FieldSpec("type", "Type", .choice, choices: ["Sale", "Expense", "Follow-up", "Task"]),
                          FieldSpec("amount", "Amount", .money), FieldSpec("due", "Due", .date), FieldSpec("notes", "Notes", .longText)],
                 titleField: "what", dateField: "due", amountField: "amount", groupField: "type", reminderMinutes: 60),
        DemoSpec(key: "booking", name: "Appointment and Booking Manager", symbol: "calendar.badge.clock",
                 problem: "Bookings by phone and text get lost. Every appointment, its client and a reminder before it.",
                 itemName: "Appointment",
                 fields: [FieldSpec("client", "Client"), FieldSpec("service", "Service", .choice, choices: ["Consultation", "Standard", "Extended"]),
                          FieldSpec("when", "When", .date), FieldSpec("price", "Price", .money), FieldSpec("confirmed", "Confirmed", .toggle),
                          FieldSpec("phone", "Client phone")],
                 titleField: "client", dateField: "when", amountField: "price", groupField: "service", reminderMinutes: 30),
        DemoSpec(key: "wellness", name: "Personal Wellness Organizer", symbol: "heart.text.square",
                 problem: "Habits slip without a record. Log sleep, water, movement and mood, with a daily nudge. Not medical advice.",
                 itemName: "Check-in",
                 fields: [FieldSpec("habit", "Habit"), FieldSpec("kind", "Kind", .choice, choices: ["Sleep", "Water", "Movement", "Mood", "Other"]),
                          FieldSpec("amount", "Amount", .number), FieldSpec("when", "When", .date), FieldSpec("note", "Note", .longText)],
                 titleField: "habit", dateField: "when", amountField: "amount", groupField: "kind", reminderMinutes: 0),
        DemoSpec(key: "family", name: "Family Life Organizer", symbol: "house",
                 problem: "Chores, appointments and school dates scattered across phones. One family list, each with who and when.",
                 itemName: "Item",
                 fields: [FieldSpec("what", "What"), FieldSpec("who", "Who", .choice, choices: ["Everyone", "Parent", "Kids", "Other"]),
                          FieldSpec("when", "When", .date), FieldSpec("done", "Done", .toggle), FieldSpec("notes", "Notes", .longText)],
                 titleField: "what", dateField: "when", groupField: "who", reminderMinutes: 60),
        DemoSpec(key: "contractor", name: "Contractor Field Manager", symbol: "hammer",
                 problem: "Job details, photos and costs end up in camera rolls and receipts. Each job with its site photo and cost.",
                 itemName: "Job",
                 fields: [FieldSpec("job", "Job"), FieldSpec("address", "Address"), FieldSpec("stage", "Stage", .choice, choices: ["Quote", "Scheduled", "In progress", "Done", "Invoiced"]),
                          FieldSpec("start", "Start", .date), FieldSpec("cost", "Cost", .money), FieldSpec("photo", "Site photo", .photo),
                          FieldSpec("notes", "Notes", .longText)],
                 titleField: "job", dateField: "start", amountField: "cost", groupField: "stage", reminderMinutes: 120),
        DemoSpec(key: "artist", name: "Independent Artist Studio", symbol: "paintpalette",
                 problem: "Works, shows, sales and deadlines in different places. Track each piece and gig with its income.",
                 itemName: "Work or gig",
                 fields: [FieldSpec("title", "Title"), FieldSpec("kind", "Kind", .choice, choices: ["Piece", "Show", "Release", "Commission", "Grant"]),
                          FieldSpec("date", "Date", .date), FieldSpec("income", "Income", .money), FieldSpec("photo", "Photo", .photo),
                          FieldSpec("notes", "Notes", .longText)],
                 titleField: "title", dateField: "date", amountField: "income", groupField: "kind", reminderMinutes: 1440),
        DemoSpec(key: "assistant", name: "Personal AI Assistant", symbol: "sparkles",
                 problem: "Answers and drafts on the phone, from an AI company the customer picks, with the customer's own key.",
                 itemName: "Message", fields: [FieldSpec("text", "Message", .longText)], titleField: "text", isAssistant: true),
        DemoSpec(key: "student", name: "Student Success Organizer", symbol: "graduationcap",
                 problem: "Assignments and exams sneak up. Every due date by class, with a reminder a day before.",
                 itemName: "Assignment",
                 fields: [FieldSpec("task", "Assignment"), FieldSpec("class", "Class", .choice, choices: ["Math", "English", "Science", "History", "Other"]),
                          FieldSpec("due", "Due", .date), FieldSpec("grade", "Grade %", .number), FieldSpec("done", "Done", .toggle)],
                 titleField: "task", dateField: "due", amountField: nil, groupField: "class", reminderMinutes: 1440),
        DemoSpec(key: "community", name: "Local Community Hub", symbol: "person.3",
                 problem: "Neighborhood events and volunteer needs get lost in group chats. One board of what's on and who helps.",
                 itemName: "Event",
                 fields: [FieldSpec("event", "Event"), FieldSpec("kind", "Kind", .choice, choices: ["Meeting", "Clean-up", "Market", "Help needed", "Other"]),
                          FieldSpec("when", "When", .date), FieldSpec("place", "Place"), FieldSpec("volunteers", "Volunteers needed", .number)],
                 titleField: "event", dateField: "when", amountField: "volunteers", groupField: "kind", reminderMinutes: 120),
        DemoSpec(key: "inventory", name: "Mobile Inventory Manager", symbol: "shippingbox",
                 problem: "Stock counts on paper are always out of date. Each item with a photo, count and value, totals at the top.",
                 itemName: "Item",
                 fields: [FieldSpec("item", "Item"), FieldSpec("place", "Location", .choice, choices: ["Shelf", "Back room", "Van", "Warehouse"]),
                          FieldSpec("count", "Count", .number), FieldSpec("value", "Value each", .money), FieldSpec("photo", "Photo", .photo),
                          FieldSpec("restock", "Restock by", .date)],
                 titleField: "item", dateField: "restock", amountField: "count", groupField: "place", reminderMinutes: 1440),
    ]

    public static func spec(_ key: String) -> DemoSpec? { all.first { $0.key == key } }
}
