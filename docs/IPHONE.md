# The workstation on your iPhone

Your ask (2026-12-14): open the virtual workstation as its own full-screen app, on the
laptop and on your iPhone, even when the iPhone and the laptop both use your tablet's
hotspot.

## What it is

- **`/world`** is the operations world alone: no talk bar, the whole screen, its tabs (HQ,
  Floor, Inbox, Workstation, Mission Control) in one row you swipe on a phone. **Jarvis**
  (top right) goes back to the full Jarvis page. Cards that wait for you still pop up over it.
- Two fingers on the Floor zoom in where they are; one finger drags; a double tap resets.
- Tap a character, then **Follow NAME** to keep the camera on her as she works; **See it all** goes back to the whole office.
- The floor fills the screen edge to edge; turn the phone sideways for the biggest view. Tapping a character (or **Panels**) slides her panel in over the floor; **Close** puts it away.
- Coming back to it after the phone slept fetches the world again at once.
- Turn the phone sideways for the HQ picture: it is wide.

## Why Tailscale, not the hotspot

Jarvis listens on this laptop only (127.0.0.1), and that stays: it is one of BAU's rules
(`CLAUDE.md`, "Never weaken the host"). A hotspot often keeps the devices on it apart, so a
local link may not work at all. Tailscale is already on this laptop: `tailscale serve`
passes your private Tailscale network (only devices signed in to your account) to Jarvis
over HTTPS, from any network. Nothing is opened to the internet. Jarvis still asks for his
key on the page and on every action, and every Accept is still yours.

## Set it up once

1. **On the laptop**, check where things stand:

   ```bash
   bau jarvis phone
   ```

   If it says "Not ready yet", it prints the exact lines to run (they need your password).
   The first one turns on `tailscale serve` for Jarvis's port. If Tailscale says HTTPS is
   not enabled for your network, open the link it prints and switch on HTTPS certificates,
   then run that line again. The next lines let Jarvis answer the laptop's Tailscale name.
   Run `bau jarvis phone` again until it prints your link. It checks the link for real: it
   must reach Jarvis and be refused without his key.

2. **On the iPhone:** install **Tailscale** from the App Store and sign in with the same
   account as the laptop.
3. Open the link `bau jarvis phone` printed in **Safari**, then **Share > Add to Home
   Screen**. From the Home Screen it opens without Safari's bars.

The link holds Jarvis's key, so keep it to yourself. To cut the phone off, remove it in
Tailscale's admin page or turn Tailscale off on the phone. To stop the link for every
device, on the laptop: `sudo tailscale serve reset`.

## Not done yet

- Tested here: the `/world` page in a real browser at iPhone sizes (390×844 and 844×390)
  and the key and name checks (`tests/test_assistant.py`, `tests/test_phone.py`). Not yet
  tested on your iPhone or through your tablet's hotspot.
- The laptop's Jarvis runs the installed copy, which gets this after it is merged and the
  nightly update installs it.
- The key is in the link, as it is for Jarvis's other pages. A sign-in that keeps it out
  of the address is planned.
