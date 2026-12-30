# Career for iPhone (the app)

A separate iPhone app for your opportunity-to-employment plan. It lives in `ios/Career`. It
shows what `bau learn` keeps on the laptop and reminds you on the phone, so you don't miss a
deadline.

## What it does

- **Today:** the most urgent deadline with the days left, what's waiting on you, your next
  lesson, and notebook pages due for review.
- **Opportunities:** every record in the tracker, nearest deadline first. Each card says
  what it is in words ("Job", "Free training (not a job)"). Open one to see its details and
  official page, and change its status. The status change goes to the laptop's tracker.
  Everything else is changed on the laptop with `bau learn opp set`.
- **Learn:** the study topics, with each topic's goal, practice task and saved lesson.
- **Notebook:** pages in your notebook's format (purpose, vocabulary, explanation,
  demonstration, attempt, mistakes, connection, recall, next step). Each page comes back for
  review the next day, 3 days later and a week later. The paper notebook is still the real
  one.
- **Reminders:** the phone itself sends them, even with the app closed. Each open deadline
  warns you 7 days, 2 days and 1 day before, and at 8 AM on the day. There's also a daily
  study reminder at the hour you pick.

**Where it gets data:** it reads `GET /api/learn` from the laptop's Jarvis over Tailscale,
https only, with the Jarvis key in a header. It keeps the last copy on the phone, so it still
works away from the laptop. The key stays in this iPhone's Keychain.

**What it won't do:** apply for anything, send anything or spend money. You submit
applications yourself.

## Put it on your iPhone

The same way as Jarvis (docs/IPHONE-APP.md), with the Career build:

```
gh run download --repo BSAJabo258/linux-ai-biz --name Career-ipa --dir ~/apks/iphone
```

Then sign and install `~/apks/iphone/Career-unsigned.ipa` the way the Jarvis app is
installed. In Settings, paste the address and key from `bau jarvis url`, and allow
notifications. With a free Apple ID it runs for 7 days, then install it again.

Android: the tablet gets Career Coach, which does the work with its own AI, see [COACH-APP.md](COACH-APP.md).
