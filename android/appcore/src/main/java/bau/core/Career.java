package bau.core;

import java.net.URI;
import java.time.LocalDate;
import java.time.LocalDateTime;
import java.time.format.DateTimeParseException;
import java.time.temporal.ChronoUnit;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;

/**
 * The Career app's core, the same rules as the iPhone app (ios/Career CareerCore): what the
 * laptop's tracker sends (GET /api/learn, src/bau/learn.py phone_view), the reminders that
 * follow from it, and the owner's notebook pages with their review days.
 */
public final class Career {
    private Career() {}

    public static LocalDate day(String s) {
        if (s == null || s.isEmpty()) return null;
        try {
            return LocalDate.parse(s.length() > 10 ? s.substring(0, 10) : s);
        } catch (DateTimeParseException e) {
            return null;
        }
    }

    // ---- what the laptop sends

    public static final class Opportunity {
        public static final String[] FIELDS = {
            "id", "org", "title", "category", "status", "link", "deadline", "start", "location",
            "work_mode", "pay", "pay_kind", "required", "documents", "eligibility",
            "next_action", "verified", "conflicts"};
        public final Map<String, String> v = new LinkedHashMap<>();

        public static Opportunity from(Map<String, Object> m) {
            Opportunity o = new Opportunity();
            for (String f : FIELDS) o.v.put(f, Json.str(m, f));
            return o;
        }

        public String get(String k) { String s = v.get(k); return s == null ? "" : s; }
        public String id() { return get("id"); }

        /** Finished one way or another: no reminders, shown last. */
        public boolean isClosed() {
            return Arrays.asList("CLOSED", "NOT A FIT", "REJECTED", "ACCEPTED").contains(get("status"));
        }

        /** A course is not a job, a cloud credit is not cash: said in words on every card. */
        public String kindLabel() {
            switch (get("category")) {
                case "job": return "Job";
                case "paid-pathway": return "Paid pathway";
                case "free-training": return "Free training (not a job)";
                case "business-resource": return "Business resource (not cash)";
                case "": return "Unsorted";
                default: return get("category");
            }
        }

        public Integer daysLeft(LocalDate today) {
            LocalDate due = day(get("deadline"));
            return due == null ? null : (int) ChronoUnit.DAYS.between(today, due);
        }
    }

    public static final class Topic {
        public String id, title, goal, practice, lesson;
        public boolean done;
    }

    public static final class Snapshot {
        public String today = "";
        public int topicsDone, topicsTotal;
        public String nextId = "", nextTitle = "", nextGoal = "";
        public final List<Opportunity> opportunities = new ArrayList<>();
        public final List<String> statuses = new ArrayList<>();
        public final List<Topic> topics = new ArrayList<>();

        public static Snapshot parse(String json) {
            Map<String, Object> m = Json.object(json);
            Snapshot s = new Snapshot();
            s.today = Json.str(m, "today");
            Map<String, Object> st = Json.map(m.get("status"));
            s.topicsDone = Json.num(st, "topics_done");
            s.topicsTotal = Json.num(st, "topics_total");
            Map<String, Object> next = Json.map(st.get("next"));
            s.nextId = Json.str(next, "id");
            s.nextTitle = Json.str(next, "title");
            s.nextGoal = Json.str(next, "goal");
            for (Object o : Json.list(m, "opportunities")) s.opportunities.add(Opportunity.from(Json.map(o)));
            for (Object o : Json.list(m, "statuses")) if (o != null) s.statuses.add(o.toString());
            for (Object o : Json.list(m, "topics")) {
                Map<String, Object> t = Json.map(o);
                Topic tp = new Topic();
                tp.id = Json.str(t, "id");
                tp.title = Json.str(t, "title");
                tp.goal = Json.str(t, "goal");
                tp.practice = Json.str(t, "practice");
                tp.lesson = Json.str(t, "lesson");
                tp.done = Boolean.TRUE.equals(t.get("done"));
                s.topics.add(tp);
            }
            return s;
        }

        /** Open ones, nearest deadline first; those with no date after; closed ones last. */
        public List<Opportunity> board(LocalDate today) {
            List<Opportunity> out = new ArrayList<>(opportunities);
            out.sort((a, b) -> {
                if (a.isClosed() != b.isClosed()) return a.isClosed() ? 1 : -1;
                Integer x = a.daysLeft(today), y = b.daysLeft(today);
                if (x != null && y != null) return Integer.compare(x, y);
                if (x != null) return -1;
                if (y != null) return 1;
                return a.get("title").compareTo(b.get("title"));
            });
            return out;
        }

        /** The most urgent open opportunity with a date still ahead. */
        public Opportunity mostUrgent(LocalDate today) {
            for (Opportunity o : board(today)) {
                Integer d = o.daysLeft(today);
                if (!o.isClosed() && d != null && d >= 0) return o;
            }
            return null;
        }
    }

    // ---- talking to the laptop

    /**
     * https only and a real key; the key travels in a header, never in the address. Returns
     * {url, key} or null. A key may also come in the address's ?k= (as `bau jarvis url` prints).
     */
    public static String[] endpoint(String address, String key, String path) {
        if (address == null) return null;
        URI u;
        try {
            u = new URI(address.trim());
        } catch (Exception e) {
            return null;
        }
        if (!"https".equals(u.getScheme()) || u.getHost() == null || u.getHost().isEmpty()) return null;
        String k = key == null ? "" : key.trim();
        if (k.isEmpty() && u.getRawQuery() != null) {
            for (String part : u.getRawQuery().split("&")) if (part.startsWith("k=")) k = part.substring(2);
        }
        if (k.length() < 16 || !k.matches("[A-Za-z0-9_-]+")) return null;
        String port = u.getPort() > 0 ? ":" + u.getPort() : "";
        return new String[] {"https://" + u.getHost() + port + path, k};
    }

    public static String statusBody(String id, String status) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put("id", id);
        m.put("status", status);
        return Json.write(m);
    }

    // ---- reminders

    public static final class Reminder {
        public final String id, title, body;
        public final LocalDateTime when;

        Reminder(String id, LocalDateTime when, String title, String body) {
            this.id = id; this.when = when; this.title = title; this.body = body;
        }
    }

    /** Days before a deadline the device speaks up, and the hour it does. */
    public static final int[] BEFORE = {7, 2, 1, 0};
    public static final int HOUR = 9;
    public static final int LIMIT = 60;

    /**
     * Every reminder still ahead: each open deadline 7, 2 and 1 days before (9:00) and on the
     * day (8:00), and each notebook page's review days (18:00). Soonest first, at most LIMIT.
     */
    public static List<Reminder> plan(Snapshot snap, List<Page> pages, LocalDateTime now) {
        List<Reminder> out = new ArrayList<>();
        if (snap != null) {
            for (Opportunity o : snap.opportunities) {
                if (o.isClosed()) continue;
                LocalDate due = day(o.get("deadline"));
                if (due == null) continue;
                for (int d : BEFORE) {
                    LocalDateTime when = due.minusDays(d).atTime(d == 0 ? 8 : HOUR, 0);
                    if (!when.isAfter(now)) continue;
                    String lead = d == 0 ? "Due TODAY" : d == 1 ? "Due tomorrow" : "Due in " + d + " days";
                    out.add(new Reminder("career.opp." + o.id() + "." + d, when,
                            lead + ": " + o.get("org"), o.get("title") + ". Next: " + o.get("next_action")));
                }
            }
        }
        if (pages != null) {
            for (Page p : pages) {
                List<LocalDate> days = p.reviewDays();
                for (int k = 0; k < days.size(); k++) {
                    LocalDateTime when = days.get(k).atTime(HOUR + 9, 0);
                    if (!when.isAfter(now)) continue;
                    out.add(new Reminder("career.review." + p.id + "." + k, when, "Review: " + p.title,
                            "Close the notebook and explain it from memory."));
                }
            }
        }
        out.sort(Comparator.comparing(r -> r.when));
        return out.size() > LIMIT ? new ArrayList<>(out.subList(0, LIMIT)) : out;
    }

    // ---- the notebook

    /** One notebook page in the owner's format; the paper notebook stays the real one. */
    public static final class Page {
        public static final String[][] PARTS = {
            {"purpose", "Purpose"}, {"vocabulary", "Vocabulary"}, {"explanation", "Explanation"},
            {"demonstration", "Demonstration"}, {"attempt", "My attempt"}, {"mistakes", "Mistakes"},
            {"connection", "Connection"}, {"recall", "Recall"}, {"next", "Next"}};
        public static final int[] SPACING = {1, 3, 7};

        public String id = UUID.randomUUID().toString();
        public LocalDate created = LocalDate.now();
        public String title = "";
        public final Map<String, String> parts = new LinkedHashMap<>();
        public int reviewed;

        /** The days to review this page again: the next day, three days on, a week on. */
        public List<LocalDate> reviewDays() {
            List<LocalDate> out = new ArrayList<>();
            for (int k = Math.max(0, reviewed); k < SPACING.length; k++) out.add(created.plusDays(SPACING[k]));
            return out;
        }

        public boolean reviewDue(LocalDate today) {
            List<LocalDate> d = reviewDays();
            return !d.isEmpty() && !today.isBefore(d.get(0));
        }

        public Map<String, Object> toMap() {
            Map<String, Object> m = new LinkedHashMap<>();
            m.put("id", id);
            m.put("created", created.toString());
            m.put("title", title);
            for (String[] p : PARTS) m.put(p[0], parts.getOrDefault(p[0], ""));
            m.put("reviewed", reviewed);
            return m;
        }

        public static Page from(Map<String, Object> m) {
            Page p = new Page();
            if (!Json.str(m, "id").isEmpty()) p.id = Json.str(m, "id");
            LocalDate c = day(Json.str(m, "created"));
            if (c != null) p.created = c;
            p.title = Json.str(m, "title");
            for (String[] part : PARTS) p.parts.put(part[0], Json.str(m, part[0]));
            p.reviewed = Json.num(m, "reviewed");
            return p;
        }
    }

    public static String writePages(List<Page> pages) {
        List<Object> a = new ArrayList<>();
        for (Page p : pages) a.add(p.toMap());
        return Json.write(a);
    }

    public static List<Page> readPages(String json) {
        List<Page> out = new ArrayList<>();
        if (json == null || json.isEmpty()) return out;
        try {
            Object v = Json.parse(json);
            if (v instanceof List) for (Object o : (List<?>) v) out.add(Page.from(Json.map(o)));
        } catch (IllegalArgumentException e) {
            // a damaged file reads as an empty notebook; the app keeps the old file aside
        }
        return out;
    }
}
