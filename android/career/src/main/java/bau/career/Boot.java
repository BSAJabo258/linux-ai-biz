package bau.career;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import bau.core.Career;
import bau.kit.Notify;
import java.io.File;
import java.time.LocalDate;
import java.time.LocalDateTime;
import java.time.ZoneId;
import java.util.ArrayList;
import java.util.List;

/** Sets the reminders again after the tablet restarts (Android drops alarms on reboot). */
public class Boot extends BroadcastReceiver {
    @Override public void onReceive(Context c, Intent in) {
        if (!Intent.ACTION_BOOT_COMPLETED.equals(in.getAction())) return;
        Career.Snapshot s = null;
        String cached = MainActivity.read(new File(c.getFilesDir(), "tracker.json"));
        if (!cached.isEmpty()) {
            try { s = Career.Snapshot.parse(cached); } catch (IllegalArgumentException e) { s = null; }
        }
        reschedule(c, s, Career.readPages(MainActivity.read(new File(c.getFilesDir(), "notebook.json"))));
    }

    /** Every deadline and review reminder still ahead, plus a study nudge at 19:00 for two weeks. */
    static void reschedule(Context c, Career.Snapshot s, List<Career.Page> pages) {
        ZoneId z = ZoneId.systemDefault();
        LocalDateTime now = LocalDateTime.now(z);
        List<Notify.Item> items = new ArrayList<>();
        for (Career.Reminder r : Career.plan(s, pages, now)) {
            items.add(new Notify.Item(r.id, r.when.atZone(z).toInstant().toEpochMilli(), r.title, r.body));
        }
        String next = s != null && !s.nextTitle.isEmpty() ? "Next topic: " + s.nextTitle : "Open Career and pick a topic.";
        for (int d = 0; d < 14; d++) {
            LocalDate day = now.toLocalDate().plusDays(d);
            items.add(new Notify.Item("career.study." + day, day.atTime(19, 0).atZone(z).toInstant().toEpochMilli(),
                    "Study 20 minutes", next));
        }
        Notify.replace(c, "career", items);
    }
}
