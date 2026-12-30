# BAU as its own merchant

Your direction (2026-12-21): BAUBSA sells its own products first, and affiliate offers
(`docs/TRENDS.md`) add income on top. TikTok is one shop window, not the whole business.
Paid ads stay off.

There are two inventories:

| | Ours | Partners |
|---|---|---|
| What | beats, kits, MIDI, designs, templates you made | products of brands you joined on Impact |
| Who fulfils | you, through your Gumroad (`docs/GUMROAD.md`) | the brand |
| Price | yours | the brand's; you earn a commission |
| Command | `bau merchant` | `bau offers` |

## 1. Show BAU what you own

```bash
bau merchant scan ~/Music/Beats        # you, at a terminal; any folder of your work
bau merchant assets                     # what it found, by kind
```

The scan only reads. It lists audio, MIDI, project files, images and documents, and skips
hidden folders. Nothing is uploaded, moved or changed. The creator's media is never inventory.

## 2. Make a product line

```bash
bau merchant add producer-vault --name "BAU Producer Vault" --line music --price 19 \
  --keyword "drum kit" --keyword "sample pack" \
  --source ~/Music/Beats --kind audio --kind midi
bau merchant products
```

The keywords are what buyers search for. The daily trend hunt searches them too. Leave
`--price` out while you are undecided.

## 3. Package it

```bash
bau merchant package producer-vault --own-work --sampler 5 --license ~/licence.txt
```

This makes two zips in BAU's merchant folder: the full product, and a free sampler with 5
files of each kind. `--own-work` is your word that every file is your own original work.
Someone else's samples or art are not ours to sell, so without it nothing is packaged. If
a file changed since the scan, scan again first.

The command prints the next step, `bau gumroad add` with the zip. The product goes up only
when you press Accept in Jarvis. Give the free sampler away (for example as a $0 product)
to bring buyers to the paid one.

## 4. The daily opportunity board

```bash
bau merchant board
```

The board puts the last 7 days of trend results beside each of your products and each
offer:
- **ours**: how many results match, and what a sale nets you after Gumroad's 10% + $0.50;
- **partners**: how many results match, and the commission. What it earns per 1,000 views
  stays "unknown" until clicks and sales are measured. BAU does not guess it;
- **demand we do not serve yet**: results that match nothing. These are ideas for the next
  product.

Once a day the autopilot writes the board and gives it to the producer (Nova) as a draft
job: up to three pairings of real demand with something we own or promote, a short video
idea for each, and one product idea for the unserved demand. These are drafts only. Listing,
prices and posting stay yours. It waits while BAU is on HOLD, on the operations-station
laptop, and while there is no product or offer yet.
