# Repository Intelligence (Repo Scout)

Jarvis can now look for open-source projects that provide a capability, gather evidence
about each one, and rank them, **without installing or running any of them**. This is the
spec's principle, *discover broadly, evaluate rigorously, integrate selectively*, built on
BAU's existing intake pipeline (Sentinel and the sandbox) rather than beside it. The audit
done before this work is in [baseline-audit.md](baseline-audit.md).

## Use it

```bash
bau scout find "simulate customers to test a business idea"   # search, record, rank
bau scout report                       # plain-words report of the latest search
bau scout list                         # every candidate so far, best first
bau scout show OWNER/NAME              # everything recorded about one
bau scout inspect OWNER/NAME           # download it into quarantine and scan it (runs nothing)
```

Or ask Jarvis: "find open-source tools for customer simulation". The **Scout** dot on the
Jarvis screen shows the latest search and the best candidates.

Without a key, GitHub allows 10 searches a minute, so a six-search run takes about 40 seconds.
To raise the limit, put a GitHub token with no scopes in `GITHUB_TOKEN`: as a Codespaces
secret, in `.env` for Docker, or in `/etc/bau/models.env` on the laptop. The token only
raises the limit; nothing a candidate repository runs ever sees it.

## The weekly open-source watch

Scout also runs on its own, every Monday morning (`bau-scout-watch.timer`), across nine
categories the owner chose: AI agents, model compression, token and context reduction,
inference, memory, computer and browser use, coding and self-improvement, open-weight
models, and observability and evaluation (traces of each agent run, repeatable tests). The categories, their searches, the projects to follow ("seeds"), what BAU already
runs, and how much each category matters right now (priority 1 to 3) are in
`src/bau/data/scout_watch.yaml`: change them there.

```bash
bau scout watch                  # run it now (the timer does it weekly)
bau scout watch --category context
bau scout shortlist              # test next / watch / already have / ignore, with reasons
bau scout shortlist --json
```

Or ask Jarvis: "what's new in open source this week?" (the `open_source_watch` tool).

- Each run sends the first two searches of every category and refreshes the seeds, under
  GitHub's limits below. If GitHub says wait, the run stops and lists what was not sent.
- Every project found gets its categories and a dated snapshot (stars, last push). Two
  snapshots make a trend: **rising** (25 stars or 5% more, whichever is larger), steady
  or falling.
- The shortlist says whether BAU **already runs** it, the Toolbox **already researched** it,
  or it is **new**. Its opportunity is Scout's evidence-based score, weighted by the
  category's priority, plus a bonus when rising. Licence and security gates still decide
  first: a blocked licence lands in *Ignored* whatever its stars.
- **Test next** means "worth `bau scout inspect`, a sandbox test and a benchmark" - never
  "adopt". Cost is always *unknown until benchmarked*. You decide what is integrated.

## GitHub intelligence: every kind of search, blueprints and research memory

The owner's spec (2026-12-21): use GitHub as a research place, not only a list of projects,
and only call something verified with evidence. Nothing here downloads, installs or runs
a project.

**Search one kind of thing at a time.** Each kind has its own rules, and BAU checks the
query before it goes to GitHub:

```bash
bau scout search repositories "retry backoff language:python stars:>200"
bau scout search code "exponential backoff language:python"      # needs GITHUB_TOKEN
bau scout search issues "rate limit repo:OWNER/NAME state:open"
bau scout search pulls "rate limit repo:OWNER/NAME is:merged"
bau scout search commits "fix retry repo:OWNER/NAME"
bau scout search topics "web-scraping is:featured"
bau scout search workflows "pytest language:yaml"                # CI files
```

- A filter that belongs to another kind of search is refused before anything is sent,
  and the answer names the kind that takes it (for example `stars:` works for
  repositories, not code).
- GitHub's own limits are checked first: 256 characters of words, at most 5 AND / OR /
  NOT, a word in every code search, and a token for code search.
- GitHub's search cannot find discussions, releases or `symbol:`. BAU says so instead of
  sending a search that would come back wrong. A project's latest release is in its
  blueprint.
- When GitHub runs out of time it returns part of the answer. BAU passes that on as
  `"incomplete": true`, so a short list is never taken as everything.

**Blueprints are pinned to a commit.** `bau scout blueprint OWNER/NAME` reads the
project's file tree at the exact commit its main branch is on, plus its manifests, CI
workflow files and latest release. It says how BAU could use the project and gives it one
verification class:

| Class | Means | Needs |
|---|---|---|
| A | Verified implementation | Scout's own sandbox ran its tests and they **passed, at this same commit** |
| B | Partially verified | source code, tests and CI workflow files, a push in the last year, not archived; nothing was run here |
| C | Architectural reference | mostly documents or prompts, no program |
| D | Experimental | archived, untouched for a year, or missing tests or CI |

The README, a green CI badge or workflow files alone can never make a project A. Today
nothing reaches A yet: that needs sandbox test results written back to Scout (next phases,
item 1). The blueprint also lists what is missing for the next class.

**Research memory.** `bau scout blueprints` lists every saved blueprint, newest first, with
its class, licence and commit. `--word retry` filters by name, topics, kind or
dependencies. `--recheck` asks GitHub where each project is now and marks the ones that
moved as stale; read a stale one again with `bau scout blueprint`.

## GitHub's rate limits

Checked 2026-10-09 against GitHub's *Rate limits* and *Best practices* pages for the REST
API. BAU follows GitHub's published rules:

| GitHub's rule | What BAU does |
|---|---|
| Search: 10 requests a minute (30 with a token). Other calls: 60 an hour (5,000 with a token) | Searches go at least 6.5 seconds apart (2.2 with a token), other calls at least 2 seconds apart (1 with a token). Each run is capped: 6 searches by default, 5 README reads, 5 fork lookups |
| Make requests one at a time, not concurrently | One request at a time, always |
| When `x-ratelimit-remaining` is 0, don't send again before `x-ratelimit-reset` | Read from every answer. The wait is stored |
| On 403/429 with `retry-after`, wait that many seconds | Stored and obeyed |
| Otherwise wait at least a minute, longer each time it repeats | 1 minute, then 2, 4… up to an hour. A success clears it |
| "Continuing to make requests while you are rate limited may result in the banning of your integration" | The moment GitHub says wait, the run **stops**. The remaining searches are recorded as *not sent*, and nothing else goes out until the time GitHub gave |

The wait is kept in `BAU_HOME/scout/github-rate.json`. Starting a second search straight
away, or asking Jarvis, still respects it: those requests are refused on your side without
reaching GitHub. The report says when GitHub asked BAU to wait and which searches weren't
sent.

## How it works

```
request ──> plan (several phrasings) ──> GitHub search, paced, failures recorded
        ──> merge + de-duplicate (forks point to their upstream)
        ──> evidence: claims (description, topics, README)  |  inspection (Sentinel)  |  tests (sandbox)
        ──> gates (licence, security, tested) + score on known facts only
        ──> candidates.json + runs.jsonl + audit chain ──> report / Jarvis / screen
```

| Spec module | Where | What it does now |
|---|---|---|
| A. Repository intelligence | `scout/plan.py`, `scout/github.py`, `scout/__init__.py` | One request becomes a *research spectrum*: the request's own keywords, plus alternative names for the capability from 15 facets (customers, simulation, business, agents, coding, memory, video, image, audio, music, browser, scheduling, research, inference, testing), plus a few model phrasings if a model is approved. Model phrasings are cleaned and tagged. GitHub search runs read-only and paced under its rate limit. A refused or failed search is recorded as **failed**, never as "nothing found". Fork upstreams are looked up and forks of a result are marked duplicates. READMEs are read for the leading candidates |
| B. Candidate registry and scoring | `scout/evaluate.py`, `data/scout.yaml`, `BAU_HOME/scout/candidates.json` | Each record keeps **claimed** (description, topics, README signals), **inspected** (Sentinel scan of a quarantined copy) and **verified** (test status) apart. Scores use the spec's dimensions with configurable weights. A dimension with no evidence scores 0 and is listed under `unknowns`. *Evidence coverage* says how much of the score rests on facts |
| Licence and security gates | `evaluate.py` | These are gates, not points. A licence that forbids commercial use (NC, BUSL, SSPL, Elastic, PolyForm NC), a Sentinel rejection, an archived upstream or a failed test **rejects** a candidate whatever its score. Nothing is *eligible* until its licence has been reviewed, its security inspected and its tests passed. Discovery alone never makes anything eligible. A README that says "non-commercial" or "research only" overrides a permissive licence declared to GitHub and sends it to review |
| E. Isolated validation | existing `security/sentinel.py` + `sandbox.py`; new `bau scout inspect` | `inspect` makes a shallow clone into `BAU_HOME/scout/quarantine/`. The clone allows no hooks, LFS filters, submodules, credential prompts or inherited secrets, and HTTPS only. Sentinel then scans it statically and heavy dependencies (torch, CUDA and the like) are read from its requirement files. Running its tests is `bau scout test OWNER/NAME` (`scout/trial.py`), which needs Podman and the owner's signed approval of that commit |
| G. Learning record | `BAU_HOME/scout/runs.jsonl`, audit events `scout.run`, `scout.inspected` | Every run records its plan, each search and its result or failure, notes, and the ranking. These are the data for tuning queries and weights later |
| Jarvis | `assistant.py` tools `find_tools` (act) and `scout_results` (read); `overview.py` Scout node | Jarvis can search and report. It has no tool to inspect, approve or install |

### Core versus optional

The scout is imported only when used. A test checks that starting the CLI, Jarvis, the
overview and the Jarvis server loads no `bau.scout` module. It adds no dependencies: it is
stdlib plus PyYAML, which BAU already uses.

| After this upgrade | Baseline | Now |
|---|---|---|
| Tests | 246 in about 30 s | 263 in about 31 s |
| `import bau.cli` | about 0.11 s | about 0.07 s (unchanged, within noise) |
| Mission Control memory | about 25.5 MB | about 25.6 MB |
| New code on disk | | 44 KB (`src/bau/scout/`) |

## Not built yet (next phases, one PR each)

1. **Validation reports from the sandbox (Phase 4).** Run a candidate's own tests in
   `bau sandbox` after approval and write the result back to `validation`. That is what
   moves a candidate from *not tested* to *passed* or *failed*. It needs Podman, which the
   codespace does not have by default.
2. **Licence review record.** A human records "licence reviewed" with a reference. Until
   then every candidate shows *licence declared but not reviewed*.
3. **Adapter interface (Module D).** A common `CapabilityAdapter` (describe, check, run
   with timeout, health, normalised result) for the first real integration.
4. **First real integration (Phase 6).** One small, permissively licensed, low-risk tool,
   end to end.
5. **Composition (Module C).** Evaluating combinations comes after single integrations
   work.
6. **More sources.** Package registries and model registries, as further adapters beside
   `scout/github.py`.
7. **Comparing projects for one capability.** Put several blueprints for the same need side
   by side (what each really does, evidence, upkeep, security, dependencies, licence, how
   hard to join) and name the common pattern. Planned, not built.
8. **Jarvis tools for search and blueprints.** Today they are terminal commands and an
   autopilot job. Planned, not built.

## Branch protection (the owner sets this once)

On github.com, go to the repo, then **Settings → Rules → Rulesets → New branch ruleset**:

1. Target the default branch (`main`).
2. Turn on **Require a pull request before merging**. With one owner, set the required
   approvals to 0. GitHub does not count your own approval.
3. Turn on **Require status checks to pass** and add `test (3.11)` and `test (3.13)`.
4. Turn on **Block force pushes**.
5. Turn on **Restrict deletions**.

Leave the bypass list empty unless you choose otherwise. After this, nothing reaches
`main` without a PR and green CI, including work by Claude.

## Facts used

GitHub REST search API, checked 2026-10-09 at docs.github.com/en/rest/search/search:

- `GET /search/repositories` returns up to 100 per page and 1,000 per search.
- The search limit is 10 requests a minute without a token and 30 with one.
- API version header `2026-03-10`.
- The search items carry the license `spdx_id`, `fork`, `archived`, `pushed_at` and
  `size` fields.

Search modes, checked 2026-12-21 at docs.github.com (rest/search/search, rest/commits/commits
and the search-github pages for repositories, code (legacy syntax, which the REST endpoint
uses), issues and pull requests, commits and topics):

- Code, commits, issues (pull requests too) and topics each have their own `/search/...`
  endpoint, up to 100 results a page.
- Code search needs a token and allows 10 a minute. Qualifiers for repositories, users
  or commits do not work in it. It needs a search word unless it uses `filename:`, and it
  searches only the default branch.
- Queries over 256 characters of words, or with more than five AND / OR / NOT, fail. A
  timed-out search sets `incomplete_results`.
- `GET /repos/{owner}/{repo}/commits/{ref}` with `application/vnd.github.sha` returns the
  commit id.

The qualifier tables are in `src/bau/scout/query.py`, and the rest is recorded in
`scout/github.py`. GitHub is a research source here, not a
publishing platform, so there is no `examples/platform-*.yaml` record: BAU never posts to
GitHub through the scout.
