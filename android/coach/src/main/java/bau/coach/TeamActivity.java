package bau.coach;

import android.app.Activity;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Intent;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Color;
import android.graphics.drawable.GradientDrawable;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.view.Gravity;
import android.view.View;
import android.view.WindowInsets;
import android.view.WindowInsetsController;
import android.widget.EditText;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.ScrollView;
import android.widget.TextView;
import bau.core.Business;
import bau.core.Json;
import bau.core.Team;
import bau.kit.Ui;
import java.io.File;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.function.Consumer;

/**
 * BAU Team (the owner, 2026-12-26: the AI assistants are the whole application, full screen):
 * Jarvis and the four workers fill the screen as their own characters from the laptop's world;
 * tap one and she does her own work with the model on this tablet (offline): the day's plan,
 * first messages to leads, affiliate videos, clip captions, product posts, the money report, or
 * any question. What a text must carry is put in by code (bau.core.Business). Nothing is sent:
 * the owner copies each text and sends it himself.
 */
public class TeamActivity extends Activity {
    private static final int PICK_MODEL = 1, PICK_DESK = 2;
    private final Handler ui = new Handler(Looper.getMainLooper());
    private final List<Runnable> animations = new ArrayList<>();
    private Bitmap sheet;
    private Map<String, Object> meta;
    private Business.Desk desk;
    private Team.Member open;          // the one on screen, or null for the whole team
    private LinearLayout body;
    private ScrollView scroll;

    @Override protected void onCreate(Bundle b) {
        super.onCreate(b);
        try (InputStream png = getAssets().open("characters.png"); InputStream js = getAssets().open("characters.json")) {
            sheet = BitmapFactory.decodeStream(png);
            meta = Json.object(new String(js.readAllBytes(), StandardCharsets.UTF_8));
        } catch (Exception e) {
            sheet = null;
        }
        desk = MainActivity.loadDesk(this);
        Brain.load(this);
        scroll = new ScrollView(this);
        scroll.setBackgroundColor(Ui.BG);
        body = Ui.column(this);
        int p = Ui.dp(this, 18);
        body.setPadding(p, p, p, p);
        scroll.addView(body);
        setContentView(scroll);
        fullScreen();
        team();
    }

    @Override public void onWindowFocusChanged(boolean has) {
        super.onWindowFocusChanged(has);
        if (has) fullScreen();
    }

    @Override protected void onDestroy() {
        stopAnimations();
        Brain.stop = true;
        super.onDestroy();
    }

    @SuppressWarnings("deprecation")
    @Override public void onBackPressed() {
        if (open != null) team(); else super.onBackPressed();
    }

    @SuppressWarnings("deprecation")
    private void fullScreen() {
        if (Build.VERSION.SDK_INT >= 30) {
            getWindow().setDecorFitsSystemWindows(false);
            WindowInsetsController c = getWindow().getInsetsController();
            if (c != null) {
                c.hide(WindowInsets.Type.systemBars());
                c.setSystemBarsBehavior(WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE);
            }
        } else {
            getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY
                | View.SYSTEM_UI_FLAG_FULLSCREEN | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION
                | View.SYSTEM_UI_FLAG_LAYOUT_STABLE);
        }
    }

    private boolean wide() { return getResources().getConfiguration().screenWidthDp >= 720; }

    private void clear() {
        stopAnimations();
        body.removeAllViews();
        scroll.scrollTo(0, 0);
    }

    // ---- the whole team

    private void team() {
        open = null;
        clear();
        LinearLayout head = Ui.row(this);
        head.setGravity(Gravity.CENTER_VERTICAL);
        LinearLayout titles = Ui.column(this);
        titles.addView(Ui.text(this, "BAU Team", 30, Ui.INK));
        titles.addView(Ui.text(this, status(), 14, Ui.DIM));
        head.addView(titles, new LinearLayout.LayoutParams(0, -2, 1f));
        head.addView(Ui.button(this, "Setup", v -> setup()));
        body.addView(head);

        if (desk == null) {
            body.addView(member(new Team.Member("jarvis", "Jarvis", "lead", "jarvis", 100,
                "Plug the tablet into the laptop. I copy the business here by myself every hour while I run "
                + "(or run: bau tablet desk). Then tap Setup and pick bau-desk.json from Download."), false));
            return;
        }
        List<Team.Member> all = Team.roster(desk);
        int cols = getResources().getConfiguration().screenWidthDp >= 1000 ? 5 : wide() ? 3 : 2;
        LinearLayout row = null;
        for (int i = 0; i < all.size(); i++) {
            if (i % cols == 0) {
                row = Ui.row(this);
                body.addView(row);
            }
            row.addView(member(all.get(i), true), new LinearLayout.LayoutParams(0, -2, 1f));
        }
        for (int i = all.size() % cols; i != 0 && i < cols; i++) row.addView(new View(this), new LinearLayout.LayoutParams(0, 1, 1f));
        body.addView(Ui.text(this, "Tap someone to put her to work. Everything is written here on the tablet; you send it yourself.", 14, Ui.DIM));
    }

    private String status() {
        boolean hasModel = new File(getFilesDir(), Brain.MODEL).exists();
        return (desk == null ? "No business file yet" : "Business from the laptop, " + desk.exportedAt)
            + " · AI on this tablet: " + (hasModel ? Brain.state : "no model yet (Setup)");
    }

    /** Her card: her character, name, job, health and what she is on. */
    private LinearLayout member(Team.Member m, boolean tap) {
        LinearLayout c = Ui.card(this, tap ? v -> her(m) : null);
        c.setGravity(Gravity.CENTER_HORIZONTAL);
        LinearLayout.LayoutParams lp = (LinearLayout.LayoutParams) c.getLayoutParams();
        lp.setMargins(Ui.dp(this, 6), Ui.dp(this, 6), Ui.dp(this, 6), Ui.dp(this, 6));
        c.addView(sprite(m.look, "idle", 2));
        TextView n = Ui.bold(this, m.name, 20, Ui.INK);
        n.setGravity(Gravity.CENTER);
        c.addView(n);
        TextView j = Ui.text(this, m.job, 14, Ui.ACCENT);
        j.setGravity(Gravity.CENTER);
        c.addView(j);
        if (!"jarvis".equals(m.role)) c.addView(health(m.health));
        if (m.next != null && !m.next.isEmpty()) {
            TextView x = Ui.text(this, m.next, 13, Ui.DIM);
            x.setGravity(Gravity.CENTER);
            c.addView(x);
        }
        return c;
    }

    private View health(int h) {
        ProgressBar p = new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal);
        p.setMax(100);
        p.setProgress(Math.max(0, Math.min(100, h)));
        p.setProgressTintList(android.content.res.ColorStateList.valueOf(h > 66 ? Color.rgb(80, 220, 120) : h > 33 ? Ui.WARN : Ui.BAD));
        return p;
    }

    // ---- one of them, at work

    private void her(Team.Member m) {
        open = m;
        clear();
        body.addView(Ui.button(this, "← The team", v -> team()));
        LinearLayout split = wide() ? Ui.row(this) : Ui.column(this);
        LinearLayout left = Ui.column(this);
        left.setGravity(Gravity.CENTER_HORIZONTAL);
        ImageView face = sprite(m.look, "idle", 3);
        left.addView(face);
        left.addView(Ui.bold(this, m.name, 26, Ui.INK));
        left.addView(Ui.text(this, m.job, 16, Ui.ACCENT));
        if (!"jarvis".equals(m.role)) left.addView(health(m.health));
        if (m.next != null && !m.next.isEmpty()) left.addView(Ui.text(this, "Now: " + m.next, 14, Ui.DIM));
        LinearLayout right = Ui.column(this);
        int p = Ui.dp(this, 12);
        right.setPadding(wide() ? p : 0, p, 0, 0);
        if (wide()) {
            split.addView(left, new LinearLayout.LayoutParams(0, -2, 1f));
            split.addView(right, new LinearLayout.LayoutParams(0, -2, 2f));
        } else {
            split.addView(left);
            split.addView(right);
        }
        body.addView(split);

        TextView out = Ui.text(this, "", 16, Ui.INK);
        out.setTextIsSelectable(true);
        LinearLayout extra = Ui.column(this);
        right.addView(Ui.bold(this, m.jobs.isEmpty() ? "Nothing for her on the desk yet" : "Her work", 18, Ui.WARN));
        for (Team.Job j : m.jobs) {
            right.addView(Ui.button(this, j.label, v -> work(face, m, j.prompt, out, extra, j)));
        }
        right.addView(out);
        right.addView(Ui.button(this, "Copy", v -> copy(out.getText())));
        right.addView(extra);
        right.addView(Ui.bold(this, "Ask " + m.name, 18, Ui.WARN));
        EditText q = Ui.edit(this, "A question for " + m.name, "", true);
        right.addView(q);
        right.addView(Ui.button(this, "Ask", v -> {
            String s = q.getText().toString().trim();
            if (!s.isEmpty()) work(face, m, Business.askHer(desk, m.name, m.job, s), out, extra, null);
        }));
    }

    private void work(ImageView face, Team.Member m, List<String[]> prompt, TextView out, LinearLayout extra, Team.Job job) {
        extra.removeAllViews();
        Consumer<String> done = text -> ui.post(() -> {
            stopAnimations();
            animate(face, m.look, "idle");
            if (job != null && job.hooks) {
                for (String h : Business.lines(text)) {
                    String cap = Business.caption(h, job.campaign);
                    TextView t = Ui.text(this, cap, 15, Ui.INK);
                    t.setTextIsSelectable(true);
                    extra.addView(t);
                    extra.addView(Ui.button(this, "Copy this caption", x -> copy(cap)));
                }
                return;
            }
            String finished = job == null ? text : job.finish.apply(text);
            out.setText(finished);
            List<String> w = Business.warnings(finished);
            if (!w.isEmpty()) extra.addView(Ui.text(this, "Check before sending, it says: " + String.join(", ", w), 14, Ui.WARN));
        });
        stopAnimations();
        animate(face, m.look, "work");
        ask(prompt, 500, out, done, () -> ui.post(() -> { stopAnimations(); animate(face, m.look, "idle"); }));
    }

    private void ask(List<String[]> msgs, int maxTokens, TextView out, Consumer<String> done, Runnable failed) {
        if (Brain.busy) { out.setText("Someone is still writing. Wait a moment."); failed.run(); return; }
        if (!new File(getFilesDir(), Brain.MODEL).exists()) { out.setText("No AI model on the tablet yet: tap Setup on the team screen and pick it."); failed.run(); return; }
        Brain.busy = true;
        Brain.stop = false;
        out.setText("Working…");
        Brain.worker.execute(() -> {
            try {
                if (Brain.model == 0) {
                    ui.post(() -> out.setText("The model is not loaded: " + Brain.state));
                    failed.run();
                    return;
                }
                long[] last = {0};
                long t0 = SystemClock.elapsedRealtime();
                String text = Llm.run(Brain.model, msgs, maxTokens, 0.7f, so -> {
                    long now = SystemClock.elapsedRealtime();
                    if (now - last[0] > 120) { last[0] = now; ui.post(() -> out.setText(so)); }
                    return !Brain.stop;
                });
                long secs = (SystemClock.elapsedRealtime() - t0) / 1000;
                ui.post(() -> out.setText(text));
                done.accept(text);
                ui.post(() -> out.append("\n\n(" + secs + " s on the tablet, nothing sent online)"));
            } catch (RuntimeException e) {
                ui.post(() -> out.setText("Could not answer: " + e.getMessage()));
                failed.run();
            } finally {
                Brain.busy = false;
            }
        });
    }

    private void copy(CharSequence s) {
        ClipboardManager cm = (ClipboardManager) getSystemService(CLIPBOARD_SERVICE);
        cm.setPrimaryClip(ClipData.newPlainText("text", s));
    }

    // ---- her character from the world's sprite sheet (src/bau/ui/world, scripts/world_sprites.py)

    private final Map<String, Bitmap[]> frames = new HashMap<>();

    private Bitmap[] frames(String look, String anim) {
        String key = look + "/" + anim;
        if (frames.containsKey(key)) return frames.get(key);
        Bitmap[] out = new Bitmap[0];
        if (sheet != null) {
            Map<String, Object> who = Json.map(Json.map(meta.get("characters")).get(look));
            Map<String, Object> a = Json.map(Json.map(who.get("animations")).get(anim));
            List<Object> f = Json.list(meta, "frame");
            int w = f.size() == 2 ? ((Number) f.get(0)).intValue() : 96, h = f.size() == 2 ? ((Number) f.get(1)).intValue() : 132;
            int row = Json.num(a, "row"), n = Json.num(a, "frames");
            if (!a.isEmpty() && (row + 1) * h <= sheet.getHeight()) {
                out = new Bitmap[n];
                for (int k = 0; k < n; k++) out[k] = Bitmap.createBitmap(sheet, k * w, row * h, w, h);
            }
        }
        frames.put(key, out);
        return out;
    }

    private ImageView sprite(String look, String anim, int scale) {
        ImageView v = new ImageView(this);
        v.setScaleType(ImageView.ScaleType.FIT_CENTER);
        v.setLayoutParams(new LinearLayout.LayoutParams(Ui.dp(this, 64 * scale), Ui.dp(this, 88 * scale)));   // the frame's 96:132
        GradientDrawable glow = new GradientDrawable(GradientDrawable.Orientation.TOP_BOTTOM,
            new int[] {Color.argb(0, 63, 214, 255), Color.argb(60, 63, 214, 255)});
        glow.setCornerRadius(Ui.dp(this, 12));
        v.setBackground(glow);
        animate(v, look, anim);
        return v;
    }

    private void animate(ImageView v, String look, String anim) {
        Bitmap[] f = frames(look, anim);
        if (f.length == 0) return;
        int[] k = {0};
        long every = "work".equals(anim) ? 160 : 480;
        Runnable r = new Runnable() {
            @Override public void run() {
                v.setImageBitmap(f[k[0]++ % f.length]);
                ui.postDelayed(this, every);
            }
        };
        animations.add(r);
        ui.post(r);
    }

    private void stopAnimations() {
        for (Runnable r : animations) ui.removeCallbacks(r);
        animations.clear();
    }

    // ---- setup: the business file and the model, both picked from the tablet's files

    private void setup() {
        open = null;
        clear();
        body.addView(Ui.button(this, "← The team", v -> team()));
        body.addView(Ui.title(this, "Setup"));
        body.addView(Ui.text(this, status(), 14, Ui.DIM));
        body.addView(Ui.text(this, "The business file comes from the laptop over the USB cable: Jarvis copies it by himself "
            + "every hour while the tablet is plugged in, or run bau tablet desk. It lands in Download as bau-desk.json.", 15, Ui.INK));
        body.addView(Ui.button(this, "Pick the business file", v -> pick(PICK_DESK)));
        body.addView(Ui.text(this, "The AI model: a GGUF chat model of about 1 GB in Download (tested: Qwen2.5-1.5B-Instruct "
            + "Q4_K_M, Apache-2.0). Career Coach and the team share it.", 15, Ui.INK));
        body.addView(Ui.button(this, "Pick the model file", v -> pick(PICK_MODEL)));
        body.addView(Ui.button(this, "Stop whoever is writing", v -> Brain.stop = true));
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
        TextView t = Ui.text(this, "Working…", 15, Ui.WARN);
        body.addView(t);
        Brain.worker.execute(() -> {
            String msg = Brain.copyIn(this, u, req == PICK_MODEL ? Brain.MODEL : Brain.DESK,
                n -> ui.post(() -> t.setText(n / 1_000_000 + " MB copied…")));
            ui.post(() -> {
                if (req == PICK_DESK) desk = MainActivity.loadDesk(this);
                if (req == PICK_MODEL) Brain.load(this);
                setup();
                body.addView(Ui.text(this, msg, 15, msg.startsWith("Saved") ? Ui.ACCENT : Ui.BAD));
            });
        });
    }
}
