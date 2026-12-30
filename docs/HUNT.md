# The prospect hunt: finding the first customers

The services (`docs/SERVICES.md`) were ready to sell, with your prices set and PayPal live,
but there was no one to sell to. The researcher's agent job that should have found
prospects kept failing: no network, free models too busy, step limits. The hunt does the
finding in plain code instead. It costs nothing (your private search on this computer and
ordinary page reads) and no model reads the pages, so nothing on a page can steer it.

## Who does what

| The computer | You |
|---|---|
| searches one trade in one of your cities | choose the cities and trades |
| skips directories, news and review sites, chains, sites already seen; and insurers, unions, associations, nonprofits and clinics (`.org` sites, and words like "insurance plans", "Local 98", "find a dentist", "All Locations" on the page) | keep or drop each candidate, with a reason |
| reads each business's own home page and contact page | send the message yourself |
| finds the gaps that lose customers, and saves proof of each | record what happened |
| scores each one 0-100, every part shown | |
| writes the first message from the facts, checked | |
| reminds you of follow-ups, learns which trades buy | |

## Trades

Home services (roofer, plumber, hvac, electrician, remodeling contractor and more), offices
(dentist, chiropractor, veterinarian, lawyer) and, for the hospitality network, property
management companies, short-term rental management companies, commercial cleaning, laundry
services and boutique hotels. Only businesses with their own public site: individual Airbnb
hosts are private people and are never hunted. `bau hunt setup --trade NAME` with a name not
on the list prints the whole list.

## The gaps it looks for

| Gap | Offer that fixes it |
|---|---|
| no form, form service or quote/estimate button | Lead Recovery Audit |
| a form that does not say when anyone will answer | Lead Recovery Audit |
| site not updated in 3 years or more | Lead Recovery Audit |
| no online booking | Receptionist Knowledge Pack |
| no chat or text option | Receptionist Knowledge Pack |
| no FAQ | Receptionist Knowledge Pack |

A page that denies it ("we are not a national franchise") stays in: that is a local business.
Words like "association" or "union" count only in the site's own title, so a dentist who is
a member of a dental association, or a roofer in Union Lake, is not left out.

The business's name is the words that spell its web address ("D Land Group" for
dlandgroup.com), found in the title, on the logo or on the page; an icon's label is never
taken for the name.

A site is queued only with a missing form or at least two gaps. Each gap's proof says which
pages were read and what was not found, with the time and a fingerprint of the pages.
No email address or phone number is ever kept.

## The score (0-100)

- **value** (up to 30): what one customer is worth to the trade, 10 points per tenfold from $50
- **evidence** (up to 30): the gaps found, by weight
- **fit** (up to 15): 10 when two or more gaps point at the same offer (5 for one), +5 when you priced that offer
- **reach** (up to 10): 10 when the business has its own contact page to write through
- **history** (up to 15): 15 x (wins + 1) / (contacted + 2) for that trade, so trades that buy rise

## Every day

```bash
bau hunt setup --city "Austin, TX" --trade roofer --trade plumber --trade hvac   # once
bau hunt setup --auto on        # hunt every 6 hours by itself (off: --auto off)
bau hunt run                    # or hunt once now
bau hunt today                  # what to judge, send and follow up
bau hunt list                   # new candidates, best first, with proof and score
bau hunt keep hc_1a2b3c4d       # yes: it goes on your prospect list
bau hunt drop hc_1a2b3c4d --why "national chain"
bau hunt pitch pr_1a2b3c4d      # the first message (add --ai to let the boss model try)
bau prospects set pr_1a2b3c4d contacted   # after you sent it: the follow-up date is set
bau hunt learn                  # what wins: by trade, offer and gap
```

`bau hunt pitch --ai` uses the boss model's message only if it passes every check: it names
the business, 40 to 160 words, no email address or phone number, no promises (no
guarantees, percentages or ROI), and no number that is not in the facts. Otherwise you get
the template, with the reasons. Messages end with `[your name]`: put your name there.

After you mark a prospect contacted, `bau hunt today` shows a follow-up 3 days later and a
last note 5 days after that; a reply, a win or a loss ends them.

## Rules that stay

- You send every message. BAU contacts no one.
- No email addresses or phone numbers are collected (harvested lists are what the email
  gate refuses).
- Your price only; the message states it as you set it.
- HOLD and the laptop station stop the automatic hunt.
