# Digital products on Gumroad

Your ask (2026-12-14): "build the digital products channel next". You sell finished documents
(checklists, templates, workbooks) on your own Gumroad account. BAU lists a product you
added, at your price, only when you press Accept, and puts each sale into the ledger once.
Gumroad delivers the file to the buyer and handles sales tax as the merchant of record.

## What Gumroad allows (read 2026-12-14)

Gumroad's prohibited list (gumroad.com/prohibited, revised September 16, 2026) bars, among
56 items:

- AI services: selling access to AI tools, chatbots or generation services;
- mailing lists and bulk marketing tools;
- consulting firms and services (business opportunities, "get rich quick" and the like);
- deceptive marketing;
- sexually oriented content.

So BAU's services (lead recovery, receptionist, reputation, QuickStart) are paid through PayPal
([SERVICES.md](SERVICES.md)), never here, and the creator's content stays on Fanvue.
`bau gumroad add` refuses a name or description that matches those items, and it also refuses
pictures, video and anything from the creator's media folder. Documents only.

Fees (gumroad.com/pricing): Gumroad keeps 10% + $0.50 of a sale made through your own link,
and 30% of a sale made through its Discover marketplace. There is no monthly charge.

## Set it up once

1. Make an account on gumroad.com yourself (your identity, your terms). Confirm your email
   and add a payout method, or Gumroad keeps new products as drafts.
2. Go to gumroad.com/settings/advanced, fill in the application form (any name; a redirect
   address is not used by BAU), then press **Generate access token** on the application
   page.
3. Put the token on this computer:

```bash
sudo bau keys set GUMROAD_ACCESS_TOKEN
bau gumroad check
```

`check` asks Gumroad for your account and your sales. It says connected only when both
answer.

## Sell a product

The producer agent drafts one product a day in her workstation (a checklist, template or
workbook for local service businesses). Read it, finish it, and save it as a PDF or
document. Then:

```bash
bau gumroad add "Missed-call follow-up scripts" --file ~/products/followup.pdf \
  --price 19 --description "Ten call-back and text scripts for missed inquiries."
```

A card pops up in Jarvis showing the name, price, description, file and fees:

- **Accept**: the file is uploaded and the product is listed on your Gumroad (anyone with the
  link can buy it). If Gumroad keeps it as a draft (no payout method, email not confirmed),
  the card says why and comes back; fix that on Gumroad and Accept again. It is published,
  never made twice.
- **Not now**: the card is asked again later.

```bash
bau gumroad products    # every product and where it is (ready, draft, listed)
bau gumroad status      # connected, how many listed
```

## Sales into the ledger

At most once an hour (when you ask Jarvis about money, and on the automaton's checks), BAU
reads Gumroad's sales from the last 30 days. You can also run it now:

```bash
bau gumroad sync
```

Each paid sale in US dollars goes in once, with Gumroad's fee and the payment processor's fee.
A refund, or a chargeback you lost, goes in once as it appears. A sale in another currency is
left for you to read on Gumroad; the sync says how many. `bau money` shows the channel with
the money received.

Not said on Gumroad's pages, so BAU does not guess: whether a fully refunded sale stays in the
sales list, and the lowest price allowed.

## The rules

- Only you add a product and set its price. Jarvis and the agents cannot.
- A product goes up only on your click on its card. The card cannot be accepted by voice.
- BAU never says a product will earn anything, and refuses descriptions that promise money.
- The token lives only in `/etc/bau/platforms.env`, never in the repo.

Facts with dates: the module docstring of `src/bau/gumroad.py` and
`examples/platform-gumroad.yaml` (load it with `bau platform add examples/platform-gumroad.yaml`).
