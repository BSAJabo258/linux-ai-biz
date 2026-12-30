package bau.core;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * The business side of the tablet's coach (the owner's ask 2026-12-26: the tablet app does the
 * business work with its own AI). It reads the department desk the laptop copies over the USB
 * cable (`bau tablet desk`, docs/DESK.md) and asks the on-device model for the words: the first
 * message to a lead, a video script for an affiliate offer, hook lines for a campaign clip, a post
 * for a product, and the day's plan. What must be in a text (the disclosure, the campaign's own
 * caption and hashtags, the product's link) is put there by this code, not left to the model.
 * Nothing is sent or posted from the tablet: the owner copies each text and sends it himself.
 */
public final class Business {
    private Business() {}

    public static final String RULES =
        "You are the owner's business helper on his tablet. Plain words, short. Use only the facts "
        + "given to you: never invent prices, results, reviews, numbers, clients or promises. You "
        + "draft; the owner sends, posts and sells, so never say you sent or posted anything. "
        + "Adults only.";

    /** Words a text for the business must not carry: promises, and anything about the young. */
    static final Pattern RISKY = Pattern.compile(
        "\\b(guarantee[ds]?|risk[- ]free|get rich|passive income|make \\$\\d[\\d,]*|"
        + "minors?|kids?|child(ren)?|teens?|underage)\\b", Pattern.CASE_INSENSITIVE);

    public static final String[] ORDER = {"sales", "services", "affiliate", "clips", "products", "platforms", "floor"};

    /** The desk file the laptop exported. */
    public static final class Desk {
        public final String exportedAt;
        public final Map<String, Map<String, Object>> departments = new LinkedHashMap<>();

        private Desk(String exportedAt) { this.exportedAt = exportedAt; }

        public static Desk parse(String text) {
            Map<String, Object> top;
            try { top = Json.object(text); }
            catch (RuntimeException e) { throw new IllegalArgumentException("that file is not JSON"); }
            if (!"bau-desk".equals(Json.str(top, "kind"))) {
                throw new IllegalArgumentException("that is not a BAU desk file (make it with: bau tablet desk)");
            }
            Desk d = new Desk(Json.str(top, "exported_at"));
            Map<String, Object> all = Json.map(top.get("desk"));
            for (String k : ORDER) if (all.containsKey(k)) d.departments.put(k, Json.map(all.get(k)));
            return d;
        }

        public Map<String, Object> state(String dept) { return Json.map(departments.getOrDefault(dept, new LinkedHashMap<>()).get("state")); }

        public String next(String dept) { return Json.str(departments.get(dept), "next"); }

        private List<Map<String, Object>> rows(String dept, String key) {
            List<Map<String, Object>> out = new ArrayList<>();
            for (Object o : Json.list(state(dept), key)) out.add(Json.map(o));
            return out;
        }

        public List<Map<String, Object>> leads() { return rows("sales", "top_leads"); }
        public List<Map<String, Object>> workers() { return rows("floor", "workers"); }
        public List<Map<String, Object>> offers() { return rows("affiliate", "offers"); }
        public List<Map<String, Object>> campaigns() { return rows("clips", "campaigns"); }

        public List<Map<String, Object>> products() {
            List<Map<String, Object>> out = new ArrayList<>();
            for (Map<String, Object> p : rows("products", "on_gumroad")) if (Boolean.TRUE.equals(p.get("published"))) out.add(p);
            return out;
        }

        /** The service package's own name ("receptionist" -> "Receptionist Knowledge Pack"). */
        public String offerName(String key) {
            String n = Json.str(Json.map(Json.map(state("services").get("offers")).get(key)), "name");
            return n.isEmpty() ? key : n;
        }
    }

    public static String[] msg(String role, String text) { return new String[] {role, text}; }

    private static String join(List<Object> l, String sep) {
        List<String> s = new ArrayList<>();
        for (Object o : l) if (o != null && !o.toString().isEmpty()) s.add(o.toString());
        return String.join(sep, s);
    }

    // ---- no model

    /** Each department's next step, in the desk's own words. */
    public static String briefing(Desk d) {
        List<String> out = new ArrayList<>();
        for (String k : ORDER) {
            String n = d.next(k);
            if (!n.isEmpty()) out.add(Character.toUpperCase(k.charAt(0)) + k.substring(1) + ": " + n);
        }
        return String.join("\n", out);
    }

    /** Risky words found in a draft, for the owner to look at before he sends it. */
    public static List<String> warnings(String text) {
        List<String> out = new ArrayList<>();
        Matcher m = RISKY.matcher(text == null ? "" : text);
        while (m.find()) if (!out.contains(m.group().toLowerCase())) out.add(m.group().toLowerCase());
        return out;
    }

    // ---- with the model

    public static String context(Desk d) {
        StringBuilder b = new StringBuilder(RULES).append("\nThe business today (from the laptop, ").append(d.exportedAt).append("):\n");
        b.append(briefing(d));
        int n = 0;
        for (Map<String, Object> l : d.leads()) {
            if (n++ == 5) break;
            b.append("\nLead: ").append(Json.str(l, "name")).append(" (").append(Json.str(l, "trade")).append(", score ")
                .append(Json.str(l, "score")).append(")");
        }
        for (Map<String, Object> o : d.offers()) b.append("\nAffiliate offer: ").append(Json.str(o, "merchant")).append(", ").append(Json.str(o, "product"));
        for (Map<String, Object> p : d.products()) b.append("\nProduct: ").append(Json.str(p, "name")).append(" ").append(Json.str(p, "formatted_price"));
        return b.toString();
    }

    public static List<String[]> planDay(Desk d) {
        List<String[]> m = new ArrayList<>();
        m.add(msg("system", context(d)));
        m.add(msg("user", "Make my business plan for today: at most 5 steps, the step closest to money "
            + "first, each something I can finish today in under an hour. Use only what is above. "
            + "Numbered list, one line each."));
        return m;
    }

    public static List<String[]> pitch(Desk d, Map<String, Object> lead) {
        String offer = Json.str(lead, "offer");
        String price = Json.str(lead, "offer_price");
        StringBuilder b = new StringBuilder("Business: ").append(Json.str(lead, "name")).append(", a ")
            .append(Json.str(lead, "trade")).append(" in ").append(Json.str(lead, "city")).append(".\nTheir website: ")
            .append(Json.str(lead, "url")).append("\nWhat their own pages lack, as checked:\n");
        for (Object g : Json.list(lead, "gaps")) b.append("- ").append(g).append('\n');
        b.append("My package: ").append(d.offerName(offer));
        if (!price.isEmpty()) b.append(", $").append(price);
        b.append(".\nWrite my first message to the owner of this business: 60 to 140 words, friendly and "
            + "plain, name the business, mention one or two of the gaps above exactly as facts, say what my "
            + "package fixes, ask if they want it. No promises of results, no numbers that are not above, "
            + "no phone numbers or emails. End with: [your name].");
        List<String[]> m = new ArrayList<>();
        m.add(msg("system", RULES));
        m.add(msg("user", b.toString()));
        return m;
    }

    public static List<String[]> script(Map<String, Object> offer) {
        String b = "Affiliate offer: " + Json.str(offer, "merchant") + ", " + Json.str(offer, "product") + ".\n"
            + "Keywords people search: " + join(Json.list(offer, "keywords"), ", ") + ".\n"
            + "Write one original short video for " + join(Json.list(offer, "channels"), ", ") + ": a hook for the first "
            + "two seconds, a script under 45 seconds (a demonstration, a comparison or a practical tip), "
            + "on-screen text, and a caption. No invented results, prices, reviews or earnings claims.";
        List<String[]> m = new ArrayList<>();
        m.add(msg("system", RULES));
        m.add(msg("user", b));
        return m;
    }

    /** The script with the disclosure as the caption's required first line and the link at the end. */
    public static String withDisclosure(String text, Map<String, Object> offer) {
        String disc = Json.str(offer, "disclosure");
        StringBuilder b = new StringBuilder();
        if (!disc.isEmpty()) b.append("CAPTION FIRST LINE (required): ").append(disc).append("\n\n");
        b.append(text == null ? "" : text.trim());
        String link = Json.str(offer, "link");
        if (!link.isEmpty()) b.append("\n\nLink: ").append(link);
        return b.toString();
    }

    public static List<String[]> hooks(Map<String, Object> camp) {
        String b = "Campaign: " + Json.str(camp, "name") + ". Clips are " + Json.str(camp, "seconds")
            + " seconds, vertical, for " + join(Json.list(camp, "platforms"), ", ") + ".\nTheir required caption: "
            + Json.str(camp, "caption") + "\nWrite 5 different hook lines to put before that caption, each under 80 "
            + "characters, that make someone stop scrolling. No spoilers, no false claims. One per line, numbered.";
        List<String[]> m = new ArrayList<>();
        m.add(msg("system", RULES));
        m.add(msg("user", b));
        return m;
    }

    /** One hook with the campaign's own caption, hashtags and the paid-clip label, as it must be posted. */
    public static String caption(String hook, Map<String, Object> camp) {
        StringBuilder b = new StringBuilder(hook == null ? "" : hook.replaceFirst("^\\s*\\d+[.)]\\s*", "").trim());
        b.append("\n").append(Json.str(camp, "caption").trim()).append("\n");
        for (Object h : Json.list(camp, "hashtags")) b.append('#').append(h.toString().replaceFirst("^#", "")).append(' ');
        b.append("#ad");
        return b.toString().trim();
    }

    /** The numbered lines of the model's answer. */
    public static List<String> lines(String text) {
        List<String> out = new ArrayList<>();
        for (String l : (text == null ? "" : text).split("\\n")) {
            Matcher m = Pattern.compile("^\\s*\\d+[.)]\\s*(.+)$").matcher(l);
            if (m.find()) out.add(m.group(1).trim());
        }
        return out;
    }

    public static List<String[]> post(Map<String, Object> product) {
        String b = "My product: " + Json.str(product, "name") + ", " + Json.str(product, "formatted_price")
            + " on Gumroad.\nWrite three short posts that share it: one for TikTok, one for Instagram, one for X. "
            + "Each says plainly what it is and who it helps. No promises of money or results. Do not add a link: "
            + "I add it.";
        List<String[]> m = new ArrayList<>();
        m.add(msg("system", RULES));
        m.add(msg("user", b));
        return m;
    }

    /** Where the money stands, from the desk's own numbers only. */
    public static List<String[]> moneyReport(Desk d) {
        StringBuilder b = new StringBuilder("The numbers on the desk:\n");
        Map<String, Object> svc = d.state("services");
        b.append("Service orders: ").append(Json.list(svc, "orders").size()).append('\n');
        for (Map.Entry<String, Object> e : Json.map(svc.get("offers")).entrySet()) {
            Map<String, Object> o = Json.map(e.getValue());
            b.append("Package ").append(Json.str(o, "name")).append(": $").append(Json.str(o, "price")).append('\n');
        }
        for (Map<String, Object> p : d.products()) {
            b.append("Product ").append(Json.str(p, "name")).append(" ").append(Json.str(p, "formatted_price"))
                .append(", ").append(Json.str(p, "sales_count")).append(" sold\n");
        }
        b.append("Write my money report: what is earning, what is not yet, and the one thing that would "
            + "bring the first or next dollar soonest. Use only these numbers. Short, plain.");
        List<String[]> m = new ArrayList<>();
        m.add(msg("system", RULES));
        m.add(msg("user", b.toString()));
        return m;
    }

    /** A free question to one assistant, with the business as her context. */
    public static List<String[]> askHer(Desk d, String name, String job, String question) {
        List<String[]> m = new ArrayList<>();
        m.add(msg("system", context(d) + "\nYou are " + name + ", the team's " + job + ". Answer as her, briefly."));
        m.add(msg("user", question));
        return m;
    }

    public static String withLink(String text, Map<String, Object> product) {
        String link = Json.str(product, "short_url");
        return (text == null ? "" : text.trim()) + (link.isEmpty() ? "" : "\n\nLink: " + link);
    }
}
