package bau.coach;

import android.content.Context;
import android.net.Uri;
import android.os.SystemClock;
import bau.core.Business;
import bau.core.Career;
import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.function.LongConsumer;

/**
 * The one model on the tablet, shared by Career Coach and BAU Team (two screens of one app: one
 * copy in memory, one thread). Loaded once and kept while the app runs.
 */
final class Brain {
    static final String MODEL = "model.gguf", DESK = "desk.json", TRACKER = "tracker.json";
    static final int CTX = 4096, THREADS = 4;
    static final ExecutorService worker = Executors.newSingleThreadExecutor();
    static volatile long model;            // 0 = not loaded
    static volatile boolean stop;
    static volatile boolean busy;
    static volatile String state = "not loaded";

    private Brain() {}

    static void load(Context c) {
        File f = new File(c.getFilesDir(), MODEL);
        if (model != 0 || !f.exists() || "loading…".equals(state)) return;
        state = "loading…";
        worker.execute(() -> {
            long t0 = SystemClock.elapsedRealtime();
            long h = Llm.load(f.getPath(), CTX, THREADS);
            model = h;
            state = h == 0 ? "could not be loaded (is it a chat model in GGUF?)"
                : "ready (loaded in " + (SystemClock.elapsedRealtime() - t0) / 1000 + " s)";
        });
    }

    /** Copies a picked file in, checked for what it must be; on the worker thread. "Saved." or why not. */
    static String copyIn(Context c, Uri u, String name, LongConsumer progress) {
        File dest = new File(c.getFilesDir(), name);
        File tmp = new File(dest.getPath() + ".part");
        try (InputStream in = c.getContentResolver().openInputStream(u); OutputStream o = new FileOutputStream(tmp)) {
            byte[] buf = new byte[1 << 20];
            long n = 0, shown = 0;
            for (int r; (r = in.read(buf)) > 0; ) {
                o.write(buf, 0, r);
                n += r;
                if (n - shown > 50_000_000) { shown = n; progress.accept(n); }
            }
            o.close();
            if (MODEL.equals(name)) {
                byte[] head = new byte[4];
                try (InputStream h = new java.io.FileInputStream(tmp)) { h.read(head); }
                if (!"GGUF".equals(new String(head, StandardCharsets.US_ASCII))) throw new IllegalArgumentException("that file is not a GGUF model");
                long old = model;
                model = 0;
                state = "not loaded";
                if (old != 0) Llm.free(old);
            } else if (DESK.equals(name)) {
                Business.Desk.parse(new String(Files.readAllBytes(tmp.toPath()), StandardCharsets.UTF_8));
            } else {
                Career.Snapshot.parse(new String(Files.readAllBytes(tmp.toPath()), StandardCharsets.UTF_8));
            }
            if (!tmp.renameTo(dest)) throw new IllegalStateException("could not save the file");
            return "Saved.";
        } catch (Exception e) {
            tmp.delete();
            return "Not saved: " + e.getMessage();
        }
    }
}
