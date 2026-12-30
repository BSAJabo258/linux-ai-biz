# Is the money machine running?

One command tests every link from your creator to money on Fanvue, live, in the order the
money flows. It only looks; it changes nothing.

```bash
bau money
```

It starts with **every money channel** (your ask, 2026-12-14: "all sections firing"), one
line each: how many of its links are ready, the money really received from it (the ledger's
own rows, nothing estimated) and the next fix. Then the Fanvue links one by one.

Each line is ✓ ready or ✗ not yet, with the exact fix under it. The last lines say what has
really happened (pictures waiting for your Accept, queued, posted, dollars received) and where
to start.

## Every channel

| Channel | Its links | Money shown |
|---|---|---|
| Services (lead recovery, receptionist, reputation, QuickStart) | your prices (`bau services offer OFFER --price ...`), PayPal's keys for the mode in use, PayPal answering (`bau paypal check`), PayPal live (`bau paypal test`, then `bau paypal mode live`), the researcher and producer agents approved (`bau agents approve researcher`), the autopilot on; it also counts your prospects (`bau prospects list`) | PayPal payments in the ledger |
| Digital products (Gumroad) | Gumroad's access token, Gumroad answering (`bau gumroad check`), a product listed (`bau gumroad add`, then Accept its card in Jarvis), the producer agent approved | Gumroad sales in the ledger, less its fees ([GUMROAD.md](GUMROAD.md)) |
| Fanvue (the creator) | the links below; it says when it waits on a graphics card for pictures | Fanvue earnings in the ledger |
| Campaign clips (YouTube Shorts) | a campaign you joined (`bau clips campaign`), YouTube's keys, YouTube connected (`bau youtube login`), the autopilot on | not tracked: the campaign pays on its own site |
| Paid-task scout | the index read (`bau gigs scan`); claiming waits on your wallet decision ([GIGS.md](GIGS.md)) | not tracked |

Channels not built yet are named on the last line, never shown as running: outreach from BAU
itself (you contact prospects yourself, [REVENUE.md](REVENUE.md)).

## The Fanvue links, in order

| Link | Ready when | Fix |
|---|---|---|
| Creator profile | her profile file exists | `bau creator init`, then fill in her details ([VIRTUAL-CREATOR.md](VIRTUAL-CREATOR.md)) |
| Boss model | an approved model writes the captions and runs the agents | `bau team set --boss MODEL` after its benchmark ([TEAM.md](TEAM.md)) |
| Pictures | ComfyUI answers on this computer right now | `sudo systemctl start bau-pictures.service`, or the "Set up pictures" card in Jarvis |
| Fanvue app keys | the app's keys are on this computer | the "Make your Fanvue app" card in Jarvis ([FANVUE.md](FANVUE.md)) |
| Fanvue connected | you signed in and pressed Allow | `bau fanvue login` |
| Prices | your prices are in her profile | the "Set your Fanvue prices" card in Jarvis |
| Autopilot | its timer is on and you have not paused it | the "Let Jarvis work on his own" card, or `bau autopilot resume` |
| Autopost | you switched it on | `bau fanvue autopost on --audience subscribers --per-day 1` |
| No HOLD | nothing is on hold | find out why first, then `bau governor release` |

When every link is ready, the autopilot draws a picture, the boss model writes its caption,
the checks run (age, AI label, no minors), and the post waits on a card for your Accept; with
autopost on it posts by itself, up to your number a day. Earnings come back into the ledger.

## In the operations world

The world's **System status** panel shows the same score, for example "Money machine: 4 of 9
links ready. Next: Fanvue connected". The characters only move when real work happens, so a
still world with links missing means the money machine is waiting on you, not that it is
broken.

Not yet run on your desktop.

Once a link has worked, the watch keeps an eye on it: if it stops, a card pops up in Jarvis with the fix (`docs/WATCH.md`).
