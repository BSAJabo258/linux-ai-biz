package bau.core;

import java.time.LocalDate;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * What the career coach asks its on-device model and how it reads the answers (the owner's ask
 * 2026-12-23: an app that does the work, with AI on the device). The deadlines, the briefing and
 * the reminders are worked out here without a model, so they are always right; the model teaches,
 * quizzes, grades, drafts and talks. It never applies, accepts or pays, and never invents
 * experience: every draft is built only from what the owner typed as his evidence.
 */
public final class Coach {
    private Coach() {}

    public static final String RULES =
        "You are the owner's career coach on his tablet. Plain words, short answers. "
        + "Never invent experience, degrees, jobs, skills or results he has not given you. "
        + "Applying, accepting offers, signing up and paying are always his to do: you draft, teach and remind, "
        + "and you never say you did them.";

    /** One message: {role, text}. */
    public static String[] msg(String role, String text) { return new String[] {role, text}; }

    // ---- what is due (no model)

    public static String dueLine(Career.Opportunity o, LocalDate today) {
        Integer d = o.daysLeft(today);
        String when = d == null ? "no deadline" : d < 0 ? "deadline passed" : d == 0 ? "due TODAY"
            : d == 1 ? "due tomorrow" : d + " days left";
        String next = o.get("next_action").isEmpty() ? "" : ". Next: " + o.get("next_action");
        return o.get("org") + " (" + o.get("title") + "): " + when + next;
    }

    /** The morning briefing: the three most pressing open items, or null when none has a date ahead. */
    public static String briefing(Career.Snapshot s, LocalDate today) {
        if (s == null) return null;
        List<String> out = new ArrayList<>();
        for (Career.Opportunity o : s.board(today)) {
            Integer d = o.daysLeft(today);
            if (o.isClosed() || d == null || d < 0) continue;
            out.add(dueLine(o, today));
            if (out.size() == 3) break;
        }
        return out.isEmpty() ? null : String.join("\n", out);
    }

    /** The coach's standing context for a talk: rules, today, what is due, the next topic. */
    public static String context(Career.Snapshot s, LocalDate today) {
        StringBuilder b = new StringBuilder(RULES).append("\nToday is ").append(today).append(".");
        if (s != null) {
            b.append("\nHis open opportunities, soonest first:");
            int n = 0;
            for (Career.Opportunity o : s.board(today)) {
                if (o.isClosed()) continue;
                b.append("\n- ").append(dueLine(o, today)).append(" [").append(o.kindLabel()).append(", status ")
                    .append(o.get("status")).append("]");
                if (++n == 8) break;
            }
            if (!s.nextTitle.isEmpty()) {
                b.append("\nNext learning topic: ").append(s.nextTitle).append(" (").append(s.nextGoal).append(").");
            }
            b.append("\nLearning: ").append(s.topicsDone).append(" of ").append(s.topicsTotal).append(" topics done.");
        }
        return b.toString();
    }

    public static List<String[]> planDay(Career.Snapshot s, LocalDate today) {
        List<String[]> m = new ArrayList<>();
        m.add(msg("system", context(s, today)));
        m.add(msg("user", "Make my plan for today: at most 4 steps, the most urgent deadline first, each step "
            + "something I can finish today in under an hour, plus 20 minutes on my next learning topic. "
            + "Numbered list, one line each."));
        return m;
    }

    // ---- applications

    /** The posting's requirements as separate items to answer one by one. */
    public static List<String> requirements(Career.Opportunity o) {
        List<String> out = new ArrayList<>();
        for (String field : new String[] {"required", "experience", "education", "documents", "eligibility", "work_authorization"}) {
            for (String part : o.get(field).split("\\s*(?:;|\\n|\\u2022|\\. (?=[A-Z]))\\s*")) {
                String p = part.trim().replaceAll("^[-*]\\s*", "").replaceAll("\\.$", "");
                if (p.length() >= 3 && !out.contains(p)) out.add(p);
            }
        }
        return out;
    }

    /** Requirements he has given no evidence for yet. */
    public static List<String> gaps(List<String> reqs, Map<String, String> evidence) {
        List<String> out = new ArrayList<>();
        for (String r : reqs) if (evidence.getOrDefault(r, "").trim().isEmpty()) out.add(r);
        return out;
    }

    public static List<String[]> draft(Career.Opportunity o, List<String> reqs, Map<String, String> evidence) {
        StringBuilder b = new StringBuilder("Posting: ").append(o.get("org")).append(", ").append(o.get("title")).append(".\n");
        b.append("For each requirement, my own evidence (empty = I have none yet):\n");
        for (String r : reqs) b.append("- ").append(r).append(": ").append(evidence.getOrDefault(r, "").trim()).append('\n');
        b.append("Write my application answer: one short paragraph per requirement that has evidence, in the first "
            + "person, using only the evidence above, concrete and honest. Then a line 'Gaps:' listing every "
            + "requirement with no evidence, and one way to close each gap. Do not add anything I did not write.");
        List<String[]> m = new ArrayList<>();
        m.add(msg("system", RULES));
        m.add(msg("user", b.toString()));
        return m;
    }

    // ---- learning

    public static List<String[]> lesson(Career.Topic t) {
        List<String[]> m = new ArrayList<>();
        m.add(msg("system", RULES + " You teach a beginner who is building toward AI engineering jobs."));
        m.add(msg("user", "Teach me \"" + t.title + "\". Goal: " + t.goal + ". Use short steps, one everyday "
            + "example and one small code or command example if it fits. Under 300 words. End with this practice "
            + "task for me to do myself, without solving it: " + t.practice));
        return m;
    }

    public static List<String[]> quiz(Career.Topic t) {
        List<String[]> m = new ArrayList<>();
        m.add(msg("system", RULES));
        m.add(msg("user", "Write exactly 3 short quiz questions that check I understood \"" + t.title + "\" (goal: "
            + t.goal + "). One question per line, numbered 1. 2. 3., each ending with a question mark. No answers."));
        return m;
    }

    private static final Pattern NUMBERED = Pattern.compile("^\\s*(?:Q?\\d+[.):]|[-*])\\s*(.+)$");

    /** The questions in the model's answer: numbered or bulleted lines, or any line ending in "?". */
    public static List<String> questions(String text) {
        List<String> out = new ArrayList<>();
        for (String line : text.split("\\n")) {
            String l = line.trim().replace("**", "").trim();
            Matcher m = NUMBERED.matcher(l);
            String q = m.matches() ? m.group(1).trim() : l;
            if (q.endsWith("?") && q.length() > 5 && !out.contains(q)) out.add(q);
            if (out.size() == 3) break;
        }
        return out;
    }

    public static List<String[]> grade(Career.Topic t, String question, String answer) {
        List<String[]> m = new ArrayList<>();
        m.add(msg("system", RULES + " You grade fairly and kindly."));
        m.add(msg("user", "Topic: " + t.title + ".\nQuestion: " + question + "\nMy answer: " + answer
            + "\nGrade my answer: 2 = right, 1 = partly right, 0 = wrong or empty. Explain in two sentences what "
            + "was right or missing. Last line exactly: SCORE: <0, 1 or 2>"));
        return m;
    }

    private static final Pattern SCORE = Pattern.compile("SCORE:\\s*([012])");

    /** The grade in the model's answer, or -1 when it gave none. */
    public static int score(String text) {
        Matcher m = SCORE.matcher(text == null ? "" : text);
        int s = -1;
        while (m.find()) s = Integer.parseInt(m.group(1));
        return s;
    }

    /** A topic counts as learned at 5 of 6 points or better. */
    public static boolean passed(List<Integer> scores) {
        int sum = 0;
        for (int s : scores) sum += Math.max(0, s);
        return scores.size() >= 3 && sum >= 5;
    }

    // ---- the coach's own notes (evidence, drafts, scores), kept beside the imported tracker

    public static final class Notes {
        public final Map<String, Map<String, String>> evidence = new LinkedHashMap<>();
        public final Map<String, String> drafts = new LinkedHashMap<>();
        public final Map<String, String> status = new LinkedHashMap<>();
        public final Map<String, String> next = new LinkedHashMap<>();
        public final Map<String, Integer> best = new LinkedHashMap<>();   // topic -> best quiz points

        public Map<String, String> evidenceFor(String id) {
            return evidence.computeIfAbsent(id, k -> new LinkedHashMap<>());
        }

        /** His changes made on the tablet win over the imported copy. */
        public void apply(Career.Snapshot s) {
            for (Career.Opportunity o : s.opportunities) {
                if (status.containsKey(o.id())) o.v.put("status", status.get(o.id()));
                if (next.containsKey(o.id())) o.v.put("next_action", next.get(o.id()));
            }
            for (Career.Topic t : s.topics) if (best.getOrDefault(t.id, 0) >= 5) t.done = true;
        }

        public String write() {
            Map<String, Object> m = new LinkedHashMap<>();
            Map<String, Object> ev = new LinkedHashMap<>();
            for (Map.Entry<String, Map<String, String>> e : evidence.entrySet()) ev.put(e.getKey(), new LinkedHashMap<String, Object>(e.getValue()));
            m.put("evidence", ev);
            m.put("drafts", new LinkedHashMap<String, Object>(drafts));
            m.put("status", new LinkedHashMap<String, Object>(status));
            m.put("next", new LinkedHashMap<String, Object>(next));
            m.put("best", new LinkedHashMap<String, Object>(best));
            return Json.write(m);
        }

        public static Notes read(String json) {
            Notes n = new Notes();
            if (json == null || json.isEmpty()) return n;
            try {
                Map<String, Object> m = Json.object(json);
                Map<String, Object> ev = Json.map(m.get("evidence"));
                for (String id : ev.keySet()) {
                    Map<String, Object> one = Json.map(ev.get(id));
                    for (String k : one.keySet()) n.evidenceFor(id).put(k, Json.str(one, k));
                }
                for (String[] f : new String[][] {{"drafts"}, {"status"}, {"next"}}) {
                    Map<String, Object> mm = Json.map(m.get(f[0]));
                    Map<String, String> into = f[0].equals("drafts") ? n.drafts : f[0].equals("status") ? n.status : n.next;
                    for (String k : mm.keySet()) into.put(k, Json.str(mm, k));
                }
                Map<String, Object> best = Json.map(m.get("best"));
                for (String k : best.keySet()) n.best.put(k, Json.num(best, k));
            } catch (IllegalArgumentException e) {
                // a damaged file reads as empty notes; the app keeps the old file aside
            }
            return n;
        }
    }
}
