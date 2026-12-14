# Computer operations for Jarvis: audit and integration spec

The owner's direction (2026-12-14): stop adding features on top of guesses. Check what BAU
already has, find existing projects for what it lacks (searched by capability: computer use,
AT-SPI accessibility, hidden desktops, recorded workflows, experience-to-skill learning),
and write one spec the next session can build from. **Nothing was installed for this
audit.** Every fact below was read on 2026-12-14 from the page or command named next to it.

## 1. What BAU already has (read from main, commit dad17d7 plus open PRs #257-#260)

| Need | Already in BAU | Gap |
|---|---|---|
| An executive that assigns work | `src/bau/jarvis.py` (missions, portfolio), `src/bau/coordinator.py`, `src/bau/workstation.py` | none for this spec |
| Running on his own | `src/bau/autopilot.py` (every 30 min), `src/bau/inner.py` (PR #258: looks around, picks the next step) | none |
| Memory | `src/bau/memory.py` (Memory Lane), `src/bau/brain.py`; PR #260: card decisions and daily journal saved by themselves, Ultron read only | procedures are not remembered |
| Tools from outside | `src/bau/mcp.py`: approved servers only, tool list pinned by SHA-256, each tool its own gateway capability, revocable mid-run | no computer-use server approved |
| Terminal work | `src/bau/hands.py`: one command at a time, each on the owner's y | none |
| Learning procedures | `src/bau/practice.py` (graded practice tasks), `src/bau/agentfolders.py` (skills) | no recorded, replayable procedure |
| Self-repair | `src/bau/selfmod.py` (test in bubblewrap, draft PR on Accept) | none for this spec |
| Browser and desktop | none | **the gap**: `src/bau/data/capability_map.yaml` lists browser `missing` and computer use `partial` |

Ultron is not in this repository by design. It is modelscope/ultron (Apache-2.0), installed
on the laptop as the user service `ultron` on 127.0.0.1:9999. BAU reaches it only through
`src/bau/self_memory.py` (PR #260), read only.

The capability map already set the order and the safety rule (2026-11-20), and this spec
keeps both:

- "Prefer an API, then the browser lane, then screen control, in that order."
- "Only inside an isolated desktop on the cloud server, never the owner's own desktop at
  first."

`docs/HANDOFF.md` was last changed 2026-11-24 and is behind main. Each session should start
from `git log` and the open PRs, not from it alone.

## 2. Candidates checked

| Project | Licence | Activity | Fit | Decision |
|---|---|---|---|---|
| agent-sh/agent-workspace-linux | MIT | 245 stars, pushed 2026-12-13, Rust | Hidden X11 desktop (Xvfb + Openbox), its own Chrome over DevTools, AT-SPI, an app allowlist, **recipes** (save a batch that worked, replay it with parameters, count fails, say how to repair); MCP over stdio; release binaries "tested on Debian 13" (README) | **First choice** |
| agent-sh/computer-use-linux | MIT | 1,032 stars, pushed 2026-12-09, Rust | Controls the **real** desktop: AT-SPI trees, screenshots, windows, input; X11 supported | **Later**, owner present only (it breaks the rule above) |
| WikiSkill (arXiv:2608.27454, Google Research) | paper CC BY 4.0; kenhuangus/wikiskill says "Other" | 5 stars | Keep a new skill only if it beats the old one on held-out tasks | **Borrow the method, not the code** (licence not clearly free) |
| Skyvern | AGPL, telemetry on by default (capability map) | | Browser workflows | Not now |
| OpenAgent, OpenAmer, OpenControl | | | A second agent brain, or Windows-only | Not adopted: BAU stays the executive |

Watch for name-alikes: several copies of agent-workspace-linux exist under other accounts
(for example tTruong3512 and prawit35). Only agent-sh is the source. Both agent-sh npm
packages are now published as `@avifen/...` (README), a different name from the
organisation, so BAU installs the **GitHub release binary with its `.sha256`**, never npm.

## 3. What this laptop can run (checked 2026-12-14)

- Debian 13.8, glibc 2.41, an X11 session (XFCE): both projects' X11 backends apply.
- 7.4 GB RAM, about 3.6 GB available while Jarvis, the local model and Ultron run. A hidden
  desktop with Chrome needs roughly 1 GB more (an estimate, to be measured in phase 1).
- Not installed: Xvfb, Openbox, xdotool, Chromium or Chrome, Node, Rust. Firefox ESR is
  installed, but the workspace browser needs Chrome or Chromium.
- The model: the boss is Z.ai's free GLM-4.7-Flash, which answered "busy" (HTTP 429) for 4
  of 7 caption calls on 2026-12-14. Computer use needs many model calls per task, so a
  dependable model is a precondition. That is the owner's choice, below.

## 4. The build, in phases

Each phase is one draft PR with its tests. `bash scripts/check.sh` must say ALL PASS. A
phase is done only after it ran on this laptop and the run is written in the PR.

**Phase 1: the hidden workspace, read only.**
- Install (owner, at a terminal, with sudo): the README's X11 packages plus Chromium from
  Debian; the agent-workspace-linux release binary with its `.sha256` checked and pinned in
  the installer, like every other BAU installer.
- Run it as a separate Unix account (planned: `bau-worker`) with no access to the owner's
  home, `/etc/bau` or the BAU secrets. Its app allowlist names Chromium only.
- Register it as an MCP server through `src/bau/mcp.py`: Repo Scout check, registry
  approval, the owner pins the tool list. Every tool starts APPROVAL_REQUIRED.
- Acceptance: a practice task in `src/bau/data/practice.yaml` (open a public page, read
  its title, nothing typed) passes 3 times in a row. The owner's desktop and browser are
  untouched (checked by screenshot before and after). Memory used is measured and written
  down.

**Phase 2: the browser lane with the four permissions** (the capability map's web lane):
read, fill but don't submit, submit, sign in. Reading stays under the gateway's
`untrusted_read` rule: a run that has read outside content only reads until the owner
approves. Submit and sign-in are always the owner's click. Acceptance: practice tasks on
practice sites only.

**Phase 3: procedures that are learned and checked.**
- A batch that passed is saved as a recipe (agent-workspace-linux `recipe_save`), and BAU
  records it with its practice test, success count and cost (the capability map's "save
  each finished browser task as a procedure").
- A new or repaired recipe replaces the old one only if it passes the same practice tests
  at least as often (WikiSkill's gate, done in BAU's own `src/bau/practice.py`).
- A recipe that fails becomes a Memory Lane lesson and a card, never a silent retry loop.

**Phase 4: the real desktop (computer-use-linux).** Only after the owner decides to lift
the rule in section 1, only while he is at the laptop, every action on a card.

## 5. Decisions only the owner makes

1. Where the hidden desktop runs first: this laptop (8 GB, under a separate account) or the
   cloud server the capability map named.
2. The model for computer use: a paid, dependable one (Claude, as the team's specialist) or
   a local or free model with the limits above.
3. Whether and when the real-desktop rule is lifted (phase 4).

## 6. What is not done

- Nothing in sections 2 and 3 ran on this laptop. "Tested on Debian 13" is the project's
  own claim.
- No speed or reliability figures exist yet for either project on this hardware.
