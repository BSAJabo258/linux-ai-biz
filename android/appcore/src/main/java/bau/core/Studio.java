package bau.core;

import java.time.LocalDateTime;
import java.time.format.DateTimeFormatter;
import java.time.format.DateTimeParseException;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.TreeMap;
import java.util.UUID;

/**
 * The reusable core every Studio app is built from, the same rules as the iPhone app
 * (ios/Studio StudioCore): records described by fields, kept on the device (works offline),
 * with totals, groups, upcoming dates, CSV export, reminders and checks; plus the ten
 * demonstrations (the owner's brief, 2026-12-23; src/bau/appstudio.py DEMOS names the same ten).
 * They are demonstrations, not promises that every feature a customer needs already exists.
 */
public final class Studio {
    private Studio() {}

    public enum Kind { TEXT, LONG_TEXT, NUMBER, MONEY, DATE, TOGGLE, CHOICE, PHOTO }

    public static final class Field {
        public final String id, label;
        public final Kind kind;
        public final List<String> choices;

        public Field(String id, String label, Kind kind, String... choices) {
            this.id = id; this.label = label; this.kind = kind; this.choices = Arrays.asList(choices);
        }
    }

    static Field f(String id, String label) { return new Field(id, label, Kind.TEXT); }
    static Field f(String id, String label, Kind k, String... choices) { return new Field(id, label, k, choices); }

    public static final class Demo {
        public final String key, name, problem, itemName, titleField, dateField, amountField, groupField;
        public final Integer reminderMinutes;
        public final boolean isAssistant;
        public final List<Field> fields;

        Demo(String key, String name, String problem, String itemName, List<Field> fields, String titleField,
             String dateField, String amountField, String groupField, Integer reminderMinutes, boolean isAssistant) {
            this.key = key; this.name = name; this.problem = problem; this.itemName = itemName;
            this.fields = fields; this.titleField = titleField; this.dateField = dateField;
            this.amountField = amountField; this.groupField = groupField;
            this.reminderMinutes = reminderMinutes; this.isAssistant = isAssistant;
        }

        public Field field(String id) {
            for (Field x : fields) if (x.id.equals(id)) return x;
            return null;
        }

        public boolean usesPhotos() {
            for (Field x : fields) if (x.kind == Kind.PHOTO) return true;
            return false;
        }
    }

    static Demo d(String key, String name, String problem, String item, List<Field> fields, String title,
                  String date, String amount, String group, Integer remind) {
        return new Demo(key, name, problem, item, fields, title, date, amount, group, remind, false);
    }

    public static final List<Demo> DEMOS = Arrays.asList(
        d("command-center", "Small Business Command Center",
          "Sales, jobs and follow-ups live in a notebook and a head. Here they are in one list with today's money.",
          "Entry", Arrays.asList(f("what", "What"), f("type", "Type", Kind.CHOICE, "Sale", "Expense", "Follow-up", "Task"),
                f("amount", "Amount", Kind.MONEY), f("due", "Due", Kind.DATE), f("notes", "Notes", Kind.LONG_TEXT)),
          "what", "due", "amount", "type", 60),
        d("booking", "Appointment and Booking Manager",
          "Bookings by phone and text get lost. Every appointment, its client and a reminder before it.",
          "Appointment", Arrays.asList(f("client", "Client"), f("service", "Service", Kind.CHOICE, "Consultation", "Standard", "Extended"),
                f("when", "When", Kind.DATE), f("price", "Price", Kind.MONEY), f("confirmed", "Confirmed", Kind.TOGGLE),
                f("phone", "Client phone")),
          "client", "when", "price", "service", 30),
        d("wellness", "Personal Wellness Organizer",
          "Habits slip without a record. Log sleep, water, movement and mood, with a daily nudge. Not medical advice.",
          "Check-in", Arrays.asList(f("habit", "Habit"), f("kind", "Kind", Kind.CHOICE, "Sleep", "Water", "Movement", "Mood", "Other"),
                f("amount", "Amount", Kind.NUMBER), f("when", "When", Kind.DATE), f("note", "Note", Kind.LONG_TEXT)),
          "habit", "when", "amount", "kind", 0),
        d("family", "Family Life Organizer",
          "Chores, appointments and school dates scattered across phones. One family list, each with who and when.",
          "Item", Arrays.asList(f("what", "What"), f("who", "Who", Kind.CHOICE, "Everyone", "Parent", "Kids", "Other"),
                f("when", "When", Kind.DATE), f("done", "Done", Kind.TOGGLE), f("notes", "Notes", Kind.LONG_TEXT)),
          "what", "when", null, "who", 60),
        d("contractor", "Contractor Field Manager",
          "Job details, photos and costs end up in camera rolls and receipts. Each job with its site photo and cost.",
          "Job", Arrays.asList(f("job", "Job"), f("address", "Address"),
                f("stage", "Stage", Kind.CHOICE, "Quote", "Scheduled", "In progress", "Done", "Invoiced"),
                f("start", "Start", Kind.DATE), f("cost", "Cost", Kind.MONEY), f("photo", "Site photo", Kind.PHOTO),
                f("notes", "Notes", Kind.LONG_TEXT)),
          "job", "start", "cost", "stage", 120),
        d("artist", "Independent Artist Studio",
          "Works, shows, sales and deadlines in different places. Track each piece and gig with its income.",
          "Work or gig", Arrays.asList(f("title", "Title"), f("kind", "Kind", Kind.CHOICE, "Piece", "Show", "Release", "Commission", "Grant"),
                f("date", "Date", Kind.DATE), f("income", "Income", Kind.MONEY), f("photo", "Photo", Kind.PHOTO),
                f("notes", "Notes", Kind.LONG_TEXT)),
          "title", "date", "income", "kind", 1440),
        new Demo("assistant", "Personal AI Assistant",
          "Answers and drafts on the device, from an AI company the customer picks, with the customer's own key.",
          "Message", Arrays.asList(f("text", "Message", Kind.LONG_TEXT)), "text", null, null, null, null, true),
        d("student", "Student Success Organizer",
          "Assignments and exams sneak up. Every due date by class, with a reminder a day before.",
          "Assignment", Arrays.asList(f("task", "Assignment"), f("class", "Class", Kind.CHOICE, "Math", "English", "Science", "History", "Other"),
                f("due", "Due", Kind.DATE), f("grade", "Grade %", Kind.NUMBER), f("done", "Done", Kind.TOGGLE)),
          "task", "due", null, "class", 1440),
        d("community", "Local Community Hub",
          "Neighborhood events and volunteer needs get lost in group chats. One board of what's on and who helps.",
          "Event", Arrays.asList(f("event", "Event"), f("kind", "Kind", Kind.CHOICE, "Meeting", "Clean-up", "Market", "Help needed", "Other"),
                f("when", "When", Kind.DATE), f("place", "Place"), f("volunteers", "Volunteers needed", Kind.NUMBER)),
          "event", "when", "volunteers", "kind", 120),
        d("inventory", "Mobile Inventory Manager",
          "Stock counts on paper are always out of date. Each item with a photo, count and value, totals at the top.",
          "Item", Arrays.asList(f("item", "Item"), f("place", "Location", Kind.CHOICE, "Shelf", "Back room", "Van", "Warehouse"),
                f("count", "Count", Kind.NUMBER), f("value", "Value each", Kind.MONEY), f("photo", "Photo", Kind.PHOTO),
                f("restock", "Restock by", Kind.DATE)),
          "item", "restock", "count", "place", 1440));

    public static Demo demo(String key) {
        for (Demo x : DEMOS) if (x.key.equals(key)) return x;
        return null;
    }

    // ---- records

    public static final DateTimeFormatter DATE = DateTimeFormatter.ofPattern("yyyy-MM-dd'T'HH:mm");

    public static LocalDateTime parseDate(String s) {
        if (s == null || s.isEmpty()) return null;
        try {
            return LocalDateTime.parse(s, DATE);
        } catch (DateTimeParseException e) {
            return null;
        }
    }

    public static String dateText(LocalDateTime d) { return d.format(DATE); }

    /** One saved item. Values are kept as text so any field set fits one store. */
    public static final class Record {
        public String id = UUID.randomUUID().toString();
        public String created = LocalDateTime.now().format(DATE);
        public final Map<String, String> values = new LinkedHashMap<>();

        public String get(String k) { String s = values.get(k); return s == null ? "" : s; }
        public void put(String k, String v) { values.put(k, v == null ? "" : v); }

        public Record copy() {
            Record r = new Record();
            r.id = id;
            r.created = created;
            r.values.putAll(values);
            return r;
        }
    }

    public static String writeRecords(List<Record> records) {
        List<Object> a = new ArrayList<>();
        for (Record r : records) {
            Map<String, Object> m = new LinkedHashMap<>();
            m.put("id", r.id);
            m.put("created", r.created);
            m.put("values", new LinkedHashMap<String, Object>(r.values));
            a.add(m);
        }
        return Json.write(a);
    }

    public static List<Record> readRecords(String json) {
        List<Record> out = new ArrayList<>();
        if (json == null || json.isEmpty()) return out;
        try {
            Object v = Json.parse(json);
            if (!(v instanceof List)) return out;
            for (Object o : (List<?>) v) {
                Map<String, Object> m = Json.map(o);
                Record r = new Record();
                if (!Json.str(m, "id").isEmpty()) r.id = Json.str(m, "id");
                r.created = Json.str(m, "created");
                Map<String, Object> vals = Json.map(m.get("values"));
                for (String k : vals.keySet()) r.put(k, Json.str(vals, k));
                out.add(r);
            }
        } catch (IllegalArgumentException e) {
            // a damaged file reads as empty; the app keeps the old file aside
        }
        return out;
    }

    static Double number(String s) {
        try {
            return s == null || s.trim().isEmpty() ? null : Double.valueOf(s.trim());
        } catch (NumberFormatException e) {
            return null;
        }
    }

    public static final class Summary {
        public int count;
        public Double total;
        public final List<Map.Entry<String, Integer>> groups = new ArrayList<>();
        public final List<Record> upcoming = new ArrayList<>();
    }

    public static Summary summary(Demo demo, List<Record> records, LocalDateTime now) {
        Summary s = new Summary();
        s.count = records.size();
        if (demo.amountField != null) {
            double t = 0;
            for (Record r : records) { Double n = number(r.get(demo.amountField)); if (n != null) t += n; }
            s.total = t;
        }
        if (demo.groupField != null) {
            Map<String, Integer> counts = new TreeMap<>();
            for (Record r : records) {
                String g = r.get(demo.groupField).isEmpty() ? "None" : r.get(demo.groupField);
                counts.merge(g, 1, Integer::sum);
            }
            s.groups.addAll(counts.entrySet());
            s.groups.sort((a, b) -> !a.getValue().equals(b.getValue())
                    ? b.getValue() - a.getValue() : a.getKey().compareTo(b.getKey()));
        }
        if (demo.dateField != null) {
            for (Record r : records) {
                LocalDateTime d = parseDate(r.get(demo.dateField));
                if (d != null && !d.isBefore(now)) s.upcoming.add(r);
            }
            s.upcoming.sort(Comparator.comparing(r -> parseDate(r.get(demo.dateField))));
        }
        return s;
    }

    /** The records as CSV, every field in order; quotes doubled, photos by file name. */
    public static String csv(Demo demo, List<Record> records) {
        StringBuilder b = new StringBuilder();
        List<String> head = new ArrayList<>();
        for (Field x : demo.fields) head.add(cell(x.label));
        b.append(String.join(",", head)).append('\n');
        for (Record r : records) {
            List<String> row = new ArrayList<>();
            for (Field x : demo.fields) row.add(cell(r.get(x.id)));
            b.append(String.join(",", row)).append('\n');
        }
        return b.toString();
    }

    static String cell(String s) {
        if (s.contains(",") || s.contains("\"") || s.contains("\n")) return "\"" + s.replace("\"", "\"\"") + "\"";
        return s;
    }

    public static final class Reminder {
        public final String id, title;
        public final LocalDateTime at;

        Reminder(String id, LocalDateTime at, String title) { this.id = id; this.at = at; this.title = title; }
    }

    /** Reminders for records with a date still ahead: reminderMinutes before it. */
    public static List<Reminder> reminders(Demo demo, List<Record> records, LocalDateTime now) {
        List<Reminder> out = new ArrayList<>();
        if (demo.dateField == null || demo.reminderMinutes == null) return out;
        for (Record r : records) {
            LocalDateTime when = parseDate(r.get(demo.dateField));
            if (when == null) continue;
            LocalDateTime at = when.minusMinutes(demo.reminderMinutes);
            if (!at.isAfter(now)) continue;
            out.add(new Reminder("studio." + demo.key + "." + r.id, at, demo.name + ": " + r.get(demo.titleField)));
        }
        out.sort(Comparator.comparing(x -> x.at));
        return out;
    }

    /** A record must have its title filled; numbers must be numbers; choices from the list. */
    public static List<String> problems(Demo demo, Record r) {
        List<String> out = new ArrayList<>();
        if (r.get(demo.titleField).trim().isEmpty()) {
            Field t = demo.field(demo.titleField);
            out.add((t == null ? "Title" : t.label) + " is empty");
        }
        for (Field x : demo.fields) {
            String v = r.get(x.id);
            if (v.isEmpty()) continue;
            if ((x.kind == Kind.NUMBER || x.kind == Kind.MONEY) && number(v) == null) out.add(x.label + " must be a number");
            if (x.kind == Kind.CHOICE && !x.choices.contains(v)) out.add(x.label + " must be one of the choices");
            if (x.kind == Kind.DATE && parseDate(v) == null) out.add(x.label + " is not a date");
        }
        return out;
    }

    // ---- the AI assistant module

    /** OpenAI-compatible chat endpoints with free keys; the key goes only to that company. */
    public static final String[][] PROVIDERS = {
        {"groq", "Groq (free key)", "https://api.groq.com/openai/v1/chat/completions", "openai/gpt-oss-120b"},
        {"gemini", "Google Gemini (free key)",
         "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions", "gemini-flash-latest"}};

    public static String[] provider(String id) {
        for (String[] p : PROVIDERS) if (p[0].equals(id)) return p;
        return PROVIDERS[0];
    }

    /** The request body: a system line and the last 20 turns ({role, text} pairs). */
    public static String chatBody(List<String[]> history, String model) {
        List<Object> msgs = new ArrayList<>();
        Map<String, Object> sys = new LinkedHashMap<>();
        sys.put("role", "system");
        sys.put("content", "You are a helpful assistant on the user's phone or tablet. Be brief and clear.");
        msgs.add(sys);
        int from = Math.max(0, history.size() - 20);
        for (String[] h : history.subList(from, history.size())) {
            Map<String, Object> m = new LinkedHashMap<>();
            m.put("role", h[0]);
            m.put("content", h[1]);
            msgs.add(m);
        }
        Map<String, Object> body = new LinkedHashMap<>();
        body.put("model", model);
        body.put("messages", msgs);
        body.put("max_tokens", 800);
        return Json.write(body);
    }

    /** The answer's text, or null when it cannot be read. */
    public static String chatReply(String json) {
        try {
            Map<String, Object> m = Json.object(json);
            List<Object> choices = Json.list(m, "choices");
            if (choices.isEmpty()) return null;
            Map<String, Object> msg = Json.map(Json.map(choices.get(0)).get("message"));
            String c = Json.str(msg, "content").trim();
            return c.isEmpty() ? null : c;
        } catch (IllegalArgumentException e) {
            return null;
        }
    }
}
