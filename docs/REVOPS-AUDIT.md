# Revenue operations audit (2026-12-18)

Priority 1 of the owner's "Jarvis next phase" brief: what Jarvis really does today for sales,
clipping, accounts, payments and the workstation. Every line below was read live on the
owner's laptop on 2026-12-18 (`bau money`, `bau autopilot status`, `bau workstation show`,
`bau connect status`, `bau paypal status`, `bau economics metrics`, `bau usage`, the job
store in `/var/lib/bau/jobs` and the autopilot queue), not taken from the docs.

Words used: **Live** = ran and worked here. **Built, not connected** = the code exists and is
tested, but a key, sign-in or setup step is missing, so it has never run for real.
**Missing** = no code. **Broken** = it runs and fails.

## The headline

- Money received through BAU so far: **$0.00** (`bau economics metrics`: revenue 0).
- **70% of all operations fail** (`failure_rate` 0.70): 208 failed autopilot jobs against 51
  done, and no job has finished since 2026-12-14.
- Three causes explain almost all of it:
  1. **Picture drafts with no picture engine: 166 failures.** Each run queues a Fanvue
     picture draft, and each one fails because neither ComfyUI nor the processor engine is
     set up (`the age check could not run ... /usr/local/comfyui/venv/bin/python`). **Fixed
     in this change:** the feed now queues no picture draft until a picture engine and the age
     check are both set up on this computer (`bau money` names what is missing).
  2. **The boss model is rate-limited: 21 of 24 model calls failed this week.** The only
     approved hosted model is Z.ai's free `glm-4.7-flash-zai`, which answers HTTP 429
     (busy). The only approved local model is `qwen2.5-1.5b-instruct`, too small for
     agent work. Eight workstation jobs also failed with "no approved model to draft with".
  3. **Network outages: 24 workstation jobs** failed on "Temporary failure in name
     resolution" (the Wi-Fi was down when they ran).
- The workers show it: researcher, producer, marketer and finance are all at health 22
  ("critical"), with 0 delivered.

## Capability matrix

| Area | What exists | State today | What it needs |
|---|---|---|---|
| Lead discovery | `bau prospects add/import` (a business and its public page; the researcher's report lines) | Built, 0 prospects | The owner's first prospects, or a researcher run (needs a working model) |
| Qualification | Only a free-text "problem" field per prospect | Missing (no score or fit check) | A qualification step with its evidence |
| Offer | `bau services offer`: four offers (QuickStart, Lead Recovery, Receptionist, Reputation) | Built, **no price set on any** | The owner sets prices |
| Outreach | None from BAU: the owner contacts prospects himself (`docs/REVENUE.md`) | Missing by design | A sending account the owner owns (see AgentSDR below) |
| Response / follow-up | Prospect status `contacted` → `replied`, set by hand | Built, manual; no follow-up schedule, no reply reading | Reply reading and follow-up reminders |
| Proposal | None | Missing | A proposal document per order |
| Customer approval | `bau services order` (owner) → `service_invoice` card | Built, never used | A first customer |
| Payment | PayPal invoices and capture, earnings into the ledger once | Built, **not connected**: sandbox mode, no PayPal keys on this computer, never checked | The owner's PayPal app keys, then `bau paypal check`, then `bau paypal mode live` |
| Fulfilment | Paid order → researcher task → report → `service_deliver` card | Built, never run end to end | A working model (see headline 2) |
| Renewal | None for services (Fanvue subscriptions renew on Fanvue) | Missing | Not needed until there is a customer |
| Fanvue | Profile, prices, keys, sign-in (API_VERIFIED 2026-12-14), autopilot, autopost, fan chat | 9 of 11 links ready; 3 posted, 2 queued, $0.00 | Pictures (no graphics card here; the processor engine, or the rented card), face lock |
| Clipping | `bau clips`: loudest moments by sound level, vertical 1080x1920 with blurred fill and overlay, #ad line, a review card, YouTube Shorts upload | Built, **not connected**: no campaign, no YouTube keys, `yt-dlp` not installed in Jarvis's program folder | YouTube app keys, a joined campaign, yt-dlp |
| Clipping quality | No transcription, no burned captions, no face tracking or smart reframe, no batch or resume | Missing | See the clipping comparison below |
| Social publishing | Fanvue (live), TikTok (no app keys), YouTube (no app keys), a week of posts through Ayrshare (no key) | Only Fanvue is connected | The owner's app keys per platform |
| Accounts and sign-ins | `bau connect status/doctor` (Fanvue, TikTok), `bau accounts prepare` (her social profiles), keys in `/etc/bau/*.env` | Fanvue verified; TikTok not configured; no accounts prepared | An Account Provisioning list covering every platform (Priority 4) |
| Paid-task scout | Jobbi gig feed, read only | Live, 0 new gigs | Nothing (scout only, the owner's choice) |
| Scheduling and missions | Autopilot timer every 30 min, workstation shifts, missions, governor every 10 min | Running, but 70% of jobs fail (headline); 0 missions | Fix the three causes in the headline |
| Workstation views | Mission Control, Jarvis's world (HQ, Floor, Inbox, Workstation), the tablet's BAU Watch, `/world` on the iPhone | Live, showing the real (failing) state | One command center view is Priority 5 |
| Money reporting | `bau money`, `bau economics metrics`, ledger | Live, correct ($0, nothing faked) | Expenses are not recorded yet (`costs_by_kind` is empty) |

## Duplicates

- **Four views of the same operation**: Mission Control, the world, the workstation page and
  BAU Watch all read the same stores, so none of them conflict, but there is no single
  page for revenue. Priority 5 should fold the money and sales parts into the world, not
  add a fifth page.
- **Two picture paths that both depend on a missing engine**: the creator feed and portraits.
  Not a code duplicate; the feed now waits for an engine instead of queueing drafts.

## Outside projects (read on GitHub 2026-12-18; nothing downloaded or installed)

| Project | Licence (LICENSE file) | What it really has | Fit for Jarvis |
|---|---|---|---|
| Kandid-ai/AgentSDR | MIT | Next.js + PostgreSQL web app: email sequences from the owner's own Google Workspace, reply classification with drafted answers, follow-up scheduling, a pipeline board, MCP server, Docker Compose; pause switches per channel | Covers what Jarvis is missing (outreach, reply reading, follow-up). Its LinkedIn part goes through Unipile, a paid outside service that drives a LinkedIn login, which LinkedIn's terms forbid: leave it off. Use only the email part, run beside Jarvis and read through its MCP server. Needs a Google Workspace mailbox and about 1 to 2 GB of memory (this laptop has 7 GB, shared with the local model) |
| mehbul/chopify | MIT | Local only, no API key: yt-dlp, faster-whisper transcription, scoring, burned captions, brand presets, **resumable batch projects**, and an agent command line that prints JSON with fixed exit codes | **Best fit as the engine** behind `bau clips`: Jarvis already has the campaign, disclosure, review card and upload; chopify adds transcription, captions and batch/resume. Runs on a processor |
| T3-Venture-Labs-Limited/clipyyy | MIT | Web app (FastAPI + frontend), faster-whisper, MediaPipe face tracking, captions; uses an S3 bucket (boto3) | Face tracking is the one thing chopify lacks; the web app and bucket are not needed. Second choice, 13 stars |
| NaufalRizqullah/opensource-clipping | MIT | Face tracking, karaoke subtitles, B-roll, AI voice-overs, YouTube/Facebook uploaders; Whisper, Gemini, NVIDIA NIM, PyTorch, pyannote | Heaviest: PyTorch and pyannote need a graphics card to be usable, and it sends work to Gemini/NIM. Not a fit for this laptop; its uploaders duplicate `youtube.py` |

Plan for Priority 3: one pipeline, `bau clips`, with a selectable engine: the current
sound-level cutter (no install) and chopify (transcription and captions), each clip still
going through the same disclosure, review card and upload. Installing chopify is an
upgrade proposal for the owner to approve first (`bau upgrades`).

## What the owner can do now, in order

1. **Get one model that answers.** Either approve a local model
   that can do agent work on this laptop (`bau models lab` then the owner's approval), or
   give the hosted boss a paid key with a limit. Without this, no agent can deliver
   anything.
2. **Connect payment:** PayPal app keys, then `bau paypal check`.
3. **Set prices** on the service offers (`bau services offer`).
4. **Add the first prospects** (`bau prospects add`) and contact them yourself until
   outreach is connected.
5. **Clipping:** YouTube app keys and one joined campaign (`docs/CLIPS.md`).

Nothing above has earned money yet, and this audit claims none.
