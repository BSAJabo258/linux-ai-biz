# Affiliate offers and the trend hunter

Your decision of 2026-12-21: Impact first, TikTok first, a separate Firecrawl key for Jarvis
capped at 25 credits a day, Bitly later, paid ads off. This page covers that plan
(`docs/research/JARI-AUDIT.md`, section 5) from finding trends to counting commissions.

Nothing on this page posts, spends money or joins a program. Tracked short links (Bitly)
are not built: your choice was to use Impact's own reporting first.

## 1. Give Jarvis his Firecrawl key

1. In your Firecrawl account, make a new API key just for Jarvis. Leave paid overage and
   auto-reload off there: that is the real money limit.
2. On the laptop:

   ```bash
   sudo bau keys set FIRECRAWL_API_KEY
   ```

3. Set what Jarvis may spend (you, at a terminal; there is no default, so nothing is sent
   until you do this):

   ```bash
   bau trends cap --daily 25 --monthly 1000
   ```

## 2. Look for trends

```bash
bau trends find "best usb microphone for podcasts 2026"
bau trends status
```

Each search costs about 2 credits per 10 results (`--limit`, at most 20). Before sending,
BAU works out the cost; a search that would pass today's or this month's cap is **not sent**
and says so. After it, the credits Firecrawl reports are counted. New results (title, short
description, link) are saved in `BAU_HOME/trends/signals.jsonl`. They are other people's
words: they are kept as evidence and never handed to a model from here.

## 3. Add an offer you joined

Sign up for Impact, apply to a brand's program and wait for its approval, then copy your
affiliate link from Impact. Only you add an offer, at a terminal, because joining a program
is your contract:

```bash
bau offers add acme-mic --network Impact --merchant "Acme Audio" \
  --product "USB microphone" --commission "8%" --cookie-days 30 \
  --link "https://..." \
  --disclosure "#ad - I earn a commission if you buy through my link" \
  --channel tiktok --keyword "usb microphone" --keyword "podcast mic"
```

- The disclosure must plainly say ad, affiliate, commission, sponsored or paid partnership
  (the FTC's Endorsement Guides, `us-ftc-endorsement-guides`); "link in bio" is refused.
- Keywords are how trend results are matched to the offer.
- Health, money, kids and other regulated areas are kept but marked
  `legal_review_required`.
- `bau offers list` shows them; `bau offers remove acme-mic` takes one off.

## 4. Rank them

```bash
bau offers rank
```

Each offer goes through the Opportunity Miner with the saved trend results that mention its
keywords as evidence. With fewer than two results it stays PAUSE. The other inputs are fixed
and written in the code (`offers.rank`): one value point per two matching results (at most
5), $0 start-up cost, capability fit 3, automation 2 (every post waits for you), risk 4 in a
regulated area, else 2. It is a ranking of evidence, not a promise of sales.

## 5. Send the best offers to the floor

```bash
bau offers missions
```

You run this. The top three offers that are not PAUSE (enough evidence) and not marked for
legal review become a draft task for the producer: a hook, a script under 45 seconds,
on-screen text and a caption whose first line is the offer's disclosure, word for word, with
facts only from the merchant's page and the saved sources. The same offer is not sent again
for a week. Drafts only: you post.

The full recipe is the `affiliate_promo` factory (`bau factory list`): research, script,
claim check, your checklist (disclosure first, no invented results or testimonials, sfw),
production, the publish and rights gates, your approval, then publishing. Like every
factory it ships switched off.

## 6. Bring in what Impact paid

In Impact, open Reports, then the action listing report, press Download and choose CSV.
Then:

```bash
bau offers import ~/Downloads/actions.csv
```

- An action counts as money once, after its **Lock Date** (Impact: the date it "locks and
  subsequently becomes payable"), as the ledger's `affiliate` channel.
- Pending actions are listed, not counted. Import again later and they count once locked.
- An action already counted that Impact later reverses goes back out as a refund row.
- A file without Impact's columns (Action ID, Campaign, Lock Date, Action Earning) is
  refused; rows it cannot read are listed by line number.
- Actions are matched to your offers by the merchant's name in the Campaign column.

`bau money` shows this channel and the money it really brought in.

## 7. See what pays

```bash
bau offers report
```

Each offer by commissions counted, pending and reversed, best first, with what to do next:
an earning offer is worth more variants of its best post, and a small capped paid test may
be proposed to you. BAU never places an ad: paid ads stay off until you decide otherwise.

## 8. Let it run every day (optional)

```bash
bau offers auto on      # you, at a terminal; `bau offers auto off` stops it
bau offers auto         # the switch and what the last run did
```

While the switch is on, the autopilot works once a day:

1. Up to 6 searches on your offers' and your own products' (`docs/MERCHANT.md`) keywords (about 12 credits), taking turns between offers
   and keywords from day to day. Your caps still apply: the first search that would pass a
   cap is not sent, and the run stops there with the reason kept.
2. Then the same step as `bau offers missions`: the best-ranked offers go to the producer as
   draft tasks, each offer at most once in 7 days.

It makes drafts only. It never posts, spends, or joins a program. It waits while BAU is on
HOLD, on the operations-station laptop, and until the producer is approved (the last run
says so). Offers marked for legal review are not searched or sent.

## TikTok, for later steps

An unaudited TikTok app posts privately only (`src/bau/tiktok.py`). Public automatic posting
needs TikTok's audit of the app first.
