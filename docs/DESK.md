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
