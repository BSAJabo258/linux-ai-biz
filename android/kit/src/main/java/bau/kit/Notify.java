package bau.kit;

import android.app.AlarmManager;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.net.Uri;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

/**
 * Reminders: each one an AlarmManager alarm that posts a notification. A group (by prefix) is
 * replaced as a whole, so a changed deadline or a deleted record leaves no stale reminder.
 * Inexact alarms (no exact-alarm permission needed); Android may hold one a few minutes.
 */
public final class Notify {
    public static final String CHANNEL = "reminders";

    private Notify() {}

    public static final class Item {
        public final String id, title, body;
        public final long at;

        public Item(String id, long at, String title, String body) {
            this.id = id; this.at = at; this.title = title; this.body = body;
        }
    }

    public static void channel(Context c) {
        NotificationManager nm = c.getSystemService(NotificationManager.class);
        if (nm != null && nm.getNotificationChannel(CHANNEL) == null) {
            nm.createNotificationChannel(new NotificationChannel(CHANNEL, "Reminders",
                    NotificationManager.IMPORTANCE_HIGH));
        }
    }

    private static SharedPreferences prefs(Context c) {
        return c.getSharedPreferences("kit.alarms", Context.MODE_PRIVATE);
    }

    private static PendingIntent intent(Context c, String id, String title, String body) {
        Intent i = new Intent(c, Alarm.class)
                .setData(Uri.parse("bau-alarm://" + c.getPackageName() + "/" + Uri.encode(id)))
                .putExtra("id", id).putExtra("title", title).putExtra("body", body);
        return PendingIntent.getBroadcast(c, id.hashCode(), i,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
    }

    /** Cancel every reminder of this group, then set these (the ones still ahead). */
    public static void replace(Context c, String group, List<Item> items) {
        channel(c);
        AlarmManager am = c.getSystemService(AlarmManager.class);
        if (am == null) return;
        Set<String> old = prefs(c).getStringSet(group, new HashSet<>());
        for (String id : old) am.cancel(intent(c, id, "", ""));
        Set<String> now = new HashSet<>();
        long t = System.currentTimeMillis();
        for (Item it : items) {
            if (it.at <= t) continue;
            am.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, it.at, intent(c, it.id, it.title, it.body));
            now.add(it.id);
        }
        prefs(c).edit().putStringSet(group, now).apply();
    }

    public static int count(Context c, String group) {
        return prefs(c).getStringSet(group, new HashSet<>()).size();
    }

    /** Posts the reminder; tapping it opens the app. */
    public static final class Alarm extends BroadcastReceiver {
        @Override public void onReceive(Context c, Intent in) {
            channel(c);
            Intent open = c.getPackageManager().getLaunchIntentForPackage(c.getPackageName());
            PendingIntent tap = open == null ? null : PendingIntent.getActivity(c, 0, open,
                    PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
            String id = in.getStringExtra("id");
            Notification n = new Notification.Builder(c, CHANNEL)
                    .setSmallIcon(android.R.drawable.ic_popup_reminder)
                    .setContentTitle(in.getStringExtra("title"))
                    .setContentText(in.getStringExtra("body"))
                    .setStyle(new Notification.BigTextStyle().bigText(in.getStringExtra("body")))
                    .setContentIntent(tap)
                    .setAutoCancel(true)
                    .build();
            NotificationManager nm = c.getSystemService(NotificationManager.class);
            if (nm != null) nm.notify(id == null ? 0 : id.hashCode(), n);
        }
    }
}
