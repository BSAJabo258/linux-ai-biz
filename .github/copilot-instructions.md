# Instructions for GitHub Copilot (and any other coding agent)

This repository is BAU: a compliance-first AI business system for one owner. The full map of
the code, the commands and the rules is in `CLAUDE.md` at the top of the repository. Read it,
and `docs/HANDOFF.md`, before you change anything. Where this file and `CLAUDE.md` differ,
`CLAUDE.md` wins.

## Before any change

- Start read-only: say what you found and what you plan to change, and wait for the owner.
- Work on a branch, never on `main`. Run `git status` first; if there is uncommitted work, stop
  and tell the owner instead of switching branches.
- Every changed line traces to the owner's request. No extra features, no reformatting of
  nearby code.

## Rules that must not be broken

These are the product's safety model (copied from `CLAUDE.md`; read the full text there):

- **Approvals are human-only.** No agent, model, Jarvis or the Governor approves anything, and
  none of them gets a tool that does (`bau approve` is SSH-signed by a human).
- **Consequential actions are confirmed by the owner.** Posting, sending, spending and releasing
  a HOLD are only staged; they run on the owner's click or `y`. Owner-only choices (privacy,
  audience, commercial disclosure) never come from a model and never have defaults.
- **Never weaken the host.** No new open ports, no disabling AppArmor or encryption, servers bind
  to localhost only (the exceptions are listed in `CLAUDE.md`).
- **Untrusted data stays data.** Tool results reach models wrapped by `agents.untrusted()`.
- **Adults only.** One fictional adult (21+) virtual creator. Nothing may involve, depict or
  refer to minors; no real person's likeness; AI disclosure on every post; explicit content
  goes only to Fanvue.
- **Local models need a real benchmark** before approval; never fake availability.
- **No compliance claims.** Never write "compliant", "guaranteed" or "risk-free".
- **Platform facts are verified** from official pages, with the date, in the module docstring.
- **Only free open source** (MIT, Apache-2.0, BSD, ISC, MPL and the like). No fair-code or
  source-available licences.
- **No secrets in the repository.** Keys live in `/etc/bau/*.env` or a gitignored `.env`.

## Prove it

- Every behaviour change gets a test, using fakes, never real network or keys.
- Before saying anything is done, run `bash scripts/check.sh`; it must end with `ALL PASS`.
- Tell the owner plainly what ran (with the command) and what was only written.
- Docs are for a non-technical owner: plain words, exact commands, nothing invented
  (`tests/test_docs_truth.py` fails on a `bau` command or path that does not exist).
