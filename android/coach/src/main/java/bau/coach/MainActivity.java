package bau.coach;

import android.app.Activity;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Context;
import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;
import android.os.SystemClock;
import android.view.View;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import bau.core.Career;
import bau.core.Coach;
import bau.kit.Notify;
import bau.kit.Ui;
import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.time.LocalDate;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.function.Consumer;

/**
 * Career Coach: the owner's career agent, with its own AI on the tablet (docs/COACH-APP.md).
 *
 * What is due is worked out in plain code (no model needed, never wrong about a date). The model
 * on the tablet does the work that needs words: plans the day, writes application answers from his
 * own evidence and names the gaps, teaches, quizzes and grades, and talks things through. It never
 * applies, accepts or pays for anything: those steps are his, and the app says so.
 */
public class MainActivity extends Activity {
    static final String TRACKER = "tracker.json", NOTES = "notes.json", MODEL = "model.gguf";
    private static final int PICK_MODEL = 1, PICK_TRACKER = 2;
    private static final int CTX = 4096, THREADS = 4;

    private final ExecutorService worker = Executors.newSingleThreadExecutor();
    private volatile long model;            // 0 = not loaded
    private volatile boolean stop;
    private volatile boolean busy;
    private String modelState = "not loaded";
    private Career.Snapshot snap;
    private Coach.Notes notes = new Coach.Notes();
    private LinearLayout body;
    private ScrollView scroll;
    private final List<String[]> chat = new ArrayList<>();

    // ---- files

    static String read(File f) {
        try { return f.exists() ? new String(Files.readAllBytes(f.toPath()), StandardCharsets.UTF_8) : ""; }
        catch (Exception e) { return ""; }
    }

    static void write(File f, String s) {
        File tmp = new File(f.getPath() + ".tmp");
        try (OutputStream o = new FileOutputStream(tmp)) {
            o.write(s.getBytes(StandardCharsets.UTF_8));
        } catch (Exception e) { return; }
        tmp.renameTo(f);
    }

    static Career.Snapshot loadTracker(Context c, Coach.Notes n) {
        String s = read(new File(c.getFilesDir(), TRACKER));
        if (s.isEmpty()) return null;
        try {
            Career.Snapshot snap = Career.Snapshot.parse(s);
            n.apply(snap);
            return snap;
        } catch (IllegalArgumentException e) { return null; }
    }

    private void saveNotes() { write(new File(getFilesDir(), NOTES), notes.write()); }

    // ---- screens

    @Override protected void onCreate(Bundle b) {
        super.onCreate(b);
        Notify.channel(this);
        if (android.os.Build.VERSION.SDK_INT >= 33) requestPermissions(new String[] {"android.permission.POST_NOTIFICATIONS"}, 9);
        notes = Coach.Notes.read(read(new File(getFilesDir(), NOTES)));
        snap = loadTracker(this, notes);
        Boot.reschedule(this, snap);

        LinearLayout root = Ui.column(this);
        root.setBackgroundColor(Ui.BG);
        LinearLayout tabs = Ui.row(this);
        tabs.addView(Ui.button(this, "Today", v -> today()));
        tabs.addView(Ui.button(this, "Apply", v -> applyList()));
        tabs.addView(Ui.button(this, "Learn", v -> learn()));
        tabs.addView(Ui.button(this, "Chat", v -> chatScreen()));
        tabs.addView(Ui.button(this, "Setup", v -> setup()));
        root.addView(tabs);
        scroll = new ScrollView(this);
        body = Ui.column(this);
        int p = Ui.dp(this, 14);
        body.setPadding(p, p, p, p);
        scroll.addView(body);
        root.addView(scroll, new LinearLayout.LayoutParams(-1, 0, 1f));
        setContentView(root);
        Ui.insets(this, root);
        loadModel();
        if (snap == null || !new File(getFilesDir(), MODEL).exists()) setup(); else today();
    }

    @Override protected void onDestroy() {
        stop = true;
        long m = model;
        model = 0;
        worker.execute(() -> { if (m != 0) Llm.free(m); });
        worker.shutdown();
        super.onDestroy();
    }

    private void clear(String title) {
        body.removeAllViews();
        body.addView(Ui.title(this, title));
        scroll.scrollTo(0, 0);
    }

    private TextView line(String s) { TextView t = Ui.text(this, s, 16, Ui.INK); body.addView(t); return t; }
    private TextView dim(String s) { TextView t = Ui.text(this, s, 14, Ui.DIM); body.addView(t); return t; }
    private TextView answerBox() { TextView t = Ui.text(this, "", 16, Ui.INK); t.setTextIsSelectable(true); body.addView(t); return t; }

    private void today() {
        clear("Today");
        LocalDate d = LocalDate.now();
        if (snap == null) { line("No tracker yet. Open Setup and pick your tracker file."); return; }
        String brief = Coach.briefing(snap, d);
        body.addView(Ui.bold(this, brief == null ? "Nothing with a date ahead." : brief, 17, Ui.WARN));
        if (!snap.nextTitle.isEmpty()) dim("Next topic: " + snap.nextTitle + "  (" + snap.topicsDone + " of " + snap.topicsTotal + " done)");
        TextView out = answerBox();
        body.addView(Ui.button(this, "Plan my day", v -> ask(Coach.planDay(snap, d), 400, out, null)));
        body.addView(Ui.bold(this, "Open opportunities", 16, Ui.ACCENT));
        for (Career.Opportunity o : snap.board(d)) {
            if (o.isClosed()) continue;
            LinearLayout c = Ui.card(this, v -> apply(o));
            c.addView(Ui.bold(this, o.get("org") + ": " + o.get("title"), 16, Ui.INK));
            c.addView(Ui.text(this, o.kindLabel() + " · " + Coach.dueLine(o, d).replaceFirst("^.*?\\): ", ""), 14, Ui.DIM));
            body.addView(c);
        }
    }

    private void applyList() {
        clear("Applications");
        if (snap == null) { line("No tracker yet. Open Setup."); return; }
        dim("Pick one. You give your own evidence for each requirement; the coach writes the answer from it and names the gaps. You submit it yourself.");
        LocalDate d = LocalDate.now();
        for (Career.Opportunity o : snap.board(d)) {
            LinearLayout c = Ui.card(this, v -> apply(o));
            c.addView(Ui.bold(this, o.get("org") + ": " + o.get("title"), 16, o.isClosed() ? Ui.DIM : Ui.INK));
            c.addView(Ui.text(this, o.get("status") + " · " + o.kindLabel(), 14, Ui.DIM));
            body.addView(c);
        }
    }

    private void apply(Career.Opportunity o) {
        clear(o.get("org"));
        LocalDate d = LocalDate.now();
        body.addView(Ui.bold(this, o.get("title"), 17, Ui.INK));
        dim(o.kindLabel() + " · " + Coach.dueLine(o, d).replaceFirst("^.*?\\): ", ""));
        if (!o.get("link").isEmpty()) { TextView l = dim(o.get("link")); l.setTextIsSelectable(true); }
        if (!o.get("pay").isEmpty()) dim("Pay: " + o.get("pay") + " " + o.get("pay_kind"));

        EditText status = Ui.edit(this, "Status", o.get("status"), false);
        EditText next = Ui.edit(this, "Next action", o.get("next_action"), false);
        body.addView(status);
        body.addView(next);
        body.addView(Ui.button(this, "Save status", v -> {
            notes.status.put(o.id(), status.getText().toString().trim().toUpperCase());
            notes.next.put(o.id(), next.getText().toString().trim());
            saveNotes();
            notes.apply(snap);
            Boot.reschedule(this, snap);
            v.setEnabled(false);
        }));

        List<String> reqs = Coach.requirements(o);
        Map<String, String> ev = notes.evidenceFor(o.id());
        body.addView(Ui.bold(this, reqs.isEmpty() ? "No requirements in the tracker for this one." : "Your evidence, one requirement at a time", 16, Ui.ACCENT));
        List<EditText> boxes = new ArrayList<>();
        for (String r : reqs) {
            line("• " + r);
            EditText e = Ui.edit(this, "What you have actually done (leave empty if nothing yet)", ev.getOrDefault(r, ""), true);
            boxes.add(e);
            body.addView(e);
        }
        TextView gaps = dim("");
        TextView out = answerBox();
        if (notes.drafts.containsKey(o.id())) out.setText(notes.drafts.get(o.id()));
        Runnable keep = () -> {
            for (int i = 0; i < reqs.size(); i++) ev.put(reqs.get(i), boxes.get(i).getText().toString().trim());
            saveNotes();
            List<String> g = Coach.gaps(reqs, ev);
            gaps.setText(g.isEmpty() ? "Every requirement has evidence." : "Gaps (no evidence yet): " + String.join("; ", g));
        };
        keep.run();
        body.addView(Ui.button(this, "Save evidence", v -> keep.run()));
        body.addView(Ui.button(this, "Write my answer", v -> {
            keep.run();
            ask(Coach.draft(o, reqs, ev), 900, out, text -> { notes.drafts.put(o.id(), text); saveNotes(); });
        }));
        body.addView(Ui.button(this, "Copy answer", v -> {
            ClipboardManager cm = (ClipboardManager) getSystemService(CLIPBOARD_SERVICE);
            cm.setPrimaryClip(ClipData.newPlainText("answer", out.getText()));
        }));
        dim("The coach does not submit, accept or pay for anything. Read the answer, fix it, and send it yourself.");
    }

    private void learn() {
        clear("Learn");
        if (snap == null || snap.topics.isEmpty()) { line("No topics yet. Open Setup and pick your tracker file."); return; }
        for (Career.Topic t : snap.topics) {
            LinearLayout c = Ui.card(this, v -> topic(t));
            c.addView(Ui.bold(this, (t.done ? "✓ " : "") + t.title, 16, t.done ? Ui.DIM : Ui.INK));
            if (t.goal != null && !t.goal.isEmpty()) c.addView(Ui.text(this, t.goal, 14, Ui.DIM));
            body.addView(c);
        }
    }

    private void topic(Career.Topic t) {
        clear(t.title);
        if (t.goal != null) dim("Goal: " + t.goal);
        TextView out = answerBox();
        body.addView(Ui.button(this, "Teach me", v -> ask(Coach.lesson(t), 900, out, null)));
        body.addView(Ui.button(this, "Quiz me", v -> ask(Coach.quiz(t), 250, out, text -> runOnUiThread(() -> quiz(t, Coach.questions(text))))));
        Integer best = notes.best.get(t.id);
        if (best != null) dim("Best quiz so far: " + best + " of 6 points (5 passes).");
    }

    private void quiz(Career.Topic t, List<String> qs) {
        if (qs.isEmpty()) { dim("The model gave no questions this time. Tap Quiz me again."); return; }
        clear("Quiz: " + t.title);
        List<Integer> scores = new ArrayList<>();
        TextView total = dim("");
        for (String q : qs) {
            body.addView(Ui.bold(this, q, 16, Ui.INK));
            EditText a = Ui.edit(this, "Your answer", "", true);
            body.addView(a);
            TextView fb = answerBox();
            Button g = Ui.button(this, "Grade", null);
            g.setOnClickListener(v -> {
                g.setEnabled(false);
                ask(Coach.grade(t, q, a.getText().toString()), 200, fb, text -> runOnUiThread(() -> {
                    scores.add(Coach.score(text));
                    int sum = 0;
                    for (int s : scores) sum += Math.max(0, s);
                    total.setText(sum + " points from " + scores.size() + " of " + qs.size() + " answers."
                        + (Coach.passed(scores) ? " Passed: topic done." : ""));
                    if (scores.size() == qs.size()) {
                        notes.best.put(t.id, Math.max(sum, notes.best.getOrDefault(t.id, 0)));
                        saveNotes();
                        notes.apply(snap);
                    }
                }));
            });
            body.addView(g);
        }
        body.addView(total);
    }

    private void chatScreen() {
        clear("Talk to your coach");
        for (String[] m : chat) {
            body.addView(Ui.text(this, (m[0].equals("user") ? "You: " : "Coach: ") + m[1], 16, m[0].equals("user") ? Ui.ACCENT : Ui.INK));
        }
        TextView out = answerBox();
        EditText in = Ui.edit(this, "Ask anything: a deadline, an interview question, a concept…", "", true);
        body.addView(in);
        body.addView(Ui.button(this, "Send", v -> {
            String q = in.getText().toString().trim();
            if (q.isEmpty() || busy) return;
            List<String[]> msgs = new ArrayList<>();
            msgs.add(Coach.msg("system", Coach.context(snap, LocalDate.now())));
            int from = Math.max(0, chat.size() - 8);       // the last four exchanges fit the model's memory
            msgs.addAll(chat.subList(from, chat.size()));
            msgs.add(Coach.msg("user", q));
            chat.add(Coach.msg("user", q));
            in.setText("");
            ask(msgs, 500, out, text -> runOnUiThread(() -> { chat.add(Coach.msg("assistant", text)); chatScreen(); }));
        }));
        scroll.post(() -> scroll.fullScroll(View.FOCUS_DOWN));
    }

    private void setup() {
        clear("Setup");
        File m = new File(getFilesDir(), MODEL);
        line("Model: " + (m.exists() ? (m.length() / 1_000_000) + " MB, " + modelState : "none yet"));
        dim("A GGUF chat model, about 1 GB. Tested with Qwen2.5-1.5B-Instruct Q4_K_M (Apache-2.0). Put it in Download, then pick it here; the app keeps its own copy.");
        body.addView(Ui.button(this, "Pick the model file", v -> pick(PICK_MODEL)));
        line("Tracker: " + (snap == null ? "none yet" : snap.opportunities.size() + " opportunities, " + snap.topics.size() + " topics"));
        dim("The tracker file comes from the laptop (bau learn export, docs/COACH-APP.md), over the USB cable. It never goes online.");
        body.addView(Ui.button(this, "Pick the tracker file", v -> pick(PICK_TRACKER)));
        body.addView(Ui.button(this, "Stop the coach mid-answer", v -> stop = true));
        dim("Reminders: " + Notify.count(this, "coach") + " set (deadlines and a morning briefing).");
    }

    private void pick(int what) {
        Intent i = new Intent(Intent.ACTION_OPEN_DOCUMENT);
        i.addCategory(Intent.CATEGORY_OPENABLE);
        i.setType("*/*");
        startActivityForResult(i, what);
    }

    @Override protected void onActivityResult(int req, int res, Intent data) {
        super.onActivityResult(req, res, data);
        if (res != RESULT_OK || data == null || data.getData() == null) return;
        Uri u = data.getData();
        clear(req == PICK_MODEL ? "Copying the model" : "Reading the tracker");
        TextView t = line("Working…");
        worker.execute(() -> {
            String msg;
            File dest = new File(getFilesDir(), req == PICK_MODEL ? MODEL : TRACKER);
            File tmp = new File(dest.getPath() + ".part");
            try (InputStream in = getContentResolver().openInputStream(u); OutputStream o = new FileOutputStream(tmp)) {
                byte[] buf = new byte[1 << 20];
                long n = 0, shown = 0;
                for (int r; (r = in.read(buf)) > 0; ) {
                    o.write(buf, 0, r);
                    n += r;
                    if (n - shown > 50_000_000) { shown = n; long mb = n / 1_000_000; runOnUiThread(() -> t.setText(mb + " MB copied…")); }
                }
                o.close();
                if (req == PICK_MODEL) {
                    byte[] head = new byte[4];
                    try (InputStream h = new java.io.FileInputStream(tmp)) { h.read(head); }
                    if (!"GGUF".equals(new String(head, StandardCharsets.US_ASCII))) throw new IllegalArgumentException("that file is not a GGUF model");
                    long old = model;
                    model = 0;
                    if (old != 0) Llm.free(old);
                } else {
                    Career.Snapshot.parse(new String(Files.readAllBytes(tmp.toPath()), StandardCharsets.UTF_8));
                }
                if (!tmp.renameTo(dest)) throw new IllegalStateException("could not save the file");
                msg = "Saved.";
            } catch (Exception e) {
                tmp.delete();
                msg = "Not saved: " + e.getMessage();
            }
            String done = msg;
            runOnUiThread(() -> {
                if (req == PICK_TRACKER) { snap = loadTracker(this, notes); Boot.reschedule(this, snap); }
                setup();
                dim(done);
                if (req == PICK_MODEL) loadModel();
            });
        });
    }

    // ---- the model

    private void loadModel() {
        File f = new File(getFilesDir(), MODEL);
        if (model != 0 || !f.exists()) return;
        modelState = "loading…";
        worker.execute(() -> {
            long t0 = SystemClock.elapsedRealtime();
            long h = Llm.load(f.getPath(), CTX, THREADS);
            model = h;
            modelState = h == 0 ? "could not be loaded (is it a chat model in GGUF?)"
                : "ready (loaded in " + (SystemClock.elapsedRealtime() - t0) / 1000 + " s)";
        });
    }

    /** Runs the model on the worker thread and streams into the box; done() gets the whole reply. */
    private void ask(List<String[]> msgs, int maxTokens, TextView out, Consumer<String> done) {
        if (busy) { out.setText("The coach is still answering. Wait, or Setup → Stop."); return; }
        if (!new File(getFilesDir(), MODEL).exists()) { out.setText("No model yet: open Setup and pick the model file."); return; }
        busy = true;
        stop = false;
        out.setText("Thinking…");
        worker.execute(() -> {
            if (model == 0) {            // loading was queued before this on the same thread
                runOnUiThread(() -> out.setText("The model is not loaded: " + modelState));
                busy = false;
                return;
            }
            long[] last = {0};
            long t0 = SystemClock.elapsedRealtime();
            try {
                String text = Llm.run(model, msgs, maxTokens, 0.7f, so -> {
                    long now = SystemClock.elapsedRealtime();
                    if (now - last[0] > 120) { last[0] = now; runOnUiThread(() -> out.setText(so)); }
                    return !stop;
                });
                long secs = (SystemClock.elapsedRealtime() - t0) / 1000;
                runOnUiThread(() -> { out.setText(text); dim("(" + secs + " s on the tablet, nothing sent online)"); });
                if (done != null) done.accept(text);
            } catch (RuntimeException e) {
                runOnUiThread(() -> out.setText("The coach could not answer: " + e.getMessage()));
            } finally {
                busy = false;
            }
        });
    }
}
