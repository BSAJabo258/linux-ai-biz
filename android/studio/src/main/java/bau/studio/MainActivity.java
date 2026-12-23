package bau.studio;

import android.Manifest;
import android.app.Activity;
import android.app.AlertDialog;
import android.app.DatePickerDialog;
import android.app.TimePickerDialog;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.text.InputType;
import android.widget.ArrayAdapter;
import android.widget.Button;
import android.widget.CheckBox;
import android.widget.EditText;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.Spinner;
import android.widget.TextView;
import bau.core.Studio;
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
import java.time.LocalDateTime;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Deque;
import java.util.HashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * BAUBSA Studio for Android (docs/ANDROID-APPS.md), the same showcase as the iPhone's
 * (ios/Studio): the ten demonstrations of what a custom app can do, each keeping its records on
 * the device (works offline) with totals, groups, upcoming dates, reminders, CSV export and,
 * where it fits, photos. Demonstrations, not promises that every feature already exists.
 */
public class MainActivity extends Activity {
    static final String TAGLINE = "Tell BAUBSA what you need your iPhone to do. We'll help turn your idea into an application.";
    private static final int PICK_PHOTO = 7, TAKE_PHOTO = 8;

    private final Handler ui = new Handler(Looper.getMainLooper());
    private final ExecutorService net = Executors.newSingleThreadExecutor();
    private final Deque<Runnable> back = new ArrayDeque<>();
    private final Map<String, List<String[]>> chats = new HashMap<>();
    private LinearLayout body;
    private ScrollView scroll;
    private TextView status;
    private Runnable current;
    private String photoField;            // the form field waiting for a photo
    private Studio.Record photoRecord;
    private Runnable photoDone;

    @Override protected void onCreate(Bundle b) {
        super.onCreate(b);
        LinearLayout root = Ui.column(this);
        root.setBackgroundColor(Ui.BG);
        int p = Ui.dp(this, 12);
        LinearLayout bar = Ui.row(this);
        bar.addView(Ui.button(this, "All demos", v -> open(this::home, true)));
        bar.addView(Ui.button(this, "Back", v -> goBack()));
        root.addView(bar);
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
        open(this::home, true);
    }

    @Override public void onBackPressed() { goBack(); }

    private void goBack() {
        if (back.isEmpty()) { if (current != null) open(this::home, true); return; }
        current = back.pop();
        current.run();
    }

    private void open(Runnable screen, boolean top) {
        if (top) back.clear(); else if (current != null) back.push(current);
        current = screen;
        say("", false);
        screen.run();
    }

    private void clear(String title) {
        body.removeAllViews();
        body.addView(Ui.title(this, title));
        scroll.scrollTo(0, 0);
    }

    private void say(String s, boolean bad) {
        status.setText(s);
        status.setTextColor(bad ? Ui.BAD : Ui.DIM);
    }

    // ---- storage

    static String read(File f) {
        try { return f.exists() ? new String(Files.readAllBytes(f.toPath()), StandardCharsets.UTF_8) : ""; }
        catch (Exception e) { return ""; }
    }

    private File store(Studio.Demo d) { return new File(getFilesDir(), d.key + ".json"); }

    private File photos() {
        File f = new File(getFilesDir(), "photos");
        if (!f.exists()) f.mkdirs();
        return f;
    }

    private List<Studio.Record> load(Studio.Demo d) { return Studio.readRecords(read(store(d))); }

    private boolean save(Studio.Demo d, List<Studio.Record> rs) {
        try {
            File f = store(d), tmp = new File(f.getPath() + ".tmp");
            try (OutputStream o = new FileOutputStream(tmp)) { o.write(Studio.writeRecords(rs).getBytes(StandardCharsets.UTF_8)); }
            if (!tmp.renameTo(f)) throw new Exception("could not save");
            Boot.reschedule(this, d, rs);
            return true;
        } catch (Exception e) {
            say("Not saved: " + e.getMessage(), true);
            return false;
        }
    }

    // ---- screens

    private void home() {
        clear("BAUBSA Studio");
        body.addView(Ui.text(this, TAGLINE, 17, Ui.ACCENT));
        body.addView(Ui.text(this, "Ten demonstrations of what a custom app can do. Everything you type stays on this device.", 14, Ui.DIM));
        for (Studio.Demo d : Studio.DEMOS) {
            LinearLayout c = Ui.card(this, v -> open(() -> demo(d), false));
            c.addView(Ui.bold(this, d.name, 17, Ui.INK));
            c.addView(Ui.text(this, d.problem, 14, Ui.DIM));
            body.addView(c);
        }
    }

    private static String money(double v) { return String.format(Locale.US, "%,.2f", v); }

    private void demo(Studio.Demo d) {
        if (d.isAssistant) { assistant(d); return; }
        clear(d.name);
        body.addView(Ui.text(this, d.problem, 14, Ui.DIM));
        List<Studio.Record> rs = load(d);
        Studio.Summary s = Studio.summary(d, rs, LocalDateTime.now());
        LinearLayout sum = Ui.card(this, null);
        String head = s.count + " " + d.itemName.toLowerCase(Locale.US) + (s.count == 1 ? "" : "s");
        if (s.total != null) {
            Studio.Field af = d.field(d.amountField);
            head += " · " + af.label + " total " + (af.kind == Studio.Kind.MONEY ? "$" + money(s.total) : money(s.total).replace(".00", ""));
        }
        sum.addView(Ui.bold(this, head, 16, Ui.INK));
        if (!s.groups.isEmpty()) {
            StringBuilder g = new StringBuilder();
            for (Map.Entry<String, Integer> e : s.groups) g.append(g.length() == 0 ? "" : " · ").append(e.getKey()).append(" ").append(e.getValue());
            sum.addView(Ui.text(this, g.toString(), 14, Ui.DIM));
        }
        if (!s.upcoming.isEmpty()) {
            Studio.Record n = s.upcoming.get(0);
            sum.addView(Ui.text(this, "Next: " + n.get(d.titleField) + " at " + n.get(d.dateField).replace('T', ' '), 14, Ui.WARN));
        }
        body.addView(sum);
        LinearLayout acts = Ui.row(this);
        acts.addView(Ui.button(this, "Add " + d.itemName.toLowerCase(Locale.US), v -> open(() -> form(d, null), false)));
        acts.addView(Ui.button(this, "Export CSV", v -> {
            Intent i = new Intent(Intent.ACTION_SEND).setType("text/plain")
                    .putExtra(Intent.EXTRA_SUBJECT, d.name + ".csv")
                    .putExtra(Intent.EXTRA_TEXT, Studio.csv(d, load(d)));
            startActivity(Intent.createChooser(i, "Send the CSV"));
        }));
        body.addView(acts);
        for (Studio.Record r : rs) {
            LinearLayout c = Ui.card(this, v -> open(() -> form(d, r.id), false));
            c.addView(Ui.bold(this, r.get(d.titleField), 16, Ui.INK));
            List<String> bits = new ArrayList<>();
            if (d.groupField != null && !r.get(d.groupField).isEmpty()) bits.add(r.get(d.groupField));
            if (d.dateField != null && !r.get(d.dateField).isEmpty()) bits.add(r.get(d.dateField).replace('T', ' '));
            if (d.amountField != null && !r.get(d.amountField).isEmpty()) bits.add(d.field(d.amountField).label + " " + r.get(d.amountField));
            if (!bits.isEmpty()) c.addView(Ui.text(this, String.join(" · ", bits), 14, Ui.DIM));
            for (Studio.Field f : d.fields) {
                if (f.kind == Studio.Kind.PHOTO && !r.get(f.id).isEmpty()) {
                    ImageView iv = thumb(r.get(f.id), 120);
                    if (iv != null) c.addView(iv);
                }
            }
            body.addView(c);
        }
        if (rs.isEmpty()) body.addView(Ui.text(this, "Nothing yet. Add the first " + d.itemName.toLowerCase(Locale.US) + ".", 15, Ui.DIM));
    }

    private ImageView thumb(String name, int dp) {
        File f = new File(photos(), name);
        if (!f.exists()) return null;
        Bitmap bm = BitmapFactory.decodeFile(f.getPath());
        if (bm == null) return null;
        ImageView iv = new ImageView(this);
        iv.setImageBitmap(bm);
        iv.setAdjustViewBounds(true);
        iv.setMaxHeight(Ui.dp(this, dp));
        return iv;
    }

    /** Add (id null) or change one record; every field drawn from the demo's description. */
    private void form(Studio.Demo d, String id) {
        List<Studio.Record> rs = load(d);
        Studio.Record found = null;
        for (Studio.Record r : rs) if (r.id.equals(id)) found = r;
        final Studio.Record rec = found == null ? new Studio.Record() : found.copy();
        final boolean isNew = found == null;
        clear((isNew ? "New " : "") + d.itemName.toLowerCase(Locale.US));
        List<Runnable> collect = new ArrayList<>();
        for (Studio.Field f : d.fields) {
            body.addView(Ui.bold(this, f.label, 13, Ui.DIM));
            switch (f.kind) {
                case TEXT: case LONG_TEXT: case NUMBER: case MONEY: {
                    EditText e = Ui.edit(this, f.label, rec.get(f.id), f.kind == Studio.Kind.LONG_TEXT);
                    if (f.kind == Studio.Kind.NUMBER || f.kind == Studio.Kind.MONEY) {
                        e.setInputType(InputType.TYPE_CLASS_NUMBER | InputType.TYPE_NUMBER_FLAG_DECIMAL | InputType.TYPE_NUMBER_FLAG_SIGNED);
                    }
                    if (f.id.equals("phone")) e.setInputType(InputType.TYPE_CLASS_PHONE);
                    body.addView(e);
                    collect.add(() -> rec.put(f.id, e.getText().toString().trim()));
                    break;
                }
                case CHOICE: {
                    List<String> opts = new ArrayList<>();
                    opts.add("");
                    opts.addAll(f.choices);
                    Spinner sp = new Spinner(this);
                    sp.setAdapter(new ArrayAdapter<>(this, android.R.layout.simple_spinner_dropdown_item, opts));
                    sp.setSelection(Math.max(0, opts.indexOf(rec.get(f.id))));
                    body.addView(sp);
                    collect.add(() -> rec.put(f.id, (String) sp.getSelectedItem()));
                    break;
                }
                case TOGGLE: {
                    CheckBox cb = new CheckBox(this);
                    cb.setText(f.label);
                    cb.setTextColor(Ui.INK);
                    cb.setChecked("yes".equals(rec.get(f.id)));
                    body.addView(cb);
                    collect.add(() -> rec.put(f.id, cb.isChecked() ? "yes" : ""));
                    break;
                }
                case DATE: {
                    Button bt = Ui.button(this, rec.get(f.id).isEmpty() ? "Pick date and time" : rec.get(f.id).replace('T', ' '), null);
                    bt.setOnClickListener(v -> pickDate(rec, f.id, bt));
                    body.addView(bt);
                    break;
                }
                case PHOTO: {
                    LinearLayout box = Ui.column(this);
                    Runnable show = () -> {
                        box.removeAllViews();
                        ImageView iv = rec.get(f.id).isEmpty() ? null : thumb(rec.get(f.id), 200);
                        if (iv != null) box.addView(iv);
                    };
                    show.run();
                    body.addView(box);
                    LinearLayout row = Ui.row(this);
                    row.addView(Ui.button(this, "Take photo", v -> {
                        photoField = f.id; photoRecord = rec; photoDone = show;
                        try { startActivityForResult(new Intent("android.media.action.IMAGE_CAPTURE"), TAKE_PHOTO); }
                        catch (Exception e) { say("No camera app on this device.", true); }
                    }));
                    row.addView(Ui.button(this, "Choose photo", v -> {
                        photoField = f.id; photoRecord = rec; photoDone = show;
                        startActivityForResult(new Intent(Intent.ACTION_GET_CONTENT).setType("image/*"), PICK_PHOTO);
                    }));
                    row.addView(Ui.button(this, "Remove", v -> { rec.put(f.id, ""); show.run(); }));
                    body.addView(row);
                    break;
                }
            }
        }
        body.addView(Ui.button(this, "Save", v -> {
            for (Runnable c : collect) c.run();
            List<String> bad = Studio.problems(d, rec);
            if (!bad.isEmpty()) { say(String.join(". ", bad) + ".", true); return; }
            List<Studio.Record> all = load(d);
            boolean replaced = false;
            for (int i = 0; i < all.size(); i++) if (all.get(i).id.equals(rec.id)) { all.set(i, rec); replaced = true; }
            if (!replaced) all.add(0, rec);
            if (save(d, all)) { goBack(); say("Saved.", false); }
        }));
        if (!isNew) {
            body.addView(Ui.button(this, "Delete", v -> new AlertDialog.Builder(this)
                    .setTitle("Delete \"" + rec.get(d.titleField) + "\"?")
                    .setPositiveButton("Delete", (dl, w) -> {
                        List<Studio.Record> all = load(d);
                        all.removeIf(r -> r.id.equals(rec.id));
                        if (save(d, all)) { goBack(); say("Deleted.", false); }
                    }).setNegativeButton("Keep", null).show()));
        }
    }

    private void pickDate(Studio.Record rec, String field, Button bt) {
        LocalDateTime t = Studio.parseDate(rec.get(field));
        if (t == null) t = LocalDateTime.now().withSecond(0).withNano(0).plusHours(1).withMinute(0);
        final LocalDateTime start = t;
        new DatePickerDialog(this, (v, y, m, day) -> new TimePickerDialog(this, (tv, h, min) -> {
            String s = Studio.dateText(LocalDateTime.of(y, m + 1, day, h, min));
            rec.put(field, s);
            bt.setText(s.replace('T', ' '));
        }, start.getHour(), start.getMinute(), false).show(),
                start.getYear(), start.getMonthValue() - 1, start.getDayOfMonth()).show();
    }

    @Override protected void onActivityResult(int req, int res, Intent data) {
        super.onActivityResult(req, res, data);
        if (res != RESULT_OK || data == null || photoRecord == null) return;
        String name = UUID.randomUUID() + ".jpg";
        File out = new File(photos(), name);
        try {
            if (req == TAKE_PHOTO) {
                Object o = data.getExtras() == null ? null : data.getExtras().get("data");
                if (!(o instanceof Bitmap)) { say("The camera returned no picture.", true); return; }
                try (OutputStream os = new FileOutputStream(out)) { ((Bitmap) o).compress(Bitmap.CompressFormat.JPEG, 90, os); }
            } else if (req == PICK_PHOTO && data.getData() != null) {
                Uri u = data.getData();
                try (InputStream in = getContentResolver().openInputStream(u); OutputStream os = new FileOutputStream(out)) {
                    if (in == null) throw new Exception("could not open the picture");
                    byte[] buf = new byte[65536];
                    int n;
                    while ((n = in.read(buf)) > 0) os.write(buf, 0, n);
                }
            } else {
                return;
            }
            photoRecord.put(photoField, name);
            if (photoDone != null) photoDone.run();
        } catch (Exception e) {
            say("The photo could not be kept: " + e.getMessage(), true);
        }
    }

    // ---- the AI assistant demo

    private void assistant(Studio.Demo d) {
        clear(d.name);
        body.addView(Ui.text(this, d.problem, 14, Ui.DIM));
        String prov = getSharedPreferences("studio", MODE_PRIVATE).getString("provider", "groq");
        List<String> names = new ArrayList<>();
        int sel = 0;
        for (int i = 0; i < Studio.PROVIDERS.length; i++) {
            names.add(Studio.PROVIDERS[i][1]);
            if (Studio.PROVIDERS[i][0].equals(prov)) sel = i;
        }
        Spinner sp = new Spinner(this);
        sp.setAdapter(new ArrayAdapter<>(this, android.R.layout.simple_spinner_dropdown_item, names));
        sp.setSelection(sel);
        body.addView(sp);
        EditText key = Ui.edit(this, "API key (kept encrypted on this device)", "", false);
        key.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_PASSWORD);
        body.addView(key);
        body.addView(Ui.button(this, "Save key", v -> {
            String id = Studio.PROVIDERS[sp.getSelectedItemPosition()][0];
            getSharedPreferences("studio", MODE_PRIVATE).edit().putString("provider", id).apply();
            String k = key.getText().toString().trim();
            if (k.isEmpty()) { say("Type the key first.", true); return; }
            say(Secret.put(this, "ai." + id, k) ? "Key saved." : "The key could not be saved.", false);
            key.setText("");
        }));
        List<String[]> chat = chats.computeIfAbsent("chat", x -> new ArrayList<>());
        LinearLayout log = Ui.column(this);
        Runnable draw = () -> {
            log.removeAllViews();
            for (String[] m : chat) {
                LinearLayout c = Ui.card(this, null);
                c.addView(Ui.bold(this, m[0].equals("user") ? "You" : "Assistant", 13, Ui.DIM));
                TextView t = Ui.text(this, m[1], 15, Ui.INK);
                t.setTextIsSelectable(true);
                c.addView(t);
                log.addView(c);
            }
        };
        draw.run();
        body.addView(log);
        EditText msg = Ui.edit(this, "Ask something", "", true);
        body.addView(msg);
        body.addView(Ui.button(this, "Send", v -> {
            String text = msg.getText().toString().trim();
            if (text.isEmpty()) return;
            String[] p = Studio.PROVIDERS[sp.getSelectedItemPosition()];
            String k = Secret.get(this, "ai." + p[0]);
            if (k.isEmpty()) { say("Add a key for " + p[1] + " first.", true); return; }
            chat.add(new String[] {"user", text});
            msg.setText("");
            draw.run();
            say("Asking " + p[1] + "…", false);
            List<String[]> history = new ArrayList<>(chat);
            net.execute(() -> {
                String reply;
                boolean bad = false;
                try {
                    reply = ask(p, k, history);
                } catch (Exception e) {
                    reply = e.getMessage();
                    bad = true;
                }
                final String r = reply;
                final boolean b = bad;
                ui.post(() -> {
                    if (b) { say(r, true); return; }
                    chat.add(new String[] {"assistant", r});
                    say("", false);
                    draw.run();
                });
            });
        }));
        body.addView(Ui.button(this, "Clear the conversation", v -> { chat.clear(); draw.run(); }));
    }

    private String ask(String[] p, String key, List<String[]> history) throws Exception {
        HttpURLConnection c = (HttpURLConnection) new URL(p[2]).openConnection();
        c.setConnectTimeout(20000);
        c.setReadTimeout(60000);
        c.setDoOutput(true);
        c.setRequestMethod("POST");
        c.setRequestProperty("Authorization", "Bearer " + key);
        c.setRequestProperty("Content-Type", "application/json");
        c.setRequestProperty("User-Agent", "bau-studio/1");
        try (OutputStream o = c.getOutputStream()) { o.write(Studio.chatBody(history, p[3]).getBytes(StandardCharsets.UTF_8)); }
        int code = c.getResponseCode();
        if (code != 200) { c.disconnect(); throw new Exception("The AI company answered " + code + ". Check the key."); }
        try (InputStream in = c.getInputStream()) {
            ByteArrayOutputStream bo = new ByteArrayOutputStream();
            byte[] buf = new byte[8192];
            int n;
            while ((n = in.read(buf)) > 0) bo.write(buf, 0, n);
            String r = Studio.chatReply(bo.toString("UTF-8"));
            if (r == null) throw new Exception("The answer could not be read.");
            return r;
        } finally {
            c.disconnect();
        }
    }
}
