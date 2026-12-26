# The mansion: your iPhone's front door

Asked for on 2026-12-26: "I want to see those AI ladies working and creating income. The floor
is the full-screen iPhone application. I control Jarvis from there and accept and review work."

The Jarvis app on the iPhone opens on a mansion at night, seen from above and cut open so every
room shows. It is BAU's own design in the operations world's colours
(`docs/visual/VISUAL_ART_DIRECTION.md`), not a copy of any game.

## What you see

| Part | What it shows | Where it comes from |
|---|---|---|
| The rooms | Library, Grand Hall (Jarvis), Creative Studio, Forge, Workshop, Testing Lab, Finance Office, Market, Your Review, Stopped, Delivered, and a pool deck | the world's rooms (`src/bau/world.py`) |
| The assistants | Jarvis and every worker as her own character, in the room her latest real job puts her in: working at her desk, waiting for you, stopped, or done | her job record; she walks only when that job changes |
| Today / 7 days / All time | money kept after refunds and fees | the ledger's sale rows only (`economics/revenue.jsonl`); nothing projected or invoiced |
| The line under the money | HOLD if there is one, else how many money links are ready and the next fix | the governor and `bau money` |
| Inbox | every card waiting for you, with Accept and Not now | the same cards as on the laptop's Jarvis |
| Talk to Jarvis | his conversation, with the phone's brains | the Talk screen |

Tap an assistant for her record (room, state, health, task) and "Put her to work with the
phone's AI", which opens the team (`docs/DESK.md`). Pinch to zoom, drag to look around, double
tap to see the whole house. The menu at the top right opens the team, the Workstation, My laptop
and Settings.

## Accept and Not now

A card's Accept on the phone is the same click as on the laptop's page (`/api/confirm`). A card
with boxes to fill (an audience, a price) is not answered on the phone: it opens My laptop, where
you fill them in. Signed approvals stay at the laptop's terminal.

## How it connects

The phone asks the laptop's Jarvis for `/api/mansion` every 8 seconds over the same https address
and key as the Workstation (Settings). The key travels in a header. Without the address and key
the mansion says what to set.

## For whoever changes the code

- Laptop: `world.mansion` and `world.income` (`src/bau/world.py`), route in
  `src/bau/ui/jarvis_server.py`; tests `tests/test_mansion.py` and
  `test_mansion_needs_the_key_and_carries_the_waiting_cards` in `tests/test_assistant.py`.
- Phone: `ios/Jarvis/Sources/JarvisCore/Mansion.swift` (data, room layout, client; `swift test`
  on Linux) and `ios/Jarvis/Sources/Jarvis/MansionView.swift` (the drawing; compiled by
  `ios.yml`).
