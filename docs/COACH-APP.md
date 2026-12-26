# Career Coach: your career agent, with its own AI on the tablet

Career Coach does the career work with you on the Android tablet. It runs its own AI model on the
tablet's processor, so it works with no internet and nothing you type leaves the tablet. The app
has no internet permission at all.

It sits beside BAU Watch ([TABLET.md](TABLET.md)) in `android/coach` and is built the same way.
The model engine is llama.cpp (MIT), fetched at a pinned commit by `android/coach/fetch-llama.sh`.

## What it does

| Screen | What the coach does |
|---|---|
| **Today** | Your three most pressing deadlines, worked out in plain code (no AI, never wrong about a date). **Plan my day**: the AI writes at most four steps for today, most urgent first, plus 20 minutes of study. |
| **Apply** | Pick an opportunity. Its requirements are split one per box. You write what you have actually done for each. The app lists the gaps (requirements with no evidence yet). **Write my answer**: the AI writes your application answer from your evidence only, then lists each gap and one way to close it. **Copy answer** puts it on the clipboard. You can also change the status and next action. |
| **Learn** | Your study topics. **Teach me**: a short lesson. **Quiz me**: three questions. You answer, the AI grades each 0 to 2 and explains. 5 points out of 6 marks the topic done. |
| **Chat** | Ask anything (a deadline, an interview question, a concept). The coach knows your open opportunities and your next topic. |
| **Setup** | Pick the model file and the tracker file. A stop button for a long answer. |

Reminders: each open deadline 7, 2 and 1 days before at 9:00 and on the day at 8:00, and a
morning briefing at 8:00 listing what is due. They come back after the tablet restarts. Android
asks once whether the app may show notifications: tap Allow.

**What it never does:** apply, submit, accept terms or pay a fee. Those steps are yours, and the
coach says so. It writes only from what you typed; it is told never to add experience you did
not give it. Read every answer before you use it. A small model can be wrong.

## The Business tab

The coach also runs the business with the same AI on the tablet: the day's plan, the first
message to each lead, video scripts for affiliate offers (your disclosure first), captions
for clip campaigns and posts for your products. It reads the desk the laptop copies over the
cable (`bau tablet desk`, and Jarvis does it by himself hourly while the tablet is plugged
in). Setup, Pick the business file, `bau-desk.json` in Download. See `docs/DESK.md`.

## Set it up

1. **The app:** the release `bau-coach` on GitHub, or ask Jarvis to install it over the cable
   ([TABLET.md](TABLET.md), `tablet_install_apk`).
2. **The model:** a chat model in GGUF format, about 1 GB. The tested one is
   Qwen2.5-1.5B-Instruct Q4_K_M (Apache-2.0) from huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF,
   file `qwen2.5-1.5b-instruct-q4_k_m.gguf`, SHA-256
   `6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e`. Copy it to the tablet's
   Download folder, open Setup, tap **Pick the model file**. The app keeps its own copy (about a
   minute), then loads it.
3. **Your tracker:** on the laptop

   ```bash
   bau learn export ~/Career-Coach-Tracker.json
   ```

   Copy the file to the tablet over the USB cable (not by email or a cloud drive: it holds your
   applications). In Setup tap **Pick the tracker file**. Export and pick it again whenever the
   tracker changes on the laptop. Status changes and evidence you make on the tablet are kept on
   the tablet and win over the imported copy.

## How fast

The model runs on the tablet's own processor. A first answer starts after a few seconds; a long
answer (a full application draft) can take a minute or more. Only one answer runs at a time.
The time each answer took is shown under it.

## For developers

- `android/appcore` (`bau.core.Coach`): the prompts, what is due, requirement splitting, gaps,
  quiz parsing and grading, the coach's notes. Plain Java, tested on any JDK:
  `gradle -p android :appcore:test -PtunnelOnly`.
- `android/coach/src/main/cpp/coach.cpp`: the bridge to llama.cpp (load, chat template,
  sampling, streaming); CPU only, arm64 built for ARMv8.2 dot-product and half-float.
- `android/kit`: notifications and screen helpers.
- CI (`.github/workflows/android.yml`) fetches llama.cpp, installs NDK 29.0.13113456 and CMake
  3.31.6, builds and signs the APK with BAU Watch's permanent key, and publishes `bau-coach` on main.
