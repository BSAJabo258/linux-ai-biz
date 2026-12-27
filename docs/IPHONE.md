# Your two phone apps: BAU World and BAU Tech

Your ask (2026-12-27): the world should run like a real game app, the whole screen, where you
watch everything and accept things; anything technical goes in an app of its own, and you
switch between them. Tailscale keeps both reachable. (The first version, 2026-12-14, was
Jarvis's page with its menus hidden.)

## BAU World: watch and accept

The whole screen is the 3D headquarters. No menus, no tabs, no terminal words.

- **Move and zoom:** one finger moves the building, two fingers pinch to zoom and turn it. The
  **+**, **-** and whole-building buttons do the same with one thumb.
- **Who's running what:** the faces along the bottom are your crew. The ring is green while she
  works, amber when she waits for you, red when she stopped. Tap a face, or tap her in the
  building: the camera goes to her and stays with her, and a panel shows her job, how many
  steps are done and what she delivered.
- **Needs you:** the amber button at the top right. It opens the cards one at a time with
  **Accept** and **Not now**, the same cards and the same rules as in Jarvis. A tap in the first
  moment after a card opens counts for nothing, so a stray tap approves nothing.
- **Tell them what to do:** tap Jarvis to talk to him by typing; tap an assistant to give her
  work.
- **What just happened** shows for a few seconds: who started, finished, stopped or needs you.
- **Tech** (top right) appears only when something technical waits. It opens the other app.
- The screen stays on while you watch. If the connection drops it says so, and says that what
  you see is from before.

Every move is from the real records, as always: nobody walks or types for show.

## BAU Tech: everything technical

- **To do:** setup steps that need the computer (installs, sign-ins, passwords) and problems the
  watch found. Each shows its exact command with a **Copy** button for your terminal app;
  **Open it there** opens it on the computer's own screen.
- **How it's running:** autopilot, money machine, HOLD and any problem.
- **Open:** World, Workstation, Task board, and the full Jarvis with all his tools.

Business choices (prices, limits, how many posts a day) stay in BAU World: they are yours, not
technical. The rule is in `src/bau/setup_steps.py` (`technical`).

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
3. `bau jarvis phone` prints two links. Open each in **Safari**, then **Share > Add to Home
   Screen**. You get two icons, **BAU World** and **BAU Tech**, that open without Safari's bars;
   switch between them like any other apps. If you added the old `/world` page before, delete
   that icon and add this one, so it gets the new name and picture.

The links hold Jarvis's key, so keep them to yourself. To cut the phone off, remove it in
Tailscale's admin page or turn Tailscale off on the phone. To stop the link for every
device, on the laptop: `sudo tailscale serve reset`.

## Not done yet

- Tested here in a real browser at phone sizes (390x844 and 844x390) with sample jobs: tapping,
  pinching, accepting a card, following someone who walks (`tests/test_phone_apps.py`,
  `tests/test_phone.py`). Not yet tested on your iPhone, or for how smoothly it runs there. It
  lowers its own picture quality on a slow phone.
- Your laptop's Jarvis runs the installed copy, which gets this after it is merged and the
  nightly update installs it.
- A signed approval (`bau approve`) still happens on the computer, never on a phone.
- The key is in the link, as it is for Jarvis's other pages. A sign-in that keeps it out
  of the address is planned.
