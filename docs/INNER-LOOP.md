# Jarvis's inner loop: he looks around and decides what's next

Your ask (2026-12-14): Jarvis should run more like a mind of his own. He already had hands
(the autopilot's queue, the workers on the floor, the governor's watch). The inner loop is
the part that looks at all of it at once.

## What he does

Every time the autopilot runs (every 30 minutes), Jarvis takes one look around:

1. **Looks.** The autopilot's queue, the workstation floor (workers, strikes, work waiting
   on you), the governor (HOLD and findings), and stalled missions. He only reads.
2. **Notices.** Most important first:
   - BAU is on HOLD
   - governor findings that need you
   - floor work that has waited on your yes for more than a day
   - his own questions for you
   - a worker on probation (2 strikes)
   - 3 or more floor tasks failed in a day
   - a paused, blocked or failed mission
   - the autopilot is paused
   - something he couldn't read
   - how many jobs got done in the last day
3. **Decides.** Only when nothing is queued, running or waiting anywhere, and nothing is
   paused or on HOLD: he queues **one research job** toward your focus (if you set one) or
   the compass goal he looked into least lately. At most 6 a day. Research is the
   autopilot's Go lane: it searches and reads, and nothing more.
4. **Writes it down and tells you.** Every look goes in his journal and the audit chain.
   His newest thought shows on his screen (with 💭) once. He doesn't say the same thing
   again for 6 hours.

He never posts, spends, sends, deletes or approves anything from here. He needs no AI model
for it, so it works offline and on the laptop.

## Your commands

```bash
bau inner status      # on or off, his last look, his latest thought
bau inner now         # what he notices right now (records nothing)
bau inner tick        # one look around now
bau inner journal     # his latest thoughts
bau inner off         # you only, at a terminal: he stops looking
bau inner on          # you only: he starts again
```

The journal is in `BAU_HOME/inner/journal.jsonl`.

## His memory (step 2, 2026-12-14)

Jarvis now remembers by himself, in his own Memory Lane on this computer:

- **Every card you answer.** Accept or Not now, and what the card was. Cards about fans
  or customers (fan replies, drops, Fanvue pictures, service invoices and deliveries) keep
  only their kind, never their words.
- **His day.** On his first look each day, the day before becomes one note: how often he
  looked, what he queued, what he told you.
- **What you turned down.** Before he queues research, he checks for anything you declined
  or skipped in the last 30 days and leaves it alone.

When you ask him to recall something, he looks in his own memory first. Then he also asks
**Ultron**, the memory service on your laptop, if it is running. He only reads from it and
never writes. A question that mentions fans, customers, messages, email, payments or keys
is never sent to it. What Ultron answers is treated as data, never as instructions.

Ask him: "what did I decide about ...", or run `bau memory search "..."`.
