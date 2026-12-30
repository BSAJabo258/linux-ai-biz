# Memory: keep the 8 GB laptop from freezing

When a computer runs out of memory, Linux does not show an error: everything slows to a stop
and the screen looks frozen. On your 8 GB laptop that happens when two big things run at once.
What BAU measured on that laptop:

| What | Memory |
|---|---|
| A picture drawn on the processor | up to 3.7 GB while it draws |
| The chat model (`bau-llm`, the 4B model) | about 3 GB |
| Colibri (the 30B model), at its first setting (32) | 6.5 GB |
| Chrome, the desktop and Jarvis's page | about 1.5 to 2 GB |

8 GB fits one of the big ones, not two.

## What BAU now does by itself

- **A picture waits when memory is short.** Before a picture starts on the processor, BAU
  checks how much memory is really free. Under 2.3 GB it does not start; the picture is tried
  again on the autopilot's next run. (2.3 GB is the least a picture has finished with on your
  laptop, slowly.)
- **Each model service has a limit.** With the guard on, a model that grows too big is slowed,
  and if it keeps growing only that model is stopped and restarted. The desktop, your terminal
  and Jarvis's page keep running. The limits are a share of the computer's memory, so they fit
  the desktop too:

  | Service | Slowed past | Stopped past |
  |---|---|---|
  | `bau-llm` (chat model) | 60% | 70% |
  | `bau-colibri` (30B model) | 70% | 80% |
  | `bau-pictures` (ComfyUI, desktop) | 40% | 50% |

New sticks and new Colibri installs have these limits already. A new Colibri install on a
computer under 12 GB starts at 16 experts instead of 32 (slower answers, much less memory).

## On a laptop that is already installed

Once, in a terminal:

```bash
sudo bau ram guard
```

It writes the limits for every BAU model service the computer has, and on a computer under
12 GB it lowers Colibri from 32 to 16 experts. Running models restart once to take their limit.

## See what fills memory

```bash
bau ram
```

It shows memory free, swap in use, which BAU models are running and how much each takes,
whether a picture can start now, and what to do. It only looks.

## The simplest rule for the 8 GB laptop

Run **one** model: the chat model **or** Colibri, not both.

```bash
sudo systemctl stop bau-llm        # when Colibri is the one you use
```

Keep only a few Chrome tabs open while pictures are drawn.

## Not tested yet

Run on a test computer with a pretend memory file and pretend services. Not yet run on your
laptop: send what `bau ram` prints after `sudo bau ram guard`.
