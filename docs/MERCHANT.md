# BAU as its own merchant

Your direction (2026-12-21): BAUBSA is a merchant. Find what people are buying first, then
decide whether to promote it, resell it, partner with a supplier, or make our own version.
Music is out of this work. Christmas first, then New Year, then year-round. Paid ads stay
off. BAU never buys stock, never commits to a supplier and never publishes by itself.

There are two inventories:

| | Ours | Partners |
|---|---|---|
| What | designs, printables, templates, guides you made | products of brands you joined on Impact |
| Who fulfils | you, through your Gumroad (`docs/GUMROAD.md`) | the brand |
| Price | yours | the brand's; you earn a commission |
| Command | `bau merchant` | `bau offers` |

## 1. Show BAU what you own

```bash
bau merchant scan ~/Pictures/geometry   # you, at a terminal; any folder of your work
bau merchant assets                     # what it found, by kind
```

The scan only reads. It lists audio, MIDI, project files, images and documents, and skips
hidden folders. Nothing is uploaded, moved or changed. The creator's media is never inventory.

## 2. Make a product line

```bash
bau merchant add geometry-printables --name "Sacred Geometry Printables" --line printable \
  --price 12 --keyword "printable wall art" --keyword "sacred geometry" \
  --source ~/Pictures/geometry --kind image
bau merchant products
```

The keywords are what buyers search for. The daily trend hunt searches them too. Leave
`--price` out while you are undecided.

## 3. Package it

```bash
bau merchant package geometry-printables --own-work --sampler 5 --license ~/licence.txt
```

This makes two zips in BAU's merchant folder: the full product, and a free sampler with 5
files of each kind. `--own-work` is your word that every file is your own original work.
Someone else's art is not ours to sell, so without it nothing is packaged. If
a file changed since the scan, scan again first.

The command prints the next step, `bau gumroad add` with the zip. The product goes up only
when you press Accept in Jarvis. Give the free sampler away (for example as a $0 product)
to bring buyers to the paid one.

## 4. Find what people are buying

```bash
bau merchant discover --searches 2     # one research cycle now (2 Firecrawl credits a search)
bau merchant opps                      # every opportunity, best score first
bau merchant brief                     # today's merchant brief
```

Each day, while `bau offers auto` is on, the autopilot runs one cycle of up to 5 searches
(about 10 credits). With the offer searches (about 12) that stays under your 25 a day. Each
search asks one place about one category: Amazon best sellers, eBay sold listings, Reddit,
Etsy, Walmart, then the open web. Each category takes a different place the next day, and
no search repeats within a week. The categories follow the season: Christmas until the
25th, New Year from December 20 to January 20, and year-round always.

Every result is kept with its link and a label for what it proves:

| Label | Where | What it is |
|---|---|---|
| sold | eBay sold listings | a real sale |
| sales_rank | Amazon Best Sellers, Movers & Shakers | it is selling |
| listing | Amazon, Walmart, Etsy, eBay, Target, TikTok Shop | for sale, not proof it sells |
| feedback | Reddit, reviews | people talking about it |
| attention | TikTok, YouTube, Instagram, Pinterest | views |
| interest | Google Trends, Pinterest Trends, TikTok Creative Center | searches |

Views, searches and listings are never called sales.

## 5. Opportunities and their scores

Nova reads the brief each day and proposes opportunities. Only links from BAU's own research
count as evidence. A link she or anyone else made up is dropped. A price is kept only when
a fetched page shows it.

You can add one yourself (its links must be in the research results):

```bash
bau merchant opp-add wrap-kit --name "Gift wrap kit" --category "gift wrapping supplies" \
  --method affiliate --fulfilment affiliate --evidence LINK --evidence LINK
```

Each one is scored on your weights: buying demand 25, sales evidence 20, profit 20,
fulfilment 15, competition 10, fit 10. Unknown parts score low and say so.

| State | Meaning |
|---|---|
| DISCOVERED | no evidence yet |
| NEEDS_EVIDENCE | fewer than two independent sources |
| QUALIFIED | two sources, but the profit is unknown, the score is under 60, or legal review comes first |
| OWNER_REVIEW | worth your decision |
| APPROVED, ACTIVE, PAUSED, REJECTED | only you set these |

It is rejected straight away if it is music, looks counterfeit or unauthorized, or loses
money. Anything for children, health, money and the like is marked for legal review.
Christmas items sent by mail score zero on fulfilment after December 18.

Give the numbers and decide:

```bash
bau merchant opp wrap-kit --price 25 --cost 8 --shipping 0 --fees 2.5 --refund-pct 4 \
  --competition low
bau merchant opp wrap-kit --commission-pct 8        # for an affiliate offer
bau merchant opp wrap-kit --state APPROVED          # or ACTIVE, PAUSED, REJECTED
```

Profit is price minus cost, shipping, fees, fulfilment, the refund allowance and advertising
for resale; the commission after refunds for an affiliate offer, kept apart from resale
money; Gumroad's 10% + $0.50 for our own products. Nothing with fewer than two sources or an
open risk can be approved.

## 6. The daily merchant brief

Ten sections, every number from a saved record: new opportunities, emerging demand by
category, verified sales evidence, best known margins, fast fulfilment (digital, local
pickup, affiliate), affiliate offers worth applying for, supplier and resale
opportunities, what we can make from our own assets, risks and rejected, and the next
three actions. The autopilot gives it to Nova each morning with the research results,
which she reads as data, not instructions. Her proposals come back the next day.
