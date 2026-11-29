# Selling services: the first customer

The first revenue channel after her Fanvue: research reports sold as a fixed-price service.
The plan behind it is in `docs/REVENUE.md`.

## The offer

**Business Intelligence QuickStart**. The customer receives:
- competitor research;
- five qualified business opportunities, each with its source;
- business contact research from permitted public sources only;
- an opportunity report;
- recommended next actions.

You set the price (you chose $149):

```
bau services offer quickstart --price 149
```

`bau services list` shows the offer, its price and every order.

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
     customer. BAU has no sending account yet, so you send it from your own email.
   - **Not now:** it stays open until you are happy with it.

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

- Finding customers and writing to them. The commercial email gate exists
  (`src/bau/comms/email.py`), but there is no sending account or prospect list yet.
- A PDF and spreadsheet version of the report (it is a text report for now).
- Other offers.

They come next, in the order in `docs/REVENUE.md`.
