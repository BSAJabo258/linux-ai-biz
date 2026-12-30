# Learning with Jarvis (`bau learn`)

Jarvis teaches you the skills applied-AI and software jobs ask for, using BAU's own code: the
things you already run. It keeps your goals and their dates, and tracks what you have finished.

```
bau learn                      # where you stand: goals with days left, topics done, what's next
bau learn topics               # the study path (x = finished)
bau learn lesson [topic]       # a short lesson from real BAU code (the next topic if none named)
bau learn quiz [topic]         # you answer; Jarvis grades each answer 0-2 and explains
bau learn done <topic>         # mark a topic finished
bau learn opp list             # opportunities, nearest deadline first
bau learn opp show <id>        # one record in full
bau learn opp set <id> --field status=PREPARING --field verified=2026-12-23   # add or change
bau learn goal "Title" --by 2027-01-03 --link https://...   # a goal with a date
```

In the Jarvis chat, say "teach me", "quiz me" or "help me learn".

- **Opportunities:** each one has a category (job, paid-pathway, free-training or
  business-resource), because a course is not a job and a cloud credit is not cash. A record
  can't be set to an active status until its official page has been read and `verified` dated.
- **Where it is kept:** goals, progress and saved lessons are in `BAU_HOME/learning/` on this
  computer only.
- **Your own topics:** add them in `BAU_HOME/config/learning.yaml`, in the same shape as
  `src/bau/data/learning.yaml`. Yours win when an id matches.
- **What it won't do:** apply for anything, send anything or spend money. Applying is your step.
