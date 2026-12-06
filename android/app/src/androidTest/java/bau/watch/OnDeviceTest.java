package bau.watch;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;
import static org.junit.Assert.fail;
import static org.junit.Assume.assumeTrue;

import android.content.Context;
import android.os.Bundle;
import android.os.SystemClock;

import androidx.test.core.app.ActivityScenario;
import androidx.test.ext.junit.runners.AndroidJUnit4;
import androidx.test.platform.app.InstrumentationRegistry;

import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.atomic.AtomicReference;

import org.junit.Test;
import org.junit.runner.RunWith;

/**
 * BAU Watch on a real Android (the emulator in .github/workflows/android.yml): Android's own
 * crypto makes the key and signs in, the tunnel reaches a real OpenSSH server with BAU's own
 * key line and a real Jarvis server on the machine the emulator runs on (10.0.2.2, Android's
 * alias for that machine's 127.0.0.1), and the app itself shows the task board. The workflow
 * passes the server's details as instrumentation arguments; without them the tests that need
 * the server are skipped.
 */
@RunWith(AndroidJUnit4.class)
public class OnDeviceTest {
    static Bundle args() {
        return InstrumentationRegistry.getArguments();
    }

    static String arg(String name) {
        String v = args().getString(name);
        return v == null ? "" : new String(android.util.Base64.decode(v, android.util.Base64.NO_WRAP),
                StandardCharsets.UTF_8);
    }

    static boolean haveServer() {
        return args().getString("host") != null;
    }

    /** In CI (require_server=1) a missing server fails; elsewhere the test is skipped. */
    static void needServer() {
        if ("1".equals(args().getString("require_server"))) {
            assertTrue("the server's details did not reach the device", haveServer());
        }
        assumeTrue(haveServer());
    }

    static String get(String url, String key) throws Exception {
        HttpURLConnection c = (HttpURLConnection) URI.create(url).toURL().openConnection();
        c.setConnectTimeout(10000);
        c.setReadTimeout(20000);
        if (key != null) {
            c.setRequestProperty("X-Jarvis-Key", key);
        }
        assertEquals(200, c.getResponseCode());
        try (InputStream in = c.getInputStream()) {
            byte[] b = new byte[1 << 20];
            int n, all = 0;
            while ((n = in.read(b, all, b.length - all)) > 0) {
                all += n;
            }
            return new String(b, 0, all, StandardCharsets.UTF_8);
        }
    }

    @Test
    public void androidMakesTheTabletsKey() throws Exception {
        String[] k = Tunnel.newKey("bau-watch-test");
        assertTrue(k[0].contains("PRIVATE KEY"));
        assertTrue(k[1], k[1].matches("ecdsa-sha2-nistp256 [A-Za-z0-9+/]{40,}={0,2} bau-watch-test"));
    }

    @Test
    public void theComputersKeyIsShownToCompare() throws Exception {
        needServer();
        String[] seen = Tunnel.hostKey(args().getString("host"), 22);
        assertEquals(arg("fp"), seen[0]);
        assertEquals("ecdsa", seen[1]);
    }

    @Test
    public void theTunnelReachesJarvisAndHisBoard() throws Exception {
        needServer();
        try (Tunnel t = Tunnel.open(args().getString("host"), 22, args().getString("user"),
                arg("priv"), arg("pub"), arg("fp"))) {
            assertTrue(get(t.url("/watch"), null).contains("task board"));
            String board = get("http://127.0.0.1:" + t.localPort() + "/api/board", t.jarvisKey());
            assertTrue(board, board.contains("Weekly earnings report"));
        }
    }

    @Test
    public void anotherComputerIsRefused() throws Exception {
        needServer();
        try {
            Tunnel.open(args().getString("host"), 22, args().getString("user"), arg("priv"),
                    arg("pub"), "SHA256:AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA").close();
            fail("a computer with another key must be refused");
        } catch (com.jcraft.jsch.JSchException expected) {
            // refused before any sign-in
        }
    }

    @Test
    public void theAppShowsTheTaskBoardLive() throws Exception {
        needServer();
        Context ctx = InstrumentationRegistry.getInstrumentation().getTargetContext();
        ctx.getSharedPreferences("bau-watch", Context.MODE_PRIVATE).edit()
                .putString("host", args().getString("host")).putString("user", args().getString("user"))
                .putString("pin", arg("fp")).putString("priv", arg("priv")).putString("pub", arg("pub"))
                .putString("view", "/watch").commit();
        try (ActivityScenario<MainActivity> sc = ActivityScenario.launch(MainActivity.class)) {
            AtomicReference<String> title = new AtomicReference<>("");
            AtomicReference<String> status = new AtomicReference<>("");
            long until = SystemClock.uptimeMillis() + 90000;
            while (SystemClock.uptimeMillis() < until) {
                sc.onActivity(a -> {
                    title.set(a.web == null || a.web.getTitle() == null ? "" : a.web.getTitle());
                    status.set(a.status == null ? "" : a.status.getText().toString());
                });
                if (title.get().contains("Task Board") && status.get().startsWith("live")) {
                    break;
                }
                SystemClock.sleep(1000);
            }
            assertEquals("Task Board · BAU", title.get());
            assertTrue(status.get(), status.get().startsWith("live"));
            AtomicReference<String> url = new AtomicReference<>("");
            sc.onActivity(a -> url.set(a.web.getUrl()));
            assertTrue(url.get(), url.get().startsWith("http://127.0.0.1:"));
            assertFalse(url.get().contains(args().getString("host")));   // only the tunnel's end
        }
    }

    @Test
    public void fullScreenHidesTheBarsAndIsRemembered() {
        // The owner, 2026-12-06: the workstation full screen on the tablet. No server needed:
        // a paired-looking app shows its watch screen and tries to connect in the background.
        Context ctx = InstrumentationRegistry.getInstrumentation().getTargetContext();
        ctx.getSharedPreferences("bau-watch", Context.MODE_PRIVATE).edit()
                .putString("host", "192.0.2.1").putString("user", "nobody")
                .putString("pin", "SHA256:x").putString("priv", "x").putString("pub", "x")
                .putBoolean("full", false).commit();
        try (ActivityScenario<MainActivity> sc = ActivityScenario.launch(MainActivity.class)) {
            sc.onActivity(a -> {
                assertEquals(android.view.View.VISIBLE, a.bar.getVisibility());
                assertEquals(android.view.View.GONE, a.exitFull.getVisibility());
                a.setFull(true);
                assertEquals(android.view.View.GONE, a.bar.getVisibility());
                assertEquals(android.view.View.VISIBLE, a.exitFull.getVisibility());
            });
        }
        assertTrue(ctx.getSharedPreferences("bau-watch", Context.MODE_PRIVATE)
                .getBoolean("full", false));
        try (ActivityScenario<MainActivity> sc = ActivityScenario.launch(MainActivity.class)) {
            sc.onActivity(a -> {
                assertEquals(android.view.View.GONE, a.bar.getVisibility());   // remembered
                a.exitFull.performClick();
                assertEquals(android.view.View.VISIBLE, a.bar.getVisibility());
            });
        }
        assertFalse(ctx.getSharedPreferences("bau-watch", Context.MODE_PRIVATE)
                .getBoolean("full", true));
    }
}
