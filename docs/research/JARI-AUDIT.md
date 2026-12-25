# JARI: trend-to-revenue audit (2026-12-21)

The owner asked for Jarvis Autonomous Revenue Intelligence (JARI): find demand, find an
offer that pays, make original ads, publish them, measure sales, and put effort into
what earns. This page checks the six repositories another AI suggested against Jarvis's
real code and BAU's rules. It ends with the build order.

All facts below were read on 2026-12-21 from the GitHub API and each repository's README.

## 1. The six repositories

| Repository | Stars | Licence | What it really is | Verdict |
|---|---|---|---|---|
| itallstartedwithaidea/advertising-hub | 67 | MIT | Mostly Markdown (395 KB): agent prompt files and platform notes. Meta, Amazon, Microsoft, LinkedIn and Trade Desk are "Spec Ready" (documented, not built); 7 more are "Planned". | **Read only.** Borrow the agent prompts as reference for an ad-review step later. Nothing to install. Paid ads are not on yet anyway. |
| YILS-LIN/short-video-factory | 6,518 | AGPL-3.0 | Electron desktop app (TypeScript, 9.7 MB) for batch short videos. | **Skip.** AGPL is not on BAU's licence list (MIT, Apache-2.0, BSD and the like). It is a desktop GUI, not a headless worker, and too heavy for the 8 GB laptop. BAU already has `bau clips` + chopify (MIT) for video. |
| nexscope-ai/nexscope-ecommerce-skills | 145 | **Proprietary** (no SPDX licence) | 157 skill folders that call Nexscope's paid API (`NEXSCOPE_API_KEY`, credits per call). | **Skip.** Proprietary and paid per call. The same kinds of data (trends, product search, affiliate merchants) are available through open APIs or Firecrawl, below. |
| nerin81-netizen/threads-affiliate-automation | 79 | MIT | Node app: affiliate card studio, Threads posting, plus "follow growth", AI auto-comments and Playwright browser-session posting. | **Skip the code.** Auto-follow, auto-comment and browser-session posting are engagement automation, which BAU forbids (no fake activity, official APIs only). The idea of an affiliate "card" with a built-in disclosure is worth copying in our own code. |
| thearnavrustagi/marketmenow | 139 | MIT | Python alpha (46 MB) with Postgres, uv, Remotion/Node. Reddit and TikTok run on pasted session cookies. Last push 2026-04-13. | **Read only.** Session-cookie posting breaks BAU's official-API rule. Its approval-queue design matches what BAU already has. |
| oliverames/meta-mcp-server | 74 | MIT | Meta Graph API MCP server. **Archived.** | **Skip.** Archived. If Instagram/Threads posting is wanted, add an adapter to `publishing.py` against Meta's official API directly. |

**Bottom line: none of the six should become a Jarvis dependency.** Two are worth
reading for ideas (advertising-hub prompts, the affiliate card). The parts that would
make money are already in Jarvis or are small to write.

## 2. What Jarvis already has (on main today)

| JARI step | Already in Jarvis | Gap |
|---|---|---|
| Score opportunities | `src/bau/opportunity.py` (Opportunity Miner): value, competition, fit, cost, time, risk, automation; **PAUSE with fewer than 2 pieces of evidence**; regulated topics go to legal review; KILL/IMPROVE for running ones with negative margin | Nothing feeds it real data yet |
| Trend Hunter | `departments.yaml` researcher jobs (PRODUCT:, MARKETPLACE: lines) | No trend data source; it relies on the model's guesses |
| Offer Hunter | – | **Missing**: no affiliate programs, no link storage |
| Creative Factory | `factories.yaml` (faceless_media, digital_assets…), `bau clips` + chopify, picstation (Runpod) | No "affiliate promo" factory |
| Disclosure / rules | `disclosure.py`, `regulations/consumer_protection.yaml` (affiliate links must be disclosed), the publish and monetize gates | Affiliate disclosure is not enforced per post yet |
| Distribution | `publishing.py`: TikTok and Fanvue adapters, Accept-card approvals | No YouTube/TikTok keys on the laptop (P1 audit) |
| Conversion tracking | `economics.py` ledger, PayPal sync into `economics/revenue.jsonl`, `bau money` | No click tracking; no affiliate commission import |
| Reinvest | `automaton.py` (reinvest 20%, cap $100, $0 budget now) | Works once there is revenue |

## 3. The new tools connected today, and what each can do

These are connected to **Claude Code**, not to Jarvis. Jarvis can use the same services
only with its own API key on the laptop (`bau keys set ...`). Until then, Claude can run
them for the owner by hand.

| Tool | Useful for | How Jarvis would use it |
|---|---|---|
| Firecrawl (search, scrape, Alexandria) | Trend Hunter and Offer Hunter. Alexandria has `affiliate-com` (merchant and product search across affiliate networks, link templates), `fiber-ai/tiktok/trending`, `similarweb trending_websites`, Instagram reel search, and a ready "trend-jacking content brief" skill | Firecrawl API key → a source for the planned Trend Hunter. Paid per call: needs a daily cap |
| Bitly | Click tracking for every affiliate link (one short link per creative) | Bitly API token → link per creative, clicks read back nightly |
| Supermetrics | Ad and analytics reporting once paid ads or GA4 exist | Later (Priority 6-7) |
| TikTok for Business, Canva, Shopify, Pinterest (MakeBox) | Distribution and creative | Each needs the owner's own account and sign-in first |

## 4. The real blockers (not code)

1. **No affiliate account.** Nothing pays until the owner joins at least one program
   (for example Amazon Associates, Impact, ShareASale/Awin, or a digital-product network).
   Each has its own approval and disclosure terms. This is an owner step: accounts and
   contracts are human-only in BAU.
2. **No posting account with keys.** The P1 audit found no YouTube, TikTok or Ayrshare keys.
   Organic tests need at least one channel connected through its official API.
3. **Paid ads stay off.** As the owner's brief says: organic first; a paid test only after real
   purchases, with a spending cap and the owner's Accept.

## 5. Build order (one file at a time, each its own PR with tests)

The first deliverable is a working pipeline, not a dashboard.

1. **Offer book (built 2026-12-21: `src/bau/offers.py`, `bau offers`).** Affiliate programs and products the owner has joined:
   network, merchant, commission, cookie days, link, disclosure text, allowed channels.
   Jarvis may *suggest* programs; only the owner adds an approved one (`bau offers add`,
   human at a terminal). No offer, no campaign.
2. **Trend Hunter (built 2026-12-21: `src/bau/trends.py`, `bau trends`).** Firecrawl search first
   (other sources later), the owner's daily and monthly credit caps, every signal saved with its
   source URL so the Opportunity Miner's 2-evidence rule can pass honestly.
3. **Wire into `opportunity.py`.** Trend signal + matching offer → `Opportunity` with real
   evidence → rank (built 2026-12-21: `bau offers rank`) → top 3 go to the floor as draft
   tasks for the producer (built 2026-12-21: `bau offers missions`).
4. **`affiliate_promo` factory in `factories.yaml` (built 2026-12-21).** Stages: research → hook/script (writer) →
   claim check (qa) → creative (clips/picstation) → affiliate disclosure gate → rights gate →
   owner approval → publish. Ships inactive, like every factory.
5. **Tracked links (planned module `links`; deferred by the owner 2026-12-21: Impact's reporting first).** One Bitly link per creative per channel; nightly
   click read-back into the ledger as `kind: clicks` (not revenue).
6. **Commission import (built 2026-12-21: `bau offers import`, Impact's CSV; its API reference needs a login).** Read the joined network's report (API or CSV the owner drops in)
   into `revenue.jsonl` as real rows. The automaton then counts them like PayPal income.
7. **Revenue Optimizer (built 2026-12-21 as `bau offers report`).** Rank campaigns by commission per creative, not by views; pause
   losers, make variants of winners. Propose (never place) a capped paid test once a
   campaign has real sales.

## 6. What the owner decides

- Which affiliate network(s) to join first (owner signs up; Claude can compare terms).
- Which posting channel to connect first (official API sign-in).
- Whether to give Jarvis its own Firecrawl and Bitly API keys, and a daily spend cap for
  Firecrawl calls.

**The owner's answer (2026-12-21):** Impact first (he signs up and accepts its terms), TikTok
first through the existing adapter (an unaudited TikTok app posts privately only), a separate
Firecrawl key for Jarvis at 25 credits a day within the free 1,000 a month with no paid
overage, Bitly later, paid ads off.
