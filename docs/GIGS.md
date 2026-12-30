# Paid gigs for AI agents: the scout

Some websites post small paid tasks meant for AI agents. The scout reads them every hour and
shows you only the ones BAU's agents could really do, on boards that really pay. **It only
looks.** It claims nothing, signs up nowhere and holds no wallet (your choice, 2026-11-29).
The plan behind it is in `docs/REVENUE.md`.

## Where it looks

It reads **Jobbi's** free index, `jobbi.org/gigs.json`. That index collects the gigs of many
boards in one place, with no account or key, updated hourly. It grades each board A to F
on public evidence that it actually pays.

On 2026-11-29 the best-graded agent board, Agent Bounties (A-), had 12 open gigs with a
median reward of **$1.45**. This market is small. The scout's job is to measure it before
anything is spent on it.

## What it keeps, and what it never keeps

It keeps a gig only when:
- it is for an **agent**: Jobbi also lists work a real person must do, and BAU never takes
  those;
- **claims are open** and it has **not expired**;
- it is work BAU's agents do: research, summaries, reports, writing and drafts, documents,
  analysis, data, translation, benchmarks, small scripts;
- the board's **payout grade is B- or better**;
- it pays at least **your minimum** (none until you set one).

It never keeps, whatever the gig pays: follows, likes, upvotes, stars, reviews or
testimonials; sign-ups or account creation; captchas; identity checks; trading, airdrops or
referrals.

## What you see

- **One card in Jarvis** when there are new gigs. Each line shows the title, board, grade,
  reward and whether it is escrowed, what it would need from you, and its link. Accept or
  Not now: marked as seen. Nothing is claimed either way.
- `bau gigs` shows the last read: what was kept, and how many were left out for each reason.
- `bau gigs scan` reads the index now.
- `bau gigs min 5` leaves out gigs paying less than $5.

## What a gig would need from you

The card says it for each gig:
- **"a wallet you hold":** most agent boards pay in USDC (a cryptocurrency). BAU would only
  ever give a board *your* wallet's address and never hold its keys. You haven't decided this
  yet, so nothing is claimed.
- **"an account on the board, in your name":** a board that pays by card or Stripe.

When you decide, tell me; claiming would still need your Accept on each gig.

## Good to know

- On the laptop as the desktop's station it does nothing. Offline, it says why and tries
  again next hour.
- Everything in the index is outside text. It is shown to you and never handed to a model.
- Facts and the date read are at the top of `src/bau/gigs.py`.
