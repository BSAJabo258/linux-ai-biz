# The AI workstation

Open it from Jarvis (the **WORKSTATION** link) or at `/workstation` with Jarvis's key. It is an
office where each approved agent folder is a worker. When a worker finishes a job its health
goes up; when it fails, its health drops.

## The floor (2026-11-21)

Every department of the operations world is a station on the floor: Headquarters, Research
library, Development Forge, Testing lab, Innovation Workshop, Creative Studio, Finance Office,
Market, Review (waiting for you), Stopped and Delivered. Jarvis and every worker are the same
AI models as in the WORLD view, each her own character from its sprite sheet, and each stands
at the station her latest real job puts her in, the same room the WORLD view gives:

| Their job | Where they stand | What they do |
|---|---|---|
| none, or only handed over | Headquarters | her idle animation |
| running | her own department's desk | her work animation; the station lights up |
| waits for your approval | Review | her waiting animation |
| failed, paused or interrupted | Stopped | her blocked animation |
| finished and checked (last 24 hours) | Delivered | her done animation; the pile grows |

When a job changes she **walks** to the new station with her walk animation (her back to you
when she walks up the floor, facing you when she walks down). A delivery ends
with a little hop. Nothing moves on a timer or at random: no change in the job logs, no walk.
Hover over a figure for its name, state, task and the model it used. With "reduce motion" on
in your computer's settings, they stand still at their stations.

Nothing on the page is invented: every worker is a real agent folder, and its health moves only
with what really happened in BAU's job logs and shifts.

## Waiting for you

At the top of the workstation, **Waiting for you** shows every card Jarvis holds for you, all
at once: setup steps, Jarvis's questions and new Fanvue pictures (with the picture). Each has
**Accept** and **Not now**, exactly like the card in Jarvis, and does the same thing. A card
with choices to make (prices, limits, an audience) opens in the pop-up.
Not now on a picture drops it, as in Jarvis. The list refreshes every 15 seconds.

Each new card also **pops up** over the workstation, with its picture and its choices (prices, limits, audience), so every confirm can be answered here; Accept stays locked until each choice is made. **Later** closes the pop-up and the card stays in the list.

**Work the manager held** (2026-11-21) is a card too. When the productivity manager stops a
task (it would post, pay, send or touch keys, or the worker is too tired), the card says who
was asked, what, and why it was held. **Accept** approves it: it runs on the next shift
(**RUN SHIFT** runs it now), and anything it then wants to post, pay or send still pops up for
you again. **Not now** drops it. So the office keeps working by itself and stops only where
you have to say yes. Work that mentions minors never gets a card.

**Tell Jarvis** (at the top) takes any request you would type in Jarvis's chat, and whatever he stages pops up at once. **FULL SCREEN** (top row) fills the screen; Esc leaves it.

## The departments at work (2026-11-20)

Four agents work for the company every day, each in its own room of the world:

| Agent | Room | Daily work | Reads |
|---|---|---|---|
| finance | Finance Office | today's earnings report | the ledger and Fanvue records (`data.money`, `data.fanvue`), Gumroad sales and commissions (`data.desk`) |
| marketer | Market | this week's promotion plan | Fanvue activity, money, every channel's desk (`data.desk`), the web (searches, and opens pages) |
| researcher | Research library | one new legitimate way to earn, with links | memory, the business's own desks (`data.desk`), the web (searches, and opens pages) |
| producer | Creative Studio | three caption ideas for tomorrow | the creator's voice and latest captions (`data.fanvue`), the Second Brain, the desk for the copy's department (`data.desk`) |

How it runs, with nothing new to switch on:
1. **Approve each agent once:** a card "New worker for your company" pops up (in Jarvis and
   here). Accept approves that folder exactly as it is; if an update changes it, the card
   asks again.
2. Each morning the autopilot puts each approved agent's task in its inbox; the
   productivity manager checks it (internal work only); a shift runs whenever work waits.
   A task that failed because of something outside the agent (Z.ai busy, the network
   down) comes back after an hour instead of waiting for the next day.
3. The agent walks to its room in the world and works there; every tool goes through the
   gateway; its result goes through the same fact check as a mission.
4. **Work delivered** pops up with the report: checked (every fact backed by its tools) or
   "not checked: read it carefully". Accept files it as good, Not now as not good enough.
   The full draft is in your drafts folder. A card you have not answered holds back only
   that one job: she keeps working on her others, and pauses when three of her results wait
   for you (until 2026-12-31 a single unanswered card stopped her completely).

They only read and draft: no agent posts, sends, pays or signs anything.

**New writing is yours to judge (2026-12-31).** Captions, offer pages and listings are new
sentences, so no tool can back them and the fact check could never pass them: each one was a
strike, and three strikes retire a worker. A draft now waits on its card as "a draft for you
to read", with anything the tools did not back named, and costs no strike and no health.
Reports and research are checked as strictly as before.

Found the same day by running the workers on a real small model, and fixed: the researcher
opened its instruction sheets, wrote a plan and stopped (it is now sent back once to do the
job); the marketer tried to save a file after reading the web, which is always refused (that
tool is no longer offered then); finance was asked to check entries it was never shown (it
now gets the last 15, and what looks odd, with no buyer named).

## Health, death and the successor

| What happened | Health |
|---|---|
| A job or shift delivered **and checked** | +8 (up to 100) |
| Finished, but its result failed the check (it waits for your review) | −12 |
| A job stalled (paused, waiting) | −12 |
| A job failed or was cancelled | −25 (a failed shift −20) |
| It failed because of something outside the worker (no network, a name lookup or TLS that failed, Z.ai busy, waiting for the network) | nothing: retried later, no strike |
| A day without work | −4, never below 25 (waiting never kills) |

Moods: thriving (80+), steady (50+), strained (25+), critical (below 25). A critical worker gets
no new work: the manager tells it to rest, and each day of rest gives back 4 health up to 25;
then its held work goes on by itself. A worker whose folder you have not approved yet is not on
the job, so its health does not move. A day without work never takes a worker to 0;
failed or stalled work (the table above) can. At **0 health it
retires** to the graveyard (nothing
is deleted), and a **successor** of the same role clocks in at 80 health. The successor takes
over every open task, carries the last six lines of its predecessor's log as a brief, and its
own manager looks at those tasks again. Each death and successor is written to the audit chain.

## The productivity manager

The manager is a fixed rule, not a person and not a model, so the workstation can run on
autopilot without a confirm card for each step. It says yes only when all of these hold:

- the work is low-risk and internal: research, draft, review, retry, continue, organise, fix,
  test;
- it does not post, publish, upload, send, pay, spend, buy, trade, delete, deploy, install,
  sign, approve, or touch money, passwords or keys;
- it says nothing about minors;
- the worker has 25 health or more;
- you have approved that agent folder once (`bau agents approve <name>`);
- your autonomy list (below) says PRE_APPROVED for that kind of work, and its limits hold.

Anything else waits for you, exactly as before. A failed job comes back as a retry and an
interrupted one as "continue"; a job you cancelled, or one waiting for your approval, never
comes back by itself. A task that waited only because the folder was
not approved yet goes on by itself once you approve it.

## Your autonomy list (2026-12-03)

You decide what the manager may approve without you. Each kind of work has one setting:

| Setting | What happens |
|---|---|
| **PRE APPROVED** | the manager starts it alone, inside your limits; no card |
| **ASK ME** | it waits on a card for your Accept (Jarvis, the workstation, the tablet) |
| **FORBIDDEN** | it is refused; no card is made, so nothing can let it through |

Edit it on the tablet: **Workstation**, then **Autonomy list**. Pick the setting, fill in the
limits you want, and press **SAVE** on that row. From a terminal:

```bash
bau workstation autonomy                        # the list as it is now
bau workstation set draft --mode PRE_APPROVED --daily-limit 5 --min-quality 80
bau workstation set research --deadline-hours 48 --agents researcher
bau workstation set publishing --mode FORBIDDEN
```

Limits on a PRE APPROVED row (leave a box empty for no limit):

- **A day:** how many the manager approves alone each day. The next one waits on a card.
- **Quality %:** the worker's share of finished work that passed the check. Under it, or with
  no checked work yet, the task waits on a card.
- **Deadline h:** every new task of this kind gets a deadline this many hours away.
- **Agents:** only these workers; the others' tasks wait on a card.

What stays the same, whatever the list says:

- Anything about minors is always FORBIDDEN.
- Payments, passwords and keys, purchases, deleting, installing and signing can only be
  ASK ME or FORBIDDEN. Money going out still needs your signed `bau approve` on the laptop.
- Posting and sending can only be ASK ME or FORBIDDEN here. Pre-approved posting stays your
  own switches: Fanvue autopost (`bau fanvue autopost`) and fan-chat auto-send
  (`bau fanvue chat auto on`).
- The manager only decides whether a task may *start*. Every tool the agent then uses still
  goes through the gateway, which stops at every post, payment and send.

The list starts as the manager worked before: research, drafts, reviews, organising, fixes,
tests and retries are PRE APPROVED; everything else is ASK ME. Every change and every refusal
is written to the audit log, and the last 20 changes show under the list.

## Deadlines and three strikes (2026-12-03)

A task can have a deadline: from the list's **Deadline h**, or when you assign it. If the
deadline passes before the task ran, it ends as **expired**. That is never the worker's fault
(the queue was long, a card waited, the model was slow), so it costs no strike. **EXTEND** on
the task (or `bau workstation extend TASK --hours 24`) gives it a new deadline and reopens it.

A **strike** is a task the worker ran and failed by itself, or whose result failed the check:

| Strikes (last 30 days) | What happens |
|---|---|
| 1 | a warning; the reason goes with its next task as coaching |
| 2 | probation: every task it gets waits for your yes |
| 3 | it retires to the graveyard and a successor takes over its open tasks |

No strike when the failure came from outside the worker: no network, a service or model not
answering, HOLD, a budget or rate limit. Its automatic retry of the same task adds no strike
either, and since 2026-12-20 it costs no health either (ten producers had died of Z.ai's busy
answers and network drops).

Each worker's card shows its record, worked out from checked results only, so nothing an agent
says about itself moves it: **xp** (10 per delivered and checked task), **reliability** (its
checked share), **reputation** (that share, less 15 per strike), its strikes and what its model
calls cost.

## Your console

On each worker's card, or from a terminal (only you; each one is written to the audit log):

| Button | Command | What it does |
|---|---|---|
| SUSPEND | `bau workstation suspend ROLE --why "..."` | stops it at once (for example after a security problem); its tasks wait |
| RESTORE / CLEAR STRIKES | `bau workstation restore ROLE` | lifts the suspension and clears its strikes |
| REPLACE | `bau workstation replace ROLE --why "..."` | retires it now; a successor takes over its tasks |
| EXTEND (on a task) | `bau workstation extend TASK --hours N` | moves the deadline |

`bau workstation show` lists every worker's record and strikes and the open tasks.

## Finished is not the same as checked

A shift runs exactly like a mission: one job through the executive controller, every tool
through the gateway, then the mission's fact check (every link, quote, amount or number in
the answer must be in what the tools returned). Each job keeps three things apart:

- **COMPLETED**: the agent finished.
- **VERIFIED**: its result passed the check (the job's `verification`: VERIFIED, FAILED or
  UNCHECKED for anything that never went through it).
- **APPROVED**: you authorised it (the job's approvals).

Only checked work counts as delivered, here and in the operations world. A result that
failed the check shows as **review**: it waits for you and is never run again by itself.
Work that finished without the check earns nothing.

Only you or the autopilot can assign work or run a shift; Jarvis's model cannot. The autopilot
runs one approved task per shift (`workstation` job, Go lane).

## Why the workers were failing (2026-11-21)

On the desktop every shift failed for three hours one night and three workers fell close to
zero health. Two causes, both fixed:

- **The researcher had no model.** Its brain is the strong one, and a shift did not give it
  Jarvis's model to fall back on. A shift now gives it the team's boss model (`bau team`).
- **The local model stopped answering.** The graphics card fell off the bus at 02:21 (it has
  at the end of every boot since 2026-11-19), so the model on it could not answer until the
  computer restarted; every job in between waited 10 minutes and failed. See docs/GPU.md,
  "When the card falls off the bus", for the checks and the watchdog. (First written up as
  the model's memory window filling: that was wrong.) Separately, an agent's request to the
  local model now always fits the window (the longest search results are cut, and an answer
  is at most 2,048 word-pieces).

A retry that fails too is no longer retried a third time; it stays in the workload for you.

