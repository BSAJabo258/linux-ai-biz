# Jarvis capability and revenue acquisition audit

The owner's plan (2026-12-22): stop treating Jarvis as a project that needs another round
of features. Treat it as an operating system that acquires workers, tools and revenue
workflows that already exist. Inventory what Jarvis does, find at least 50 relevant
repositories, map each to a department, pick the quickest three money workflows, cost
them and give an integration order.

How this was done, on 2026-12-22:
- **Search by capability, not project name.** 35 searches of GitHub's repository API, one
  per operational function (lead discovery, social listening, competitor price monitoring,
  video repurposing, social scheduling, CRM, invoicing, voice receptionist, attribution and
  so on). Each was filtered to more than 300 stars, not archived and pushed since
  2026-03-01. Then about 60 well-known projects were checked directly, plus a search for
  each project the plan named.
- **Every licence read in its LICENSE file**, not GitHub's label. 22 projects showed
  "NOASSERTION"; most turned out to be open core (MIT or AGPL with a commercial
  `ee/` folder). A few are source-available and out under the owner's rule.
- **Jarvis's own state read on the real BAU home** (`bau money`, the workstation's task
  record), not from docs.
- Stars and last push are in each toolbox entry, fetched live.

Nothing was installed. Every tool below is a **claim** until Repo Scout inspects it
(`bau toolbox check NAME`) and the owner approves it in the Upgrade Center.

## The two findings that matter most

### 1. Jarvis is not short of capabilities. Every money channel is built, and none has earned

`bau money` on 2026-12-22:

| Channel | Built | Received | What stops it |
|---|---|---|---|
| Services (lead recovery, receptionist, reputation, QuickStart) | 7 of 7 ready | $0.00 | **0 prospects**: the researcher has never delivered a prospect report (finding 2) |
| Campaign clips (Whop, YouTube Shorts) | 1 of 4 ready | not in ledger | join a campaign; `bau youtube login` |
| Digital products (Gumroad) | 1 of 4 ready | $0.00 | a Gumroad application and its token |
| Affiliate offers (Impact) | 3 of 4 ready | $0.00 | join one Impact program; `bau offers add` |
| Fanvue (the creator) | 10 of 11 ready | $0.00 | the face setup on a computer with a graphics card |
| Paid-task scout | 1 of 1 | scout only | the owner's wallet decision |

Adding more repositories now would add more unused capability. The next dollar comes from
the steps in the right-hand column. Most are the owner's, a few minutes each.

### 2. The departments were failing, not idle. Fixed in this change

The workstation's counters showed **444 failed tasks against 74 done**. On 2026-12-22
alone: 14 failed, 2 done. **The researcher had 0 finished tasks**: of her 38 in the record,
29 failed, 6 were filed and 3 waited for review. So no prospect ever reached
`bau prospects`. Causes of the 108 failures still in the record, counted:

| Count | Cause |
|---|---|
| 59 | `Temporary failure in name resolution` (DNS down for hours) |
| 17 | the hosted model busy (Z.ai, HTTP 429) |
| 11 | the agent ended NEEDS_OWNER |
| 8 | no approved model (2026-12-02, since fixed) |
| 4 | HOLD after the automaton died (no income) |
| 4 | a reply timed out |
| 5 | other (loop, step limit, a bad reply, a dropped connection) |

**The root cause was in code, not the network.** The team's boss is `glm-4.7-flash-zai`
(hosted). `workstation._boss` used Jarvis's chain, with the local model behind it, only
when its first model *was* the boss. Otherwise it called the boss alone, with no backup.

- Offline, `pick_model` rightly returned the local model, which was running on 127.0.0.1:8080.
- `_boss` threw it away and called Z.ai anyway, so every task failed.

**This change:** offline, a shift gets the local model. Online, the boss answers first and
Jarvis's chain, with the local model last, backs it up. Tests are in
`tests/test_workstation_floor.py`. Not run on the real machine yet; it goes out with the
next `sudo bau update now`.

## What Jarvis already does, by department

The plan's six departments mapped onto BAU's own modules:

| Department | What BAU has (file) | State |
|---|---|---|
| **Executive** | Jarvis (`src/bau/assistant.py`), missions and portfolio (`src/bau/executive.py`), autopilot (`src/bau/autopilot.py`), team boss and supervisor (`src/bau/team.py`), Upgrade Center (`src/bau/upgrades.py`) | have |
| **Discovery** | private search (`src/bau/web.py`), Firecrawl trend hunt within caps (`src/bau/trends.py`), Repo Scout and GitHub intelligence (`src/bau/scout/`), opportunity scorer (`src/bau/opportunity.py`), merchant board (`src/bau/merchant.py`), researcher agent | have; researcher was failing (finding 2) |
| **Production** | clips with Most Replayed (`src/bau/clips.py`), guides as PDF and EPUB plus their videos (`src/bau/guides.py`), pictures (`src/bau/media/comfy.py`), producer agent drafts | have |
| **Distribution** | YouTube Shorts upload (`src/bau/youtube.py`), Fanvue (`src/bau/fanvue.py`), TikTok (`src/bau/tiktok.py`), a week of posts (`src/bau/week.py`), clip export for other platforms | have, every post on the owner's Accept |
| **Sales** | services and orders (`src/bau/services.py`), prospect list (`src/bau/prospects.py`), PayPal invoices (`src/bau/paypal.py`), Gumroad (`src/bau/gumroad.py`), affiliate offers (`src/bau/offers.py`) | have; outreach is the owner's own step |
| **Operations** | workstation and shifts (`src/bau/workstation.py`), departments' standing jobs (`src/bau/data/departments.yaml`), governor watch (`src/bau/governor.py`) | have |
| **Intelligence** | ledger and P&L (`src/bau/economics.py`), money report (`src/bau/money.py`), usage meter (`src/bau/usage.py`), practice grading (`src/bau/practice.py`) | partial: **no web analytics**, so nothing says which page or post brought a visit |

The one real capability gap is **attribution**: which post, page or link brought a visit or
a sale. Everything else exists.

## The repositories: 61 added to the toolbox, plus the plan's own leads

All 61 are in `src/bau/data/toolbox.yaml` with sources, licence, stars, last push and
caveats. Ask in plain words: `bau toolbox ask "find customers for my service"`, or
`bau toolbox list --category clipping`. The capability map gives each one a plan
(`bau toolbox map --layer business`, `--layer media`).

Licence column: **free** = on the owner's list (MIT, Apache-2.0, BSD); **AGPL/GPL** = the
owner's call; **out** = source-available, refused by his rule.

### Discovery (16)

| Tool | Licence | Plan | Why |
|---|---|---|---|
| Trafilatura (adbar/trafilatura) | free | **direct** | cleaner page text for the researcher's prospect reports, pure Python |
| Firecrawl MCP server | free | direct | already installed with the owner's capped key |
| Crawl4AI (unclecode/crawl4ai) | free | later | JavaScript pages and schema extraction, after Trafilatura falls short |
| changedetection.io | free | later | competitor prices and campaign briefs for merchant and trends |
| Crawlee for Python | free | in toolbox | bounded crawls, one site with a cap |
| GPT Researcher | free | in toolbox | cited research reports; test against the researcher first |
| Local Deep Research | free | in toolbox | the same on BAU's own local model and SearXNG |
| ScrapeGraphAI | free | in toolbox | plain-words extraction, one model call per page |
| Huginn | free | in toolbox | a watcher; a second scheduler beside the autopilot |
| SearXNG | AGPL | in use | already BAU's search engine |
| Firecrawl (self-hosted) | AGPL | in toolbox | the hosted API is what BAU uses |
| RSSHub, Maxun, Glance | AGPL | in toolbox | the owner's call; overlaps above |
| google-maps-scraper (omkarcloud) | free | **skip** | breaks Google's terms; harvests contact lists BAU's email gate refuses |

### Production: clipping and video (8)

| Tool | Licence | Plan | Why |
|---|---|---|---|
| yt-dlp | free | direct | already cuts footage and reads Most Replayed |
| autoclip (artbyjazi/autoclip) | free | **adapter** | proposal `up_6b72e2b0`: offline, 276 tests passed in BAU's sandbox |
| OpenShorts (mutonby/openshorts) | free | later | sends footage to a hosted Gemini key |
| opensource-clipping, clipify, ai-clipping-skill | free | in toolbox | compare on the same footage; the skill's Whop checklist matches bau clips |
| AI Youtube Shorts Generator | free | skip | Repo Scout grade D |
| YouTube automation agent, youtube-shorts-pipeline | free | in toolbox | faceless mass videos risk YouTube's reused-content rules |

### Production: pages, forms, documents (6)

GrapesJS (free, landing-page editor), Gotenberg (free, PDFs for Gumroad, plan later),
DocuSeal (AGPL, e-signature, signing stays the owner's), Formbricks and HeyForm (AGPL),
Typebot (**out**: Functional Source License).

### Distribution (6)

Postiz (AGPL, many networks, later), Mixpost (AGPL), listmonk (AGPL, opted-in buyers'
list, later), SendPortal (free), Mautic (GPL), BillionMail (AGPL). BAU's own publishing
hub already posts on the owner's Accept; none is needed before there is something to
schedule at volume.

### Sales (12)

| Tool | Licence | Plan | Why |
|---|---|---|---|
| BottleCRM (Django-CRM/Django-CRM) | free | later | Python, the easiest CRM to wrap if `bau prospects` outgrows itself |
| Krayin CRM | free | in toolbox | PHP stack |
| Twenty, Relaticle | AGPL | in toolbox | modern agent-friendly CRMs; the owner's call |
| AI sales team for Claude, AI marketing skills, Boring marketing skills | free | in toolbox | prompts to borrow for the researcher's prospect job (the last has a local-business flow) |
| Medusa | free | in toolbox | a self-hosted store; Gumroad already sells without one |
| Invoice Builder | free | in toolbox | formal invoices if a client needs one |
| Cal.diy | free | in toolbox | booking pages |
| OpenOutreach (eracle/OpenOutreach) | free | **skip** | messages people through a personal social account, against that platform's terms |
| Invoice Ninja | **out** | skip | Elastic License |

### Operations (6)

Chatwoot (free core, a support inbox once customers write in), Pipecat (free) and LiveKit
Agents (free): voice frameworks for a receptionist demo, later, needing a paid phone line
and disclosure rules. AIReceptionist (AGPL, small), ByteChef (free core, an n8n
alternative), Dify (**out**: modified Apache).

### Intelligence (7)

| Tool | Licence | Plan | Why |
|---|---|---|---|
| **Umami** (umami-software/umami) | free | **adapter, first** | visits, campaigns and conversions per page and link, no cookies, small stack: the missing attribution |
| GrowthBook | free core | in toolbox | A/B tests, once there is traffic |
| Marketing Attribution Models | free | in toolbox | channel credit, once there are sales |
| PostHog | free core | in toolbox | far too heavy for a 7 GB machine |
| Plausible, Dub, Metabase | AGPL | in toolbox | Umami does the first job under MIT |

### The projects the plan named

| Named in the plan | What it is (read 2026-12-22) | Verdict |
|---|---|---|
| Firecrawl | 223k stars, AGPL; the MCP server is MIT | already in use with the owner's caps |
| Stagehand | 26k stars, MIT | already in the toolbox (browser lane, later) |
| Activepieces | 26k stars, MIT core with a commercial `ee/` | already in the toolbox |
| "Lead Search Agent" | BayramAnnakov/lead-search-plugin: 8 stars, no licence file | a demo; no licence means no right to use it |
| "Multi-Agent Marketing Automation System" | Mat-rixMJ/Multi-Agent-Marketing-Automation-System: 0 stars | a demo |
| "Autonomous Sales Agent, 30 agents" | adriansanthosh77-dev/Autonomous-sales-agent: 1 star | a demo |

The plan's point holds: projects for whole sections of the work exist. These three
are not among them, though. The working ones are the 61 above.

### Searching in unconventional places

The plan's other search paths, and when each helps:

- **GitHub code search** (`bau scout search code ...`) and grep.app or Sourcegraph: find
  *who calls an API*, for example every repo that uses YouTube's `heatmap` field. They
  reach projects whose README uses other words.
- **DeepWiki, github.dev, GitHub1s:** read a repository's layout before downloading it.
  Repo Scout's blueprint (`bau scout blueprint`) does the same from GitHub's API.
- **Package registries (PyPI, npm) and MCP directories:** a library often has no
  standalone repo star count. The MCP Registry is already in the toolbox.

## The quickest three money workflows

Ranked by the time from now to a first real dollar, using only what is built.

### 1. Whop clipping: built end to end, $0 to run

1. Join one Whop Content Rewards campaign on whop.com. It pays per 1,000 views after the
   creator approves each clip.
2. `bau youtube login` once.
3. `bau clips campaign NAME --network whop --footage FOLDER ...` with the brief's caption
   and hashtags.
4. The autopilot cuts clips; Most Replayed moments come first.
5. Accept the `clip_batch` card in Jarvis; submit the printed links on Whop.

**Money:** what the campaign pays per 1,000 views (Content Rewards showed $0.50 to $1.50
on 2026-11-24). **Cost:** $0. **Owner's steps:** join, log in, Accept.

### 2. Services to local businesses: built; needed working shifts, which this change fixes

1. The researcher's standing job (every 12 hours) finds five local businesses whose public
   pages show a problem one of the four services solves.
2. You read her report and run `bau prospects import`.
3. You contact them yourself. BAU keeps no addresses, by the email gate's rule.
4. `bau services order` sends a PayPal invoice on your Accept. When it's paid, the
   researcher writes the report and you deliver it.

**Money:** your price per package. **Cost:** $0 plus your time. **This change** fixes the
failing shifts. **Next:** Trafilatura gives her cleaner pages to read.

### 3. Guides and products on Gumroad: built; needs a token

1. Apply for a Gumroad application, then `sudo bau keys set GUMROAD_ACCESS_TOKEN`.
2. `bau guides new` from your own notes. The producer drafts a chapter a day, each
   checked against Gumroad's prohibited list.
3. `bau gumroad add` with your price; Accept the `gumroad_publish` card.

**Money:** your price, less Gumroad's 10% + $0.50 through your own link. **Cost:** $0.

Affiliate offers (Impact) are fourth: join one program, then `bau offers add`.

## Costs and hardware

- **Every recommended tool is free open source and self-hosted.** The only paid service
  in use is Firecrawl, capped by the owner at 25 credits a day and 1,000 a month.
- **This machine:** 7 GB of memory, 8 processors, already running the local model
  (Qwen2.5-1.5B) and Ollama. Fits Trafilatura (a library), Umami (Node plus Postgres) and
  autoclip (a container that runs only while cutting). **Does not fit:** PostHog,
  Chatwoot, Twenty, Mautic or any ClickHouse/Kafka stack. Run those only on the cloud
  server, and only when there are customers to justify them.
- **Paid only when the owner chooses:** a phone line for a voice receptionist, an
  email-sending service for a newsletter, a rented graphics card for Fanvue pictures.

## Integration order

Each step is a draft PR or an Upgrade Center proposal; nothing installs without the
owner's approval.

1. **Working shifts** (this change): the boss is backed by the local model, so the
   researcher, producer and finance stop failing.
2. **Owner's steps for channels 1 to 3:** join a Whop campaign and run `bau youtube login`;
   then the Gumroad token; then import the researcher's first prospects.
3. **autoclip**: approve proposal `up_6b72e2b0`
   (`bau upgrades show up_6b72e2b0`). Then a third engine for `bau clips`.
4. **Trafilatura** as the researcher's page reader (direct, a library).
5. **Umami** behind an adapter: one tracking script on guide and offer pages, and visits
   per page and campaign link in `bau money`. That closes the loop the plan asks for:
   measure, then scale what pays.
6. **Later, only when the numbers ask for it:** changedetection.io (merchant prices),
   listmonk (buyers' list), BottleCRM (when prospects outgrow five statuses), Pipecat (a
   receptionist demo).

## What stays behind the owner's approval

The plan says it too: autonomy does not mean unrestricted spending, messaging or account
activity. These stay as they are:

- Every post, upload, invoice, payment, signature and outreach message is the owner's
  click.
- No contact lists are harvested, and no messages go out through personal social accounts.
- New tools go through Repo Scout's quarantine and sandbox, then the owner's Upgrade
  Center decision.
- Only free open-source licences. AGPL and GPL are the owner's call. Fair-code and
  source-available licences are out.
