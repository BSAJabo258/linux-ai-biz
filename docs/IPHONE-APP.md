# Jarvis for iPhone (the app)

Jarvis as an app on your iPhone that works by itself, with no laptop. It is in
`ios/Jarvis`. (`docs/IPHONE.md` is something else: the laptop's Jarvis page opened in the
iPhone's browser.)

## What it does

- **Talk:** type, or hold the microphone and speak. Your words are turned into text on the
  phone when the phone can, then Jarvis answers in his own voice, out loud (you can switch
  that off).
  The first time, pressing the mic only asks iOS for the Microphone and Speech Recognition;
  allow both, then hold the mic again and talk. When you let go, Jarvis waits up to two
  seconds for your last words before sending. The laptop's Jarvis page inside My laptop may
  use the microphone too (only that page, never the camera).
- **His core:** at the top of Talk, a living core shows what is really happening, nothing
  invented. It slowly orbits when idle. It turns violet and spins fast while his brain
  writes an answer. A department lights up and wires into the core while a tool runs:
  Memory for notes on the phone, and, when the laptop is linked, whatever the laptop's
  departments are doing (Research, Forge, Finance and the rest). Rings follow your voice
  while you speak. The centre beats with each word he says. It pulses amber while decisions
  wait (tap the amber bar to open My laptop and decide there), flashes bright when an answer
  arrives, and shows a red sweep after a failure. The phone buzzes on send, on an answer, on
  a failure and on a new decision. With Reduce Motion on, it barely moves. The laptop is read
  only (`/api/activity` every second, `/api/state` every 8 seconds), with the key in a
  header, over https.
- **His brain, free:** Google's Gemini (free key, no card: aistudio.google.com/apikey) and
  Groq (free key, no card: console.groq.com/keys). Gemini answers first; when it is busy, Groq
  does. A Z.ai or Claude key can be added too, but none is needed. With a Z.ai key, Jarvis
  uses GLM-4.7-Flash and, when Z.ai says it is overloaded, its older GLM-4.5-Flash (both free
  on Z.ai's pricing page, read 2026-12-20).
- **Notes on the phone:** "remember that…", "what did I say about…", "forget note 3". The notes
  stay in the app on this iPhone.
- **Camera:** take one photo and ask about it. It is sent only when you press Send, and
  only to a brain that can see (Gemini, or Claude if you added it; Groq and GLM cannot). The photo is not kept after that answer.
- **Workstation:** the laptop's AI workstation, drawn on the phone and refreshed every 15
  seconds: what got done today, what waits on you, each worker with health, mood and tasks.
  It reads only (`/api/workstation`, key in a header, https only); **Full workstation** opens
  the same full screen view on Workstation, to assign work and approve.
- **My laptop:** when the laptop is on and Tailscale runs on both, this tab opens the
  laptop over the whole screen, laid out like BAU Watch on the tablet: the laptop's own
  pages edge to edge, and a bar along the bottom with **World**, **Workstation**, **Tasks**,
  **Tech** and **Jarvis**, the status (live, or not connected and why; it tries again every 15
  seconds), **Full screen** and **Close**. In full screen the bar goes and **Exit full
  screen** stays in the top corner. It remembers the last view and full screen, upright or
  sideways. It opens only the laptop's own https address.

What it cannot do, on purpose: post, send, buy, approve or change anything outside the
phone. Those stay on the laptop, behind your Accept. The same rules as the laptop's Jarvis
apply: nothing about minors, approvals are yours alone, and what a tool returns is data, not
orders.

**Your keys** are kept in the iPhone's Keychain, on this phone only, and go only to their own
company (Google, Groq, Z.ai or Anthropic). They are never in the code or on GitHub.

**Without internet** the Talk tab cannot answer: an iPhone 13 has no built-in AI model that
apps can use. Your notes are still there.

## The mansion: the app opens on your house

The app opens full screen on the mansion: your assistants at work in their rooms, the money kept
today, this week and in all, the cards waiting for you with Accept and Not now, and Talk to
Jarvis. See `docs/MANSION.md`.

## BAU Team: put an assistant to work

The team opens from the mansion's menu, or from an assistant's record: Jarvis and the four workers, drawn as their own characters from the
world. Tap one and she does her own work with the phone's brains (the keys in Settings): the
day's plan, the first message to each lead, video scripts for affiliate offers with your
disclosure first, captions for clip campaigns, posts for your products and the money report. She
also answers questions. The business comes from the laptop's Jarvis (`/api/desk`, the same
address and key as the Workstation). Copy each text and send it yourself; nothing is sent from
the phone. Talk, Workstation, My laptop and Settings are in the menu at the top right. See
`docs/DESK.md`.

## Put it on your iPhone (once, on the laptop)

You do not need Xcode on the laptop. GitHub's Apple build machine builds the app (unsigned)
each time the code changes, and xtool on the laptop signs it with your own Apple ID and puts it
on the iPhone.

1. **The iPhone cable helper (once):** `sudo apt-get install usbmuxd`
2. **Sign in to xtool (once):** type `xtool auth login`. Choose **1: Password** for a free
   Apple ID. It asks for your Apple ID (the email you sign in to Apple with), your password
   and the code your iPhone shows, and sends them only to Apple. Never type your password on
   the command line. `xtool auth status` then says you are logged in.
3. **Plug the iPhone in**, unlock it and press **Trust**. Turn on Developer Mode
   (Settings > Privacy & Security) if the iPhone asks.
4. **Get the newest build and install it**:
   ```
   gh run download --repo BSAJabo258/linux-ai-biz --name Jarvis-ipa --dir ~/apks/iphone
   xtool install --usb ~/apks/iphone/Jarvis-unsigned.ipa
   ```
   The first time: Settings > General > VPN & Device Management > your Apple ID > Trust.

With a free Apple ID the app runs for 7 days. Then plug the phone in and run step 4 again.

5. **Open Jarvis**, go to **Settings**, paste your free Gemini key (and a free Groq key as backup).
   For **My laptop**: on the laptop, run `bau jarvis phone`. It prints the https address. Put
   that address and the key from `bau jarvis url` (the part after `k=`) in Settings.

## For whoever changes the code

- `Sources/JarvisCore`: plain Swift, no Apple-only parts: the model connections (OpenAI-style
  APIs: Gemini, Groq and Z.ai; and Anthropic's Messages API, endpoints and headers in the comment at the
  top of `Models.swift`), handing over to the next model when one is busy, the phone's tools,
  the notes and the conversation loop (at most 5 tool steps a turn; a photo turn has no tools),
  `Workstation.swift`, the read-only client for the laptop's workstation, and `Core.swift`:
  the core's states (`CoreSignals.mood`), one `CoreEvent` per real step of a turn
  (`Jarvis.onEvent`), and `LaptopPulse`, which reads the laptop's live feed.
- `Sources/Jarvis/CoreView.swift` draws the core with SwiftUI Canvas.
- `Sources/Jarvis`: the SwiftUI screens, Keychain, speech, camera and the laptop page.
- Tests: `swift test` in `ios/Jarvis` (runs on Linux too). `.github/workflows/ios.yml` runs
  them on a Mac and also compiles the whole app for the iPhone simulator.
