# Affiliate offers and the trend hunter

Your decision of 2026-12-21: Impact first, TikTok first, a separate Firecrawl key for Jarvis
capped at 25 credits a day, Bitly later, paid ads off. This page covers the first two steps of
that plan (`docs/research/JARI-AUDIT.md`, section 5): the offer list and the trend hunter, and
how they rank together.

What is **not** built yet: the affiliate promo factory (making the posts), tracked links,
importing Impact's commission report, and sending the top offers to the floor as missions.
Nothing on this page posts, spends money or joins a program.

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

## TikTok, for later steps

An unaudited TikTok app posts privately only (`src/bau/tiktok.py`). Public automatic posting
needs TikTok's audit of the app first.
