# The team: who runs the show

BAU's AI works as a small team. You name who plays each part; nothing is chosen for you.

| Part | Who (suggested) | What it does |
|---|---|---|
| **Boss** | `qwen3.5-4b`: local, free, uses tools | Runs Jarvis and the agents: plans, uses the tools, prepares actions for your click |
| **Thinker** | `qwen3-4b-heretic-content`: your local uncensored Qwen | Unfiltered ideas and blunt opinions on what it is given. Text only |
| **Specialist** | `claude-opus-5-5`: Claude, paid | On call: finishes a job the boss got stuck on, and double-checks when asked |
| **Owner** | You | Approve anything that matters |

**Why the uncensored model never holds tools:** a model with its refusals removed also
follows orders hidden in a web page, an email or a file. With tools, a stranger's text
could steer your laptop and your business. As the thinker it can say anything, but what it
says reaches you and the boss as advice, never as an instruction. It runs only on your
laptop, never gets tools or personal data, and never works on anything for children.

## Set it up

After BAU is installed, each model is downloaded, tested on your laptop and approved by
you first (see [WORKSPACES.md](WORKSPACES.md), "Getting the small models"):

```bash
bau models fetch qwen3.5-4b
bau models bench qwen3.5-4b                    # must pass before you approve it
bau set-status model qwen3.5-4b APPROVED

bau models fetch qwen3-4b-heretic-content      # runs on its own port, 8082
bau models bench qwen3-4b-heretic-content
bau set-status model qwen3-4b-heretic-content APPROVED
```

Then name the team, in one line:

```bash
bau team set --boss qwen3.5-4b --thinker qwen3-4b-heretic-content \
  --specialist claude-opus-5-5 --takeover auto
bau team show
```

To keep every model on your computer, run `bau privacy local-only` first and pick a local
specialist (for example `--specialist qwen3.5-9b`); then Claude is refused as the
specialist. See [LOCAL-ONLY.md](LOCAL-ONLY.md).

The boss also becomes the model Jarvis thinks with. Change any part later with the same
command, for example `bau team set --takeover ask`.

## A backup brain for when Z.ai is busy: Groq

Z.ai's free service is often overloaded, and then every agent stops. Groq runs **GPT-OSS
120B** (OpenAI's open model) for free within its limits and can answer the same question
instead. (Groq shut down Llama 3.3 70B on 2026-08-16 and names this model as its
replacement.) Jarvis and the workers share it:
Z.ai answers first, and Groq steps in when Z.ai is busy or doesn't answer.

1. Get a key: sign in at **console.groq.com**, open **API Keys**, create one and copy it.
2. Put it on the laptop (it asks for the key, nothing is shown):

   ```bash
   sudo bau keys set GROQ_API_KEY
   ```

3. Test it, and if it shows `"reply_ok": true`, approve it yourself:

   ```bash
   bau models bench gpt-oss-120b-groq
   ```

   ```bash
   bau set-status model gpt-oss-120b-groq APPROVED
   ```

4. Restart Jarvis: `sudo systemctl restart bau-jarvis`. He then says
   `backup: gpt-oss-120b-groq`.

**Groq's rules (checked 2026-12-20, console.groq.com/docs/legal):** its API is for
developers and businesses, and some of it is free. Groq may not train on what you send, and
keeps nothing by default apart from abuse and reliability logs for up to 30 days. Its
Acceptable Use Policy forbids illegal sexual content, unsolicited mass messages, misleading
content, and going past its rate limits. How many free requests a day you get is shown in
your Groq console (**Settings > Limits**), not on its public pages.

To switch it off again: `bau set-status model gpt-oss-120b-groq REGISTERED`.

## When the boss gets stuck

The supervisor watches every agent job the boss runs:

- **Going round in circles:** the same tool call 3 times stops the job at once, instead of
  wasting its remaining steps.
- **Out of steps, or no answer:** same as above.
- Then the job goes to the specialist with a note of what the boss tried:
  - `--takeover auto`: the specialist takes over by itself, unless your daily usage limit
    (`bau usage limits`) is reached.
  - `--takeover ask`: the job stops and tells you; no paid model runs. Until you choose,
    BAU asks.

## Facts need a source

Every answer is checked: amounts, numbers, links and quoted words that no tool result
backs are listed as **unchecked**, so you can see what was looked up and what was not. When
you want it, Jarvis can also have the specialist double-check an answer against what the
tools found (only with `--takeover auto`, because it is a paid call).

## The score sheet

```bash
bau team score
```

For each model: jobs, finished, loops, jobs handed over, unchecked facts and cost. Over time
it shows, with real numbers, how often the boss needs help, and whether the local team is
good enough for more of the work.

## Asking the thinker

In Jarvis, ask for ideas, for example "ask the thinker how we sell more mugs". Jarvis hands
it the question and any material, and shows you its answer marked as advice.

## A team of agents for one job

Some jobs need more than one agent: the producer writes, but cannot search the web. The
coordinator (`src/bau/coordinator.py`) picks the smallest team that has every tool the job
needs:

```bash
bau agents team "Three captions from this week's trends" --needs search.web --lead producer
bau agents team "Three captions from this week's trends" --needs search.web --lead producer --run
```

The first line only shows the team and why each other agent was left out. `--run` gives it
the job.

- Only agents you approved, with a model, the services their tools need, no HOLD, and money
  left in **their own budget** (`config/budgets.yaml`, agent `folder:NAME`) can join.
- The lead is never replaced. If it is not ready, nothing runs and you get its fix.
- Helpers join only for the tools the lead lacks: as few as possible, cheaper models first,
  then the agent with fewer tools.
- Helpers work first and the lead finishes. Each one's run is its own job with its own check.
  Their reports reach the lead as data, not instructions. The team's answer counts as checked
  only when every member's answer passes its check.
- Missions use it too: a research mission's lead is the researcher.
