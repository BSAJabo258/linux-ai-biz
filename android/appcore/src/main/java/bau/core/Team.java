package bau.core;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;

/**
 * The team as the app (the owner, 2026-12-26: the AI assistants are the whole application, full
 * screen): Jarvis and the four workers, each with her own name and character from the laptop's
 * floor, and her own work. Each piece of work is a prompt from {@link Business} for the model on
 * the device, plus what code adds to the answer.
 */
public final class Team {
    private Team() {}

    /** One thing she can write: a label, the prompt, and how code finishes the answer. */
    public static final class Job {
        public final String label;
        public final List<String[]> prompt;
        public final java.util.function.UnaryOperator<String> finish;
        public final boolean hooks;      // the answer is numbered hook lines, each made a caption
        public final Map<String, Object> campaign;

        Job(String label, List<String[]> prompt, java.util.function.UnaryOperator<String> finish) {
            this(label, prompt, finish, null);
        }

        Job(String label, List<String[]> prompt, java.util.function.UnaryOperator<String> finish, Map<String, Object> campaign) {
            this.label = label;
            this.prompt = prompt;
            this.finish = finish;
            this.hooks = campaign != null;
            this.campaign = campaign;
        }
    }

    public static final class Member {
        public final String role, name, job, look, next;
        public final int health;
        public final List<Job> jobs = new ArrayList<>();

        public Member(String role, String name, String job, String look, int health, String next) {
            this.role = role;
            this.name = name;
            this.job = job;
            this.look = look;
            this.health = health;
            this.next = next;
        }
    }

    /** Her character on the laptop's sprite sheet when the desk does not say (world.LOOK). */
    static String defaultLook(String role) {
        switch (role) {
            case "jarvis": case "researcher": case "producer": return role;
            case "marketer": return "coordinator";
            case "finance": return "analyst";
            default: return "engineer";
        }
    }

    public static List<Member> roster(Business.Desk d) {
        List<Member> out = new ArrayList<>();
        Member j = new Member("jarvis", "Jarvis", "lead", "jarvis", 100, first(Business.briefing(d)));
        j.jobs.add(new Job("Plan my business day", Business.planDay(d), t -> t));
        out.add(j);

        Member r = member(d, "researcher", "sales researcher", "sales");
        for (Map<String, Object> l : d.leads()) {
            r.jobs.add(new Job("First message to " + Json.str(l, "name"), Business.pitch(d, l), t -> t));
        }
        out.add(r);

        Member p = member(d, "producer", "producer", "affiliate");
        for (Map<String, Object> o : d.offers()) {
            p.jobs.add(new Job("Video for " + Json.str(o, "merchant"), Business.script(o), t -> Business.withDisclosure(t, o)));
        }
        for (Map<String, Object> c : d.campaigns()) {
            p.jobs.add(new Job("Captions for " + Json.str(c, "name"), Business.hooks(c), t -> t, c));
        }
        out.add(p);

        Member m = member(d, "marketer", "marketer", "products");
        for (Map<String, Object> pr : d.products()) {
            m.jobs.add(new Job("Posts for " + Json.str(pr, "name"), Business.post(pr), t -> Business.withLink(t, pr)));
        }
        out.add(m);

        Member f = member(d, "finance", "finance", "services");
        f.jobs.add(new Job("My money report", Business.moneyReport(d), t -> t));
        out.add(f);
        return out;
    }

    private static Member member(Business.Desk d, String role, String job, String dept) {
        Map<String, Object> w = null;
        for (Map<String, Object> x : d.workers()) if (role.equals(Json.str(x, "role"))) w = x;
        String name = w == null ? Character.toUpperCase(role.charAt(0)) + role.substring(1) : Json.str(w, "name");
        String look = w == null || Json.str(w, "look").isEmpty() ? defaultLook(role) : Json.str(w, "look");
        int health = w == null ? 0 : Json.num(w, "health");
        return new Member(role, name, job, look, health, d.next(dept));
    }

    private static String first(String lines) {
        int i = lines.indexOf('\n');
        return i < 0 ? lines : lines.substring(0, i);
    }
}
