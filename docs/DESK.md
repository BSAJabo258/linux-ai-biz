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

## On the tablet and the iPhone

The desk also runs the business from your devices, and their own AI writes the texts. Neither
device sends or posts anything: you copy each text and send it yourself.

- **Tablet (Career Coach, its own AI on the tablet, offline):** plug the tablet in. While
  Jarvis runs he copies a fresh desk to the tablet by himself, at most once an hour (or run
  `bau tablet desk` now). In Career Coach press Setup, then Pick the business file, and choose
  `bau-desk.json` in Download. Then open the Business tab.
- **iPhone (Jarvis app, the Business tab):** it reads the desk from the laptop's Jarvis
  (`/api/desk`, the same address and key as the Workstation tab). It writes with the model
  keys you put in Settings.

On both: the day's plan, the first message to each lead (from the gaps the hunt found on
their own site, your package and its price), a video script for each affiliate offer with
your disclosure as the caption's required first line and the link added at the end, five
hook lines for a clip campaign each turned into a caption with the campaign's own caption,
its hashtags and #ad, and three posts for each Gumroad product with its link. A warning
shows when a text says something risky (guaranteed, risk-free, get rich, words about young
people), so you read it before sending.
