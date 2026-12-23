# Career and BAUBSA Studio on Android

The same two apps as on the iPhone ([CAREER-APP.md](CAREER-APP.md), [APP-STUDIO.md](APP-STUDIO.md)),
for the Android tablet (or any Android 8 or newer). They sit beside BAU Watch ([TABLET.md](TABLET.md))
in `android/` and are built the same way: plain Java, no extra libraries.

| App | Package | What it does |
|---|---|---|
| Career | `bau.career` | The laptop's opportunity tracker and learning plan, deadline reminders, your notebook |
| BAUBSA Studio | `bau.studio` | The ten demonstrations of what a custom app can do, everything kept on the device |

## Career

- **Today:** the most urgent open deadline, how many learning topics are done and the next one,
  and notebook pages due for review.
- **Opportunities:** every record from the tracker, nearest deadline first, closed ones last. Each
  says in words whether it is a job, a paid pathway, free training (not a job) or a business
  resource (not cash). Open one to see what it needs and to change its status on the laptop.
  The app changes the status only; applying, accepting and paying stay yours.
- **Learn:** the topics with their goal, the practice task and the lesson made on the laptop
  (`bau learn lesson TOPIC`).
- **Notebook:** your pages in your format (purpose, vocabulary, explanation, demonstration, your
  attempt, mistakes, connection, recall, next). Each page comes back the next day, 3 days on and a
  week on. Your paper notebook stays the real one.
- **Reminders:** each open deadline 7, 2 and 1 days before at 9:00 and on the day at 8:00, notebook
  reviews at 18:00, and a 20-minute study nudge at 19:00 for the next two weeks. They come back
  after the tablet restarts. Android asks once whether the app may show notifications: tap Allow.

**Settings:** the laptop's https address and Jarvis key, the same pair the iPhone app uses. On the
laptop:

```bash
bau jarvis url      # prints the address and key
bau jarvis phone    # checks the https address your devices reach
```

The key is kept encrypted with the Android Keystore and sent only to that address, in a header.
Without the laptop the app shows the last copy it fetched.

## BAUBSA Studio

The home screen carries the business's line: "Tell BAUBSA what you need your iPhone to do. We'll
help turn your idea into an application." Each demo keeps its records on the device (works with
no internet), shows totals and groups, the next date ahead, sets a reminder before each date,
exports a CSV (Export CSV, then pick where to send it) and, in the Contractor, Artist and
Inventory demos, keeps a photo (Take photo uses the camera app; Choose photo picks one).

The Personal AI Assistant demo talks to Groq or Google Gemini with your own free key (kept
encrypted on the device, sent only to that company).

These are demonstrations, not promises that every feature a customer needs already exists.

## Install on the tablet

GitHub builds both apps with BAU Watch (`.github/workflows/android.yml`), signed with the same
permanent key so each update installs over the last. After a change reaches main they are on the
releases `bau-career` and `bau-studio`. With the tablet on the USB cable and USB debugging allowed:

```bash
adb install -r bau-career.apk
adb install -r bau-studio.apk
```

or let Jarvis do it with the `tablet_install_apk` card (APKs in `~/apks`).

## Checks

- The shared core (`android/appcore`: the tracker's data, board order, reminders, notebook, the
  ten demos, totals, CSV, checks, the assistant's request) runs as plain Java tests:
  `gradle -p android :appcore:test -PtunnelOnly`.
- `tests/test_appstudio.py` checks the Android demos name the same ten as `bau apps demos`.
- The screens are compiled in CI; they have no emulator test yet.
