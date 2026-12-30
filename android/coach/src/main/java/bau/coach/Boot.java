package bau.coach;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import bau.core.Career;
import bau.core.Coach;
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
        Coach.Notes n = Coach.Notes.read(MainActivity.read(new File(c.getFilesDir(), MainActivity.NOTES)));
        reschedule(c, MainActivity.loadTracker(c, n));
    }

    /** Every deadline reminder still ahead, plus the morning briefing at 8:00 for two weeks. */
    static void reschedule(Context c, Career.Snapshot s) {
        ZoneId z = ZoneId.systemDefault();
        LocalDateTime now = LocalDateTime.now(z);
        List<Notify.Item> items = new ArrayList<>();
        for (Career.Reminder r : Career.plan(s, new ArrayList<>(), now)) {
            items.add(new Notify.Item(r.id, r.when.atZone(z).toInstant().toEpochMilli(), r.title, r.body));
        }
        for (int d = 0; d < 14; d++) {
            LocalDate day = now.toLocalDate().plusDays(d);
            String brief = Coach.briefing(s, day);
            if (brief == null) continue;
            items.add(new Notify.Item("coach.brief." + day, day.atTime(8, 0).atZone(z).toInstant().toEpochMilli(),
                    "Your coach: today's deadlines", brief));
        }
        Notify.replace(c, "coach", items);
    }
}
