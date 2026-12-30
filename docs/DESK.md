# The department desk

Every department of the business has a desk: one answer that says what the department is
for, what BAU does by itself, what only you do, where its work stands right now and the next
step. Jarvis reads it (his `desk` tool), and so does every worker on the floor (`data.desk`),
so they all work from the same picture. You can read it too:

```bash
bau desk              # every department
bau desk clips        # one department
bau desk products --json
```

The departments:

| Desk | What it shows |
|---|---|
| sales | the prospect hunt: your cities and trades, leads to review, the best five, messages and follow-ups due |
| services | the four packages and their prices, orders by status (never a customer's email) |
| affiliate | each offer with its link, score and evidence, when it last went to the producer, your Firecrawl credits, commissions counted |
| clips | each campaign, how many footage files are in its folder, its clips by status, clips waiting for you |
| products | every product on your Gumroad account with its sales (also ones you made on Gumroad's own site), product lines, guides |
| platforms | Gumroad, PayPal, YouTube, TikTok and Fanvue: connected or not, and why |
| floor | each worker's health, approval and open work |

## What it reads

Only reads. BAU's own records on this computer, and for connected accounts the sites' own
read answers: Gumroad's product list and TikTok's creator details, each asked at most once
every 15 minutes (kept in `/var/lib/bau/desk/live.json`). Nothing is posted, sent, bought or
changed. YouTube says only connected or not: BAU asks YouTube for uploads only, and that does
not cover reading the channel's numbers.

## After an update

The four workers' folders changed (each got `data.desk`), so each asks to be approved again:
press Accept on the four "New worker for your company" cards in Jarvis. Until you do, that
worker waits.

## BAU Team on the tablet and the iPhone

Your AI assistants are an app of their own, full screen: Jarvis and the four workers, each drawn
as her own character from the world (her name, her health and what she is on), alive on the
screen and working while she writes. Tap one and she does her own work with the device's own AI:

| Who | Her work |
|---|---|
| Jarvis | plans your business day |
| the researcher | writes the first message to each lead (from the gaps the hunt found on their own site, your package and its price) |
| the producer | writes a video for each affiliate offer (your disclosure is the caption's required first line, the link added at the end) and five hook lines for a clip campaign, each turned into a caption with the campaign's own caption, its hashtags and #ad |
| the marketer | writes three posts for each Gumroad product, with its link |
| finance | writes your money report from the real numbers |

You can also ask any of them a question. A warning shows when a text says something risky
(guaranteed, risk-free, get rich, words about young people). Nothing is sent from a device: you
copy each text and send it yourself.

- **Tablet: the BAU Team icon** (it comes with Career Coach and shares its AI model, offline).
  Plug the tablet in: while Jarvis runs he copies a fresh business file to it by himself, at most
  once an hour (or run `bau tablet desk` now). In BAU Team tap Setup, then Pick the business file
  (`bau-desk.json` in Download) and, the first time, Pick the model file.
- **iPhone: the Jarvis app opens on the team.** It reads the business from the laptop's Jarvis
  (`/api/desk`, the same address and key as before) and writes with the model keys in Settings.
  Talk, Workstation, My laptop and Settings are in the menu at the top right.
