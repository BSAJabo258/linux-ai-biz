package bau.studio;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import bau.core.Studio;
import bau.kit.Notify;
import java.io.File;
import java.time.LocalDateTime;
import java.time.ZoneId;
import java.util.ArrayList;
import java.util.List;

/** Sets each demo's reminders again after the device restarts (Android drops alarms then). */
public class Boot extends BroadcastReceiver {
    @Override public void onReceive(Context c, Intent in) {
        if (!Intent.ACTION_BOOT_COMPLETED.equals(in.getAction())) return;
        for (Studio.Demo d : Studio.DEMOS) {
            if (!d.isAssistant) reschedule(c, d, Studio.readRecords(MainActivity.read(new File(c.getFilesDir(), d.key + ".json"))));
        }
    }

    static void reschedule(Context c, Studio.Demo d, List<Studio.Record> records) {
        ZoneId z = ZoneId.systemDefault();
        List<Notify.Item> items = new ArrayList<>();
        for (Studio.Reminder r : Studio.reminders(d, records, LocalDateTime.now(z))) {
            items.add(new Notify.Item(r.id, r.at.atZone(z).toInstant().toEpochMilli(), r.title, d.itemName + " coming up"));
        }
        Notify.replace(c, "studio." + d.key, items);
    }
}
