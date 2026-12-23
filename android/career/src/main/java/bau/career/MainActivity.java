package bau.career;

import android.Manifest;
import android.app.Activity;
import android.app.AlertDialog;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.text.InputType;
import android.widget.ArrayAdapter;
import android.widget.EditText;
import android.widget.HorizontalScrollView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.Spinner;
import android.widget.TextView;
import bau.core.Career;
import bau.kit.Notify;
import bau.kit.Secret;
import bau.kit.Ui;
import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.time.LocalDate;
import java.time.ZoneId;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Deque;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * Career for Android (docs/ANDROID-APPS.md), the same app as the iPhone's (ios/Career): the
 * laptop's opportunity tracker and learning plan (GET /api/learn), deadline reminders 7, 2 and 1
 * days before and on the day, and the owner's notebook with its review days. It changes only an
 * opportunity's status on the laptop; it never applies, accepts or pays for anything.
 */
public class MainActivity extends Activity {
    private final Handler ui = new Handler(Looper.getMainLooper());
    private final ExecutorService net = Executors.newSingleThreadExecutor();
    private final Deque<Runnable> back = new ArrayDeque<>();
    private SharedPreferences prefs;
    private LinearLayout body;
    private ScrollView scroll;
    private TextView status;
    private Career.Snapshot snap;
    private List<Career.Page> pages = new ArrayList<>();
    private Runnable current;

    @Override protected void onCreate(Bundle b) {
        super.onCreate(b);
        prefs = getSharedPreferences("career", MODE_PRIVATE);
        LinearLayout root = Ui.column(this);
        root.setBackgroundColor(Ui.BG);
        int p = Ui.dp(this, 12);
        LinearLayout bar = Ui.row(this);
        bar.addView(Ui.button(this, "Today", v -> open(this::todayScreen, true)));
        bar.addView(Ui.button(this, "Opportunities", v -> open(this::board, true)));
        bar.addView(Ui.button(this, "Learn", v -> open(this::learn, true)));
        bar.addView(Ui.button(this, "Notebook", v -> open(this::notebook, true)));
        bar.addView(Ui.button(this, "Settings", v -> open(this::settings, true)));
        HorizontalScrollView hs = new HorizontalScrollView(this);
        hs.addView(bar);
        root.addView(hs);
        status = Ui.text(this, "", 13, Ui.DIM);
        status.setPadding(p, 0, p, 0);
        root.addView(status);
        scroll = new ScrollView(this);
        body = Ui.column(this);
        body.setPadding(p, p, p, Ui.dp(this, 40));
        scroll.addView(body);
        root.addView(scroll, new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, 0, 1));
        Ui.insets(this, root);
        setContentView(root);
        if (Build.VERSION.SDK_INT >= 33) {
            if (checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
                requestPermissions(new String[] {Manifest.permission.POST_NOTIFICATIONS}, 1);
            }
            getOnBackInvokedDispatcher().registerOnBackInvokedCallback(0, this::goBack);
        }
        pages = Career.readPages(read(file("notebook.json")));
        String cached = read(file("tracker.json"));
        if (!cached.isEmpty()) {
            try { snap = Career.Snapshot.parse(cached); } catch (IllegalArgumentException e) { snap = null; }
        }
        open(address().isEmpty() ? this::settings : this::todayScreen, true);
        if (!address().isEmpty()) refresh();
    }

    @Override public void onBackPressed() { goBack(); }

    private void goBack() {
        if (back.isEmpty()) { finish(); return; }
        current = back.pop();
        current.run();
    }

    /** Show a screen; `top` clears the back stack (the tab buttons). */
    private void open(Runnable screen, boolean top) {
        if (top) back.clear(); else if (current != null) back.push(current);
        current = screen;
        screen.run();
    }

    private void clear(String title) {
        body.removeAllViews();
        body.addView(Ui.title(this, title));
        scroll.scrollTo(0, 0);
    }

    // ---- storage

    private File file(String name) { return new File(getFilesDir(), name); }

    static String read(File f) {
        try { return f.exists() ? new String(Files.readAllBytes(f.toPath()), StandardCharsets.UTF_8) : ""; }
        catch (Exception e) { return ""; }
    }

    static void write(File f, String s) throws Exception {
        File tmp = new File(f.getPath() + ".tmp");
        try (OutputStream o = new FileOutputStream(tmp)) { o.write(s.getBytes(StandardCharsets.UTF_8)); }
        if (!tmp.renameTo(f)) throw new Exception("could not save " + f.getName());
    }

    private String address() { return prefs.getString("address", ""); }

    private void savePages() {
        try { write(file("notebook.json"), Career.writePages(pages)); }
        catch (Exception e) { say("Not saved: " + e.getMessage(), true); }
        Boot.reschedule(this, snap, pages);
    }

    private void say(String s, boolean bad) {
        status.setText(s);
        status.setTextColor(bad ? Ui.BAD : Ui.DIM);
    }

    // ---- the laptop

    private String call(String path, String bodyJson) throws Exception {
        String[] ep = Career.endpoint(address(), Secret.get(this, "jarvis"), path);
        if (ep == null) throw new Exception("Set the laptop's https address and Jarvis key in Settings.");
        HttpURLConnection c = (HttpURLConnection) new URL(ep[0]).openConnection();
        c.setConnectTimeout(20000);
        c.setReadTimeout(20000);
        c.setRequestProperty("X-Jarvis-Key", ep[1]);
        c.setRequestProperty("Accept", "application/json");
        if (bodyJson != null) {
            c.setDoOutput(true);
            c.setRequestMethod("POST");
            c.setRequestProperty("Content-Type", "application/json");
            try (OutputStream o = c.getOutputStream()) { o.write(bodyJson.getBytes(StandardCharsets.UTF_8)); }
        }
        int code = c.getResponseCode();
        if (code == 401 || code == 403) throw new Exception("The laptop refused the key. Check it with bau jarvis url.");
        if (code != 200) throw new Exception("The laptop answered " + code + ". Is Jarvis running?");
        try (InputStream in = c.getInputStream()) {
            ByteArrayOutputStream bo = new ByteArrayOutputStream();
            byte[] buf = new byte[8192];
            int n;
            while ((n = in.read(buf)) > 0) bo.write(buf, 0, n);
            return bo.toString("UTF-8");
        } finally {
            c.disconnect();
        }
    }

    private void refresh() {
        say("Fetching from the laptop…", false);
        net.execute(() -> {
            try {
                String json = call("/api/learn", null);
                Career.Snapshot s = Career.Snapshot.parse(json);
                write(file("tracker.json"), json);
                ui.post(() -> {
                    snap = s;
                    Boot.reschedule(this, snap, pages);
                    say("Up to date " + java.time.LocalTime.now().withNano(0) + ". Reminders set: "
                            + Notify.count(this, "career"), false);
                    if (current != null) current.run();
                });
            } catch (Exception e) {
                String why = e instanceof IllegalArgumentException ? "The laptop's answer could not be read." : e.getMessage();
                ui.post(() -> say(why + (snap != null ? " Showing the last copy." : ""), true));
            }
        });
    }

    private void setStatus(Career.Opportunity o, String st) {
        say("Saving…", false);
        net.execute(() -> {
            try {
                String r = call("/api/learn/opp", Career.statusBody(o.id(), st));
                Map<String, Object> m = bau.core.Json.object(r);
                String err = bau.core.Json.str(m, "error");
                if (!err.isEmpty()) throw new Exception(err);
                ui.post(this::refresh);
            } catch (Exception e) {
                ui.post(() -> say("Not saved: " + e.getMessage(), true));
            }
        });
    }

    // ---- screens

    private LocalDate today() { return LocalDate.now(ZoneId.systemDefault()); }

    private String when(Career.Opportunity o) {
        Integer d = o.daysLeft(today());
        if (d == null) return "no deadline";
        if (d < 0) return "deadline passed " + o.get("deadline");
        if (d == 0) return "due TODAY";
        return d + (d == 1 ? " day left" : " days left") + " (" + o.get("deadline") + ")";
    }

    private void oppCard(Career.Opportunity o) {
        LinearLayout c = Ui.card(this, v -> open(() -> detail(o.id()), false));
        Integer d = o.daysLeft(today());
        int color = o.isClosed() ? Ui.DIM : (d != null && d >= 0 && d <= 7) ? Ui.WARN : Ui.ACCENT;
        c.addView(Ui.bold(this, o.get("org") + " · " + o.get("title"), 16, Ui.INK));
        c.addView(Ui.text(this, o.kindLabel() + " · " + o.get("status"), 13, Ui.DIM));
        c.addView(Ui.text(this, when(o), 14, color));
        if (!o.get("next_action").isEmpty()) c.addView(Ui.text(this, "Next: " + o.get("next_action"), 14, Ui.INK));
        body.addView(c);
    }

    private void todayScreen() {
        clear("Today, " + today());
        if (snap == null) {
            body.addView(Ui.text(this, "Nothing from the laptop yet. Set the address and key in Settings, then Refresh.", 15, Ui.DIM));
        } else {
            Career.Opportunity u = snap.mostUrgent(today());
            body.addView(Ui.bold(this, "Most urgent", 15, Ui.DIM));
            if (u == null) body.addView(Ui.text(this, "No open deadline ahead.", 15, Ui.INK)); else oppCard(u);
            LinearLayout c = Ui.card(this, v -> open(this::learn, true));
            c.addView(Ui.bold(this, "Learning: " + snap.topicsDone + " of " + snap.topicsTotal + " topics done", 16, Ui.INK));
            if (!snap.nextTitle.isEmpty()) c.addView(Ui.text(this, "Next: " + snap.nextTitle + ". " + snap.nextGoal, 14, Ui.INK));
            body.addView(c);
        }
        List<Career.Page> due = new ArrayList<>();
        for (Career.Page pg : pages) if (pg.reviewDue(today())) due.add(pg);
        if (!due.isEmpty()) {
            body.addView(Ui.bold(this, "Notebook pages to review", 15, Ui.DIM));
            for (Career.Page pg : due) {
                LinearLayout c = Ui.card(this, v -> open(() -> page(pg), false));
                c.addView(Ui.bold(this, pg.title, 16, Ui.WARN));
                c.addView(Ui.text(this, "Close the notebook and explain it from memory.", 14, Ui.INK));
                body.addView(c);
            }
        }
        body.addView(Ui.button(this, "Refresh from the laptop", v -> refresh()));
    }

    private void board() {
        clear("Opportunities");
        if (snap == null) {
            body.addView(Ui.text(this, "Nothing from the laptop yet.", 15, Ui.DIM));
            return;
        }
        body.addView(Ui.text(this, "Nearest deadline first. Applying, accepting and paying are always yours to do.", 13, Ui.DIM));
        for (Career.Opportunity o : snap.board(today())) oppCard(o);
        body.addView(Ui.button(this, "Refresh from the laptop", v -> refresh()));
    }

    private Career.Opportunity find(String id) {
        if (snap != null) for (Career.Opportunity o : snap.opportunities) if (o.id().equals(id)) return o;
        return null;
    }

    private void detail(String id) {
        Career.Opportunity o = find(id);
        if (o == null) { board(); return; }
        clear(o.get("org"));
        body.addView(Ui.bold(this, o.get("title"), 17, Ui.INK));
        body.addView(Ui.text(this, o.kindLabel() + " · " + when(o), 14, Ui.ACCENT));
        String[][] rows = {
            {"next_action", "Next step"}, {"start", "Starts"}, {"location", "Where"}, {"work_mode", "Work mode"},
            {"pay", "Pay"}, {"pay_kind", "Pay kind"}, {"required", "Required"}, {"documents", "Documents"},
            {"eligibility", "Eligibility"}, {"conflicts", "Conflicts"}, {"verified", "Verified"}};
        for (String[] r : rows) {
            if (o.get(r[0]).isEmpty()) continue;
            body.addView(Ui.bold(this, r[1], 13, Ui.DIM));
            body.addView(Ui.text(this, o.get(r[0]), 15, Ui.INK));
        }
        body.addView(Ui.bold(this, "Status", 13, Ui.DIM));
        List<String> sts = new ArrayList<>(snap.statuses);
        if (!sts.contains(o.get("status"))) sts.add(0, o.get("status"));
        Spinner sp = new Spinner(this);
        ArrayAdapter<String> ad = new ArrayAdapter<>(this, android.R.layout.simple_spinner_dropdown_item, sts);
        sp.setAdapter(ad);
        sp.setSelection(sts.indexOf(o.get("status")));
        body.addView(sp);
        body.addView(Ui.button(this, "Save status on the laptop", v -> {
            String st = (String) sp.getSelectedItem();
            if (st != null && !st.equals(o.get("status"))) setStatus(o, st);
        }));
        if (o.get("link").startsWith("https://")) {
            body.addView(Ui.button(this, "Open the posting", v ->
                    startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(o.get("link"))))));
        }
    }

    private void learn() {
        clear("Learn");
        if (snap == null) {
            body.addView(Ui.text(this, "Nothing from the laptop yet.", 15, Ui.DIM));
            return;
        }
        body.addView(Ui.text(this, snap.topicsDone + " of " + snap.topicsTotal + " done. Lessons are made on the laptop: bau learn lesson <topic>.", 14, Ui.DIM));
        for (Career.Topic t : snap.topics) {
            LinearLayout c = Ui.card(this, v -> open(() -> topic(t), false));
            c.addView(Ui.bold(this, (t.done ? "✓ " : "") + t.title, 16, t.done ? Ui.DIM : Ui.INK));
            c.addView(Ui.text(this, t.goal, 14, Ui.INK));
            if (!t.lesson.isEmpty()) c.addView(Ui.text(this, "Lesson saved", 13, Ui.ACCENT));
            body.addView(c);
        }
    }

    private void topic(Career.Topic t) {
        clear(t.title);
        body.addView(Ui.bold(this, "Goal", 13, Ui.DIM));
        body.addView(Ui.text(this, t.goal, 15, Ui.INK));
        if (!t.practice.isEmpty()) {
            body.addView(Ui.bold(this, "Practice (do it yourself)", 13, Ui.DIM));
            body.addView(Ui.text(this, t.practice, 15, Ui.INK));
        }
        body.addView(Ui.bold(this, "Lesson", 13, Ui.DIM));
        TextView l = Ui.text(this, t.lesson.isEmpty() ? "No lesson yet. On the laptop: bau learn lesson " + t.id : t.lesson, 15, Ui.INK);
        l.setTextIsSelectable(true);
        body.addView(l);
        body.addView(Ui.button(this, "Start a notebook page on this", v -> {
            Career.Page pg = new Career.Page();
            pg.title = t.title;
            pages.add(0, pg);
            savePages();
            open(() -> page(pg), false);
        }));
    }

    private void notebook() {
        clear("Notebook");
        body.addView(Ui.text(this, "Your paper notebook stays the real one. Each page comes back the next day, 3 days on and a week on.", 14, Ui.DIM));
        body.addView(Ui.button(this, "New page", v -> {
            EditText e = Ui.edit(this, "What is this page about?", "", false);
            e.setTextColor(android.graphics.Color.BLACK);
            new AlertDialog.Builder(this).setTitle("New page").setView(e)
                    .setPositiveButton("Create", (d, w) -> {
                        String t = e.getText().toString().trim();
                        if (t.isEmpty()) return;
                        Career.Page pg = new Career.Page();
                        pg.title = t;
                        pages.add(0, pg);
                        savePages();
                        open(() -> page(pg), false);
                    }).setNegativeButton("Cancel", null).show();
        }));
        for (Career.Page pg : pages) {
            LinearLayout c = Ui.card(this, v -> open(() -> page(pg), false));
            boolean due = pg.reviewDue(today());
            c.addView(Ui.bold(this, pg.title, 16, due ? Ui.WARN : Ui.INK));
            List<LocalDate> next = pg.reviewDays();
            c.addView(Ui.text(this, pg.created + (due ? " · review due" : next.isEmpty() ? " · all reviews done" : " · next review " + next.get(0)), 13, Ui.DIM));
            body.addView(c);
        }
    }

    private void page(Career.Page pg) {
        clear("Notebook page");
        EditText title = Ui.edit(this, "Title", pg.title, false);
        body.addView(title);
        List<EditText> fields = new ArrayList<>();
        for (String[] part : Career.Page.PARTS) {
            body.addView(Ui.bold(this, part[1], 13, Ui.DIM));
            EditText e = Ui.edit(this, part[1], pg.parts.getOrDefault(part[0], ""), true);
            fields.add(e);
            body.addView(e);
        }
        Runnable save = () -> {
            pg.title = title.getText().toString().trim().isEmpty() ? pg.title : title.getText().toString().trim();
            for (int i = 0; i < fields.size(); i++) pg.parts.put(Career.Page.PARTS[i][0], fields.get(i).getText().toString());
            savePages();
        };
        body.addView(Ui.button(this, "Save", v -> { save.run(); say("Saved.", false); }));
        body.addView(Ui.button(this, "I reviewed it from memory", v -> {
            save.run();
            pg.reviewed = Math.min(Career.Page.SPACING.length, pg.reviewed + 1);
            savePages();
            say("Review " + pg.reviewed + " of " + Career.Page.SPACING.length + " done.", false);
            goBack();
        }));
        body.addView(Ui.button(this, "Delete this page", v -> new AlertDialog.Builder(this)
                .setTitle("Delete \"" + pg.title + "\"?")
                .setPositiveButton("Delete", (d, w) -> { pages.remove(pg); savePages(); goBack(); })
                .setNegativeButton("Keep", null).show()));
    }

    private void settings() {
        clear("Settings");
        body.addView(Ui.text(this, "The laptop's https address and Jarvis key. On the laptop, bau jarvis url prints both. The key is kept encrypted on this device and sent only to that address, in a header.", 14, Ui.DIM));
        EditText addr = Ui.edit(this, "https://…", address(), false);
        addr.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        body.addView(addr);
        EditText key = Ui.edit(this, Secret.get(this, "jarvis").isEmpty() ? "Jarvis key" : "Jarvis key (saved; type to replace)", "", false);
        key.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_PASSWORD);
        body.addView(key);
        body.addView(Ui.button(this, "Save and fetch", v -> {
            String a = addr.getText().toString().trim();
            String k = key.getText().toString().trim();
            String useKey = k.isEmpty() ? Secret.get(this, "jarvis") : k;
            if (Career.endpoint(a, useKey, "/api/learn") == null) {
                say("Needs an https address and a key of 16+ letters, digits, - or _.", true);
                return;
            }
            prefs.edit().putString("address", a).apply();
            if (!k.isEmpty() && !Secret.put(this, "jarvis", k)) { say("The key could not be saved.", true); return; }
            key.setText("");
            refresh();
        }));
        body.addView(Ui.text(this, "Reminders: each open deadline 7, 2 and 1 days before at 9:00 and on the day at 8:00; notebook reviews at 18:00; a study nudge at 19:00. Set now: " + Notify.count(this, "career"), 14, Ui.DIM));
    }
}
