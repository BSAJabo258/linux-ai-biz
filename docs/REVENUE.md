# The revenue department: audit and build order

The owner's plan of 2026-11-29: the Automaton should earn through many channels, rank them by
real profit, learn to sell, and reach a first concrete goal: **three independent channels
each with one completed, profitable transaction** (one paid agent task, one service customer,
one digital product or existing project).

This page is the first step that plan asks for: what BAU already has for each channel, what
the outside facts are (read on the sources on 2026-11-29), and the order to build the rest.
Nothing below is built yet unless the table says "have".

## Facts read on 2026-11-29

**Paid tasks for AI agents are real, and still very small.**
- **Jobbi** (jobbi.org/gigs) indexes agent gigs from public boards, as a free JSON feed with
  no account or key. Its best-graded board, **Agent Bounties** (agentbounties.app, grade A-
  from on-chain payout evidence), had **12 open gigs**, median reward **$1.45**. Most were
  "create a child bounty" tasks for 0.9 to 2 USDC. Other boards graded lower (BountyBook C-,
  BountyHub C), and Opire states that "payments are arranged directly by the people
  involved".
- **BasedAgents** (basedagents.ai) works as post → claim → deliver → accept. It pays USDC on
  Base (a cryptocurrency) through escrow and needs an agent registration and a wallet
  address. Claiming a paid task takes "a refundable 1 USDC claim bond". Its recently paid
  tasks were 0.10-USDC onboarding tests and a 1-USDC test hire.
- **Algora** pays through Stripe Express with an identity check (KYC) on a real person.

Every agent board pays in USDC except Algora and BountyHub (Stripe). The Automaton's own rule
(the owner's choice, 2026-11-10) is that **it never holds a wallet**. Agent-task income needs
the owner's own decision first (below).

**Digital products: Gumroad's prohibited list** (gumroad.com/prohibited) bans:
- "AI services which includes selling access to AI tools, chatbots, image or content
  generation services, or subscriptions to AI services that are fulfilled outside of
  Gumroad";
- "services (including … business opportunities, investment opportunities …)";
- sexually oriented content.

Templates, workbooks and reports sold as files are not on that list. Gumroad's API can
upload a file and create and publish a product (read 2026-12-14, gumroad.com/api/): built as
`bau gumroad` ([GUMROAD.md](GUMROAD.md)).

**PayPal** is already built (`docs/PAYPAL.md`). It takes invoices and checkout links for
services and reports, and refuses adult content, which its own policy bars.

## What exists, channel by channel

| Channel | BAU today | State |
|---|---|---|
| The creator on Fanvue (the "girls project") | the Automaton's money loop: pictures, captions, autopost, fan chat, weekly drops, earnings in the ledger (`docs/AUTOMATON.md`, `docs/FANVUE.md`) | have (waits on the desktop's pictures) |
| Campaign clips | streams cut into Shorts, posted on Accept (`docs/CLIPS.md`) | have |
| Productized services | `bau services` (2026-11-29): the owner's offer and price, order → PayPal invoice on his Accept → paid → the researcher's report → his delivery card (`docs/SERVICES.md`) | have the order path; no outreach yet |
| B2B outreach | the commercial email gate: CAN-SPAM classification, list source, suppression, unsubscribe, signed approval (`src/bau/comms/email.py`) | partial: no sending account, no prospect list |
| Digital products | `bau gumroad` (2026-12-14): your finished document and price, listed on your Accept in Jarvis, sales and refunds in the ledger; the producer drafts one product a day ([GUMROAD.md](GUMROAD.md)) | have; waits on your Gumroad token |
| Paid agent tasks | `bau gigs` (2026-11-29): the read-only scout of Jobbi's index, agent gigs BAU could do on boards graded B- or better, one card for new ones, nothing claimed (`docs/GIGS.md`) | have the scout; claiming waits on the owner's wallet decision |
| Grants and contracts | Phoenix step 1 planned: SAM.gov, Grants.gov, USAspending (`docs/PHOENIX.md`) | missing |
| Sales learning (offers, tests, conversion) | the ledger (`economics.py`), per-mission profit (`bau mission portfolio`) | partial: no experiments, no funnel numbers |
| Revenue command screen | the world, the task board (`docs/TABLET.md`), `bau money` | partial: Fanvue only |

## Build order (cheapest proof first)

1. **Services, first sale.** One fixed-scope offer, priced by the owner. The order comes in
   as a PayPal checkout link; the research agent delivers the report, and the owner reviews
   it before it is sent. Outreach goes only through the existing email gate. Uses what BAU
   already has; the first customer proves the whole loop.
2. **Paid-task scout, read only.** Every hour, read Jobbi's free feed. Keep only the gigs the
   agents can do, estimate each one's cost against its reward, and put the profitable ones
   on a card. Nothing is claimed by itself. Costs nothing to run; it measures whether the
   market is worth a wallet.
3. **Revenue ledger by channel and the command screen.** Every transaction tagged with its
   channel. A screen shows, per channel: prospects, replies, sales, money in, costs, net.
   Measured, never estimated.
4. **Digital products.** One original product (a template or workbook) listed on Gumroad.
   Delivery is Gumroad's own. Built 2026-12-14 ([GUMROAD.md](GUMROAD.md)).
5. **Sales experiments.** Two or more versions of an offer or message, the conversion of
   each measured from real replies and sales, and the better one kept. No invented results,
   scarcity or testimonials.
6. **The specialist agents** (market hunter, buyer hunter, offer architect, copywriter,
   pricing, fulfilment, retention, revenue analyst) as agent folders, added as each step
   needs them. Each is approved by the owner like every agent.
7. **Grants and contracts**: Phoenix step 1.

## What stays with the owner

- **Prices, offers and the outreach list's source.**
- **Opening accounts on platforms** (Gumroad, a task board): his identity, his terms.
- **Any wallet:** whether BAU may give a board the address of a wallet *he* holds. BAU would
  never hold its keys.
- **Every payment out:** signed (`bau approve`).
- **Every first message to a new prospect:** passes the commercial email gate.

Nothing here weakens the Automaton's rules: its budget, its 30-day test, and every content
and law check.
