# Selling services: the first customer

The first revenue channel after her Fanvue: research reports sold as a fixed-price service.
The plan behind it is in `docs/REVENUE.md`.

## The offers

Four packages, each a one-time job the researcher delivers from public pages through the same
order path below. The first three are the launch list (your plan, 2026-12-14); monthly service
for them is not built yet.

| Offer | What the customer receives |
|---|---|
| `lead_recovery`: **Lead Recovery Audit** | every public way to reach the business with its link; the gaps where an inquiry or estimate can go unanswered; a follow-up plan with ready templates the business sends itself; the consent and opt-out rules for email, texts and calls, with official sources; next actions |
| `receptionist`: **Receptionist Knowledge Pack** | the questions customers ask most (from the business's own pages and public reviews); an answer to each from its published information, marked where the business must confirm; lead qualification questions and routing; a knowledge base it can load into its own website chat or answering service; next actions |
| `reputation`: **Reputation Report and Response Drafts** | its public reviews summarised by theme, with links; a drafted reply to each unanswered recent review, which the business posts from its own verified profile (Google lets only a verified profile owner reply); competitors' standing; a review-request plan inside each site's rules (no paid, rewarded or filtered reviews); next actions |
| `quickstart`: **Business Intelligence QuickStart** | competitor research; five qualified business opportunities, each with its source; business contact research from permitted public sources only; an opportunity report; recommended next actions |

The price is yours only. Set each once, at a terminal:

```bash
bau services offer lead_recovery --price 750
bau services offer receptionist --price 500
bau services offer reputation --price 300
bau services offer quickstart --price 149
```

(You chose $149 for the QuickStart; the other three numbers are only examples.
`bau services list` shows every offer and its price.)

## Finding customers: the prospect list

The researcher's standing job (every 12 hours, once you approve her) finds five local service
businesses whose own public pages or reviews show a problem one of the first three offers
solves, one line each:

```
PROSPECT: business name | https://page-that-shows-it | lead_recovery | the problem
```

Read her report (its card in Jarvis), then bring the lines into your list:

```bash
bau prospects import            # her newest finished report; or: bau prospects import TASK_ID
bau prospects list              # every prospect and the count by status
bau prospects add "Acme Roofing" --url https://acme.example/contact --offer lead_recovery --problem "estimate form gives no reply time"
bau prospects set pr_1a2b3c4d contacted --note "called the office"
```

Only you write the list. It keeps the business and its public page, never an email address or
phone number: addresses collected by software are a harvested list, which the commercial
email gate refuses. You contact each prospect yourself. When one buys, record the order
(below); `bau money` shows how many prospects you have, contacted and won.

The hunt finds candidates by itself, with proof and a score, and writes the first message:
see `docs/HUNT.md` (`bau hunt today`).

The producer drafts an offer page for one of the services every 8 hours, taking turns, with
an outreach message you can use.

## One order, start to finish

1. **A customer says yes** (by email, by phone, anywhere). Record the order:
   ```
   bau services order quickstart buyer@theircompany.com --about "Family bakery in Austin, wants to know which cafes and offices to sell to"
   ```
2. **Jarvis shows a card: New order.** Accept sends the PayPal invoice once; PayPal emails
   the customer a pay link. Not now cancels the order. Nothing is sent before your click.
3. **The customer pays.** Every autopilot run (every 30 minutes) asks PayPal. Once the
   invoice is paid, the researcher gets the job in her workstation inbox. You can watch her
   work on the World, the Workstation and the task board, on the tablet too.
4. **Her report comes back on a card: Report ready.** It shows the report and says whether
   every fact was checked against what her tools found. Read it.
   - **Accept:** the order is marked delivered. Send the file shown on the card to the
     customer. BAU has no sending account yet, so you send it from your own email. A long
     report shows only its start on the card; the file has all of it.
   - **Not now:** it stays open until you are happy with it.

If her work fails, she tries once more by herself. If that fails too, a card says **A paid
order stopped** and why. Accept gives it to her again; Not now asks again later.

The money reaches the books through PayPal's payment sync, once (`docs/PAYPAL.md`).

## Rules that stay

- **Your price only.** No one else sets or changes it.
- **Public, permitted sources only.** Every fact names its source. No personal data beyond
  business contact details a company publishes itself.
- **No promises of results.** The report says what was found, not what the customer will
  earn.
- **No adult content.** PayPal's own policy bars it (`docs/PAYPAL.md`); her Fanvue stays on
  Fanvue.
- **The researcher must be approved first.** If she isn't, the paid order waits and
  `bau services list` says why.
- **HOLD, or the laptop as the desktop's station, stops it.**

## Not built yet

- Writing to prospects from BAU. The commercial email gate exists
  (`src/bau/comms/email.py`), but there is no sending account: you contact them yourself.
- Monthly service for the first three offers (follow-up sequences run for the customer, a
  chat assistant on their site, review monitoring): each needs tools BAU does not have yet,
  and texts or calls to their customers need consent.
- A PDF and spreadsheet version of the report (it is a text report for now).

They come next, in the order in `docs/REVENUE.md`.
