# BAU Watch: the whole operation on your tablet

**BAU Watch** is an Android app. It shows the business live on your tablet and lets you
answer Jarvis from it. Four views, one tap apart:

| View | What you see |
|---|---|
| **World** | the operations world: every agent walking to the room of her real job, the Inbox tab and every card waiting for you |
| **Workstation** | the AI workstation floor: each worker, her health, her tasks |
| **Tasks** | the task board: every job moving from Waiting to Working to Done (or Your review, or Stopped) as it really happens; a job that just moved glows for a moment |
| **Jarvis** | Jarvis himself: talk to him (hold the mic: the first time Android asks to let BAU Watch record audio; say Allow), see the briefing, answer his cards |

**Full screen** (the button beside the views) hides Android's own bars and the app's buttons,
so the world or the workstation fills the whole tablet. A swipe from the edge shows Android's
bars for a moment; **Exit full screen** in the top corner brings the buttons back. The app
remembers it the next time you open it.

**Confirming from the tablet.** Jarvis's Accept / Not now cards work from the tablet:
posting, drops, clips, held work, setup steps. It is Jarvis's own page behind his own key,
the same as on the laptop.

Approvals signed with your SSH key (`bau approve`: refunds, payouts and other money moving
out) still need the laptop's terminal. Your signing key never leaves the laptop, so no app
can sign for you.

On two tablets, or a tablet and a phone, pair each one once. Each can show a different view:
the world on one, the task board on the other.

## How it is safe

The tablet reaches Jarvis through an **encrypted SSH tunnel**: the same one BAU already
allows for a station (`docs/LAPTOP-STATION.md`). The laptop lets the tablet's key do two
things only:
- **open Jarvis's screens** (the laptop's port 8766);
- **read Jarvis's address**.

It gets no shell, no other port and no files.

The app pins the computer's key on the first connection, after you compare it. A computer
pretending to be yours is refused. Nothing on the tablet is ever reachable from outside.

**Where Jarvis runs decides where the tablet works:**
- **Your laptop:** on the same Wi-Fi, or from anywhere through Tailscale (below).
- **Your own cloud server:** from anywhere, even when the laptop is off. This was your
  choice, 2026-11-29; see "When the laptop is off" below.

## Set it up

### 1. The laptop answers the tablet (once)

The laptop does the work while the desktop is down (`docs/COLIBRI.md`). On the laptop:

```
sudo apt install openssh-server
sudo bau hq on
```

It starts Jarvis for good as a service. It lets SSH in, by key only and from your home
network only. It also prints the laptop's address, for example `192.168.1.20`.

### 2. Install the app

1. On the tablet, open github.com/BSAJabo258/linux-ai-biz/releases/tag/bau-watch in the browser.
2. Download `bau-watch.apk`.
3. Open it. Android asks to allow installing from the browser: allow it for this once.

### 3. Pair the tablet

1. Open **BAU Watch**. It makes its own key and shows a line starting
   `sudo bau hq allow "ecdsa-sha2-nistp256 …"`. Press **Copy the line**, send it to
   yourself, and type it in the laptop's terminal.
2. In the app, type the laptop's address and your login name on the laptop. Press
   **Check the computer**.
3. The app shows the laptop's key, starting `SHA256:`, and the command to check it, for
   example:
   ```
   sudo ssh-keygen -lf /etc/ssh/ssh_host_ecdsa_key.pub
   ```
   Press **It matches** only if every character is the same.

It opens on the World view. The buttons at the bottom switch views. The screen stays on, and
if the Wi-Fi drops or the laptop restarts, it reconnects by itself within 15 seconds.

## From anywhere: Tailscale

Tailscale is a free private network between your own devices (the owner's choice,
2026-12-09). The tablet then reaches the laptop from mobile data or any Wi-Fi, through the
same SSH tunnel, the same pairing and the same lock line. Jarvis is still never open to the
internet: the laptop's firewall lets SSH in only on Tailscale's own interface
(`tailscale0`) and only from Tailscale addresses (100.64.0.0/10).

1. **On the laptop** (once):
   ```
   curl -fsSL https://tailscale.com/install.sh | sh
   sudo tailscale up
   sudo bau hq on
   tailscale ip -4
   ```
   `tailscale up` prints a link: open it and sign in (Google, Microsoft, GitHub or Apple).
   `tailscale ip -4` prints the laptop's Tailscale address, which starts `100.`.
2. **On the tablet:** install **Tailscale** from the Play Store, open it and sign in with the
   **same account**. Leave it on.
3. **In BAU Watch:** press **Pair again** if it was paired on the home network, type the
   laptop's `100.` address and your login name, press **Check the computer** and compare the
   key as before.

To cut the tablet off, remove it in the Tailscale admin page (login.tailscale.com/admin)
or turn Tailscale off on the tablet. Its BAU key keeps the same two rights only.

## When the laptop is off: your cloud server

Jarvis can't run on the tablet itself: his models need a real computer. To use BAU Watch
when the laptop is off, Jarvis runs on your own small cloud server, which is always on.

1. **Set up the server** with `docs/CLOUD-VM.md`. It keeps only SSH open (key login), and
   Jarvis runs there for good on the server itself. On a small server he uses hosted models
   (your Claude or Z.ai keys, `docs/KEYS.md`) instead of the laptop's local one.
2. **Allow the tablet there.** In the app press **Pair again**, then **Copy the line**, and
   type it on the server (after `ssh bauadmin@YOUR_SERVER_IP`):
   ```
   sudo bau hq allow "ecdsa-sha2-nistp256 ..."
   ```
   The tablet's key may do the same two things as on the laptop: open Jarvis's screens and
   read his address. Nothing else.
3. **In the app**, type the server's address and `bauadmin`, then press **Check the
   computer**. It shows the server's key and which file to compare it with, for example:
   ```
   sudo ssh-keygen -lf /etc/ssh/ssh_host_ecdsa_key.pub
   ```
   Press **It matches** only if every character is the same.

It works from any network: home Wi-Fi, mobile data, anywhere.

## How it was tested

Every build runs the app on an Android emulator (Android 14), on GitHub's machines
(`.github/workflows/android.yml`). The emulator connects to a real OpenSSH server that lets
the tablet's key in only with BAU's own lock line, and to a real Jarvis server with a job on
his board:
- Android's own crypto makes the key and signs in;
- the computer's key is shown with its type, and a different key is refused;
- the tunnel reaches the task board and Jarvis's data;
- the app itself opens with the board live.

The release is published only after that passes. What it does not prove: your tablet's own
Android version, or your server's network. You test those the first time you use it.

## Good to know

- **Updates:** a new build of the app replaces the release. Since 2026-12-20 every build is
  signed with one permanent key (kept in the repository's secrets, never in the code), so
  each new version installs over the last and stays paired. The first build with that key
  still needs the old app removed once (Jarvis can back up and restore its pairing).
- **Another laptop, or a new install:** press **Pair again** in the app.
- **Take a tablet's access away:** on the laptop, remove its line (it ends in
  `bau-watch-…`) from `~/.ssh/authorized_keys`. `sudo bau hq off` closes SSH for everyone.
- The task board alone also works in any browser on the laptop: Jarvis's address with
  `/watch` in place of `/` (for example `http://127.0.0.1:8766/watch?k=…`).
- The app's code is in `android/`. Its tunnel is tested against a real SSH server with BAU's
  own key line (`android/tunnel`). The app is built by `.github/workflows/android.yml`.

## Jarvis works the tablet over USB

When the tablet is plugged into the laptop with **USB debugging** on (Settings > Developer
options > USB debugging), Jarvis can look at it and do a few safe things with it. The tablet
asks "Allow USB debugging?" the first time: press **Allow**. Only a computer you allowed
there can do anything.

Ask Jarvis ("how is the tablet?", "is BC-16 throwing errors?") or use the terminal:

```
bau tablet status                 # model, battery, free space, the app in front, BC-16's version
bau tablet shot                   # a picture of the screen, saved on the laptop only
bau tablet errors com.bau.bc16    # the error lines one app logged
bau tablet open com.bau.bc16      # open an app
bau tablet stop com.bau.bc16      # close an app
bau tablet backup com.bau.bc16    # copy an app's data to the laptop (test builds only)
bau tablet install ~/apks/b26/BC16.apk   # shows the file and its SHA-256, asks y first
```

| Jarvis may | Needs your click |
|---|---|
| read the status, take a screenshot (kept on the laptop, never sent to a model), read an app's errors | nothing |
| open or close an app, copy an app's data to the laptop | nothing (each is written in the audit log) |
| install or update an APK from `~/apks` or BAU_HOME/tablet/apks | **yes**: a card with the file and its SHA-256; never a downgrade, never "grant every permission" |

Jarvis has no way to uninstall apps, wipe or reset the tablet, run his own commands on it,
or tap and type on its screen. Backups and screenshots go to BAU_HOME/tablet on the laptop.

### BAU Watch through the cable (no Wi-Fi needed)

While the tablet is plugged into the laptop, BAU Watch reaches Jarvis through the USB cable.
Jarvis links it by himself every 20 seconds while he runs. You can also do it at once:

```
bau tablet link
```

BAU Watch always tries the cable first and the Wi-Fi address second. Its status line says
**live · USB cable** when it went through the cable. Nothing else changes: the same tablet
key signs in, and the laptop's key you checked when pairing is still checked every time.
When you pull the cable out, BAU Watch goes back to Wi-Fi by itself within 15 seconds.

Never paired yet? Plug the tablet in, then on BAU Watch's pairing screen type **usb** as
the computer's address. Everything else is the same as step 2 above.

How it works: the laptop maps port 8722 on the tablet to its own SSH port 22 (`adb reverse`).
Any app on the tablet could reach that port, just as any device on your Wi-Fi can reach port
22, but only the tablet's own key gets in, and that key can only open Jarvis.

### The business file for Career Coach

`bau tablet desk` copies the department desk to the tablet's Download folder as
`bau-desk.json` (a copy stays in `/var/lib/bau/tablet/desk.json`, owner only). While Jarvis
runs he does it by himself at most once an hour when Career Coach is on the plugged-in
tablet, and the audit chain says `tablet.desk_copied`. In Career Coach: Setup, Pick the
business file. See `docs/DESK.md`.
