# The Upgrade Center: Jarvis proposes, you decide

Your rule (2026-12-03): Jarvis may discover, research, design and propose updates by himself.
He cannot install, connect or switch on anything until you approve it. No answer means
nothing is installed.

This covers every new tool, model, module, skill, model compression (quantization) and
workstation facility. BAU's own nightly update is apart: it installs only what you merged on
GitHub yourself ([UPDATES.md](UPDATES.md)).

## The card

Every proposal comes to you as one card, **Update proposal**: in Jarvis, on the workstation
and on the tablet. It shows the whole technical presentation:

| What | What Jarvis must say |
|---|---|
| Identity | what is being updated, the exact https link, the version now and the version or commit proposed |
| Licence | the licence; only free open source can be approved |
| Reason | the problem it solves, and what Jarvis already has that does this |
| Benefits | what improves, and how that is measured |
| Architecture | the modules and files that change |
| Dependencies | new packages and services |
| Hardware and storage | RAM, graphics memory, disk and CPU, and where its files live |
| Security and data | permissions, network access, what information it can read or send |
| Cost | free, paid or ongoing |
| Plan | the steps in order, how success is tested, the results that must pass |
| Failure and rollback | what happens when it fails, and how the old state comes back |

A **model** or **quantization** proposal also says its size, its quantization method, its
speed and memory measured on this computer, and its benchmark against the model it would
replace (`bau models lab` and `bau models compare` measure these).

A **workstation facility** (a new room, department or role) also says its real backend
service, its screens, the agent that manages it, its workers and their duties, its
procedures, the training (skills) its workers load, the real data and job events it shows,
and how its health is watched. A room with nothing real behind it cannot be proposed
complete: the world and the workstation only ever show what the job logs really say.

Anything missing is listed on the card, and **Approve** is not offered until it is complete.

## Your four answers

Pick one on the card, then **Accept**:

| Answer | What happens |
|---|---|
| **Approve** | grants the *next stage only* (below) |
| **Reject** | ended; Jarvis can only propose something new |
| **Request changes** | write what should change in the note; Jarvis revises it and it comes back |
| **Defer a week** | the card comes back in 7 days |

**Not now** just closes the card for a few hours. After a failed stage there is also **Stop
and roll back**.

## Stages: one approval, one step

Research needs no approval: it is what BAU already does by itself (Repo Scout reads and
inspects in quarantine; nothing is installed or run). After that, each Approve allows one
stage:

1. **Install:** download and install into an isolated place, never the live system.
2. **Integrate:** connect it to the modules the proposal names, and nothing else.
3. **Activate:** switch it on for real.

Before the next card, the stage's real result is recorded with its evidence (the test
output, the commit, the benchmark). A stage that fails stops there and the card shows its
rollback. Nothing is called active until the activation's own result passed.

Your approval is bound to the proposal's **fingerprint** (a SHA-256 of everything it shows).
If Jarvis changes anything in it, every approval it had is void and it asks you again. Only
you decide: Jarvis, the agents and the autopilot can propose and record results, never
approve. Every proposal, answer and result is written to the audit log, where each record
carries the previous one's hash, so an edited history shows.

## From a terminal

```bash
bau upgrades list                                  # every proposal and its status
bau upgrades show up_1a2b3c4d                      # the full presentation and fingerprint
bau upgrades decide up_1a2b3c4d approve --fingerprint 0123456789ab
bau upgrades decide up_1a2b3c4d changes --fingerprint 0123456789ab --note "use less memory"
bau upgrades record up_1a2b3c4d install passed --evidence "staging: 40 tests passed"
```

`decide` needs the first 12 characters of the fingerprint that `show` printed: it proves
you read this version.

## Where proposals come from

- **Jarvis** writes them with his `propose_upgrade` tool, from what he read or measured.
- **The autopilot**: a repository that passed the sandbox and the vote becomes a proposal
  with what the autopilot knows (link, commit, licence). Jarvis fills in the rest before it
  can be approved.

## What is not built yet

- Nothing in BAU installs software by itself, so there is no automatic installer yet.
  Installing stays a coding task, done by you or a coding agent, after the card's approval.
  The check such an installer must pass first exists (`upgrades.authorized`).
- Planned: a managed layout for model files, repositories, staging and backups on a large
  drive. On the laptop today models live in `/var/lib/bau/models`; `bau hw` shows memory and
  disk, and `bau hw fit --size` says whether a model fits.
- Not evaluated yet: model compression tools. Each one would come in as a quantization
  proposal with its measured results.
