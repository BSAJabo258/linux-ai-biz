"""The AI workstation: agents as workers, with a Sims-like health and handoff loop.

The office is not a cartoon on top of nothing. Each worker is an approved agent folder,
its work comes from real ``JobStore`` records, and every delivery or failure in those logs
changes its health. A worker that reaches zero health retires; its successor is spawned
from the same role and inherits the open tasks and a short brief from the predecessor's
logs. The retired worker is kept in the graveyard: nothing is deleted.

The productivity manager is a policy gate, not a human approver. It may approve low-risk
internal work (research, drafts, reviews, retries) so the workstation can run on autopilot
without a confirm card. Anything that posts, spends, changes legal state, touches keys, or
deletes still stops at the owner's existing gateway approval, exactly as before. Agent
folders are still approved once by the owner; the manager cannot approve a folder.
"""

from __future__ import annotations

import datetime as dt
import json
import re
import secrets
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .home import atomic_write_json, bau_home
from .jobs import JobStore
from .virtual_creator import MINOR_REFERENCE

VERSION = 1
MAX_EVENTS = 120
MAX_GRAVEYARD = 40
MAX_SEEN = 2000
START_HEALTH = 100
SUCCESSOR_HEALTH = 80
GOOD_HEALTH = 80
LOW_HEALTH = 25
IDLE_DECAY_PER_DAY = 4
LOW_RISK = {"research", "draft", "review", "retry", "continue", "organise", "organize",
            "fix", "test"}
EXTERNAL = re.compile(
    r"\b(post|publish|upload|send|email|sms|pay|spend|buy|purchase|trade|delete|remove|"
    r"deploy|install|sign|approve|money|transfer|password|api.?key)\b", re.I)
# "review": finished, but its result did not pass the check; it waits for the owner and is
# never run again by itself.
RETRY = "Retry after failure: "
OBJECTIVE_CHARS = 2400       # a service order whole: 1,000 of the customer's words and our rules
OPEN = {"queued", "approved", "waiting_owner", "running", "review"}
# Three strikes (the owner's ask, 2026-12-03): a strike is a task the worker itself ran and
# failed, or whose result failed the check, within STRIKE_DAYS. Strike 1 is a warning with
# the diagnosis passed to its next task; strike 2 puts it on probation (every task waits for
# the owner); strike 3 retires it and a successor takes over. A failure caused by something
# outside the worker (network, no model, a service down, HOLD, a budget) is never a strike.
STRIKES_TO_RETIRE = 3
STRIKE_DAYS = 30
BLOCKER = re.compile(
    r"network|offline|timed? ?out|connection|refused|unreachable|unavailable|no approved "
    r"model|not ready|\bhold\b|budget|rate.?limit|\b50[234]\b"
    # The laptop's shifts, 2026-12-20: Z.ai's "is busy (HTTP 429)", DNS's "Temporary failure
    # in name resolution" and a TLS handshake that never finished were all counted against
    # the producer, and ten producers died of them.
    r"|\b429\b|overloaded|name resolution|temporary failure|urlerror|ssl", re.I)


def _outside(text: str) -> bool:
    """A failure something outside the worker caused: it costs no health and no strike, and
    the task is still retried (the owner's three-strikes rule, 2026-12-03)."""
    return bool(BLOCKER.search(text or ""))
NAMES = ("Nova", "Iris", "Juno", "Vera", "Sable", "Lark", "Rune", "Mica", "Echo",
         "Onyx", "Tess", "Wren", "Kite", "Marlow", "Indigo", "Remy")


def _now(now: dt.datetime | None = None) -> str:
    return (now or dt.datetime.now(dt.UTC)).isoformat(timespec="seconds")


def _path(home: Path) -> Path:
    return home / "workstation" / "state.json"


def _default() -> dict[str, Any]:
    return {"version": VERSION, "seq": 0, "workers": [], "graveyard": [], "tasks": [],
            "events": [], "seen_jobs": [], "created": _now()}


def _load(home: Path) -> dict[str, Any]:
    try:
        st = json.loads(_path(home).read_text())
    except (OSError, ValueError):
        return _default()
    base = _default()
    base.update(st if isinstance(st, dict) else {})
    if base.get("version") != VERSION:
        base["version"] = VERSION
    return base


def _save(home: Path, st: dict[str, Any]) -> None:
    atomic_write_json(_path(home), st)


def _audit(home: Path, event: str, who: str, data: dict[str, Any]) -> None:
    from .audit import AuditLog
    AuditLog(home / "audit" / "chain.jsonl").append(f"workstation.{event}", who, data)


def _event(st: dict[str, Any], kind: str, worker: dict[str, Any] | None,
           text: str, **extra: Any) -> dict[str, Any]:
    st["seq"] = int(st.get("seq", 0)) + 1
    e = {"seq": st["seq"], "kind": kind, "at": _now(),
         "worker_id": worker.get("id") if worker else "",
         "worker": worker.get("name") if worker else "",
         "text": text[:300], **extra}
    st["events"].append(e)
    st["events"] = st["events"][-MAX_EVENTS:]
    return e


def _role(agent: str) -> str:
    return agent.split(":", 1)[1] if ":" in agent else agent


def _display_name(role: str, generation: int) -> str:
    base = sum(ord(c) for c in role)
    return NAMES[(base + generation - 1) % len(NAMES)]


def _mood(health: int) -> str:
    return ("thriving" if health >= GOOD_HEALTH else "steady" if health >= 50 else
            "strained" if health >= LOW_HEALTH else "critical")


def _living(st: dict[str, Any], role: str) -> dict[str, Any] | None:
    return next((w for w in st["workers"] if w["role"] == role), None)


def _new_worker(role: str, generation: int, now: str,
                inherited: dict[str, Any] | None = None) -> dict[str, Any]:
    return {"id": f"{role}:{generation}", "name": _display_name(role, generation),
            "role": role, "generation": generation, "health": START_HEALTH,
            "status": "idle", "hired_at": now, "last_tick": now, "last_job": None,
            "stats": {"delivered": 0, "failed": 0, "streak": 0},
            "inherited": inherited or {}}


def _roles(home: Path) -> list[str]:
    from . import agentfolders as AF
    return AF.names(home)


def ensure_roster(st: dict[str, Any], home: Path, now: str) -> None:
    roles = _roles(home)
    for role in roles:
        if _living(st, role) is None:
            gens = [int(w["generation"]) for w in st["workers"] + st["graveyard"]
                    if w["role"] == role]
            if gens:
                continue                     # a death already spawned this role's successor
            st["workers"].append(_new_worker(role, 1, now))
            _event(st, "hired", _living(st, role), f"{role} clocked in")


def _approval(role: str, home: Path) -> tuple[str, str]:
    from . import agentfolders as AF
    try:
        a = AF.load(role, home)
    except AF.AgentFolderError as e:
        return "missing", str(e)
    problems = AF.problems(a)
    if problems:
        return "broken", "; ".join(problems)
    return AF.approval(a, home), ""


def active_strikes(worker: dict[str, Any], now: dt.datetime | None = None) -> list[dict]:
    since = (now or dt.datetime.now(dt.UTC)) - dt.timedelta(days=STRIKE_DAYS)
    cleared = worker.get("strikes_cleared") or ""
    return [s for s in worker.get("strikes") or []
            if s.get("at", "") > max(cleared, since.isoformat(timespec="seconds"))]


def quality(worker: dict[str, Any]) -> int | None:
    """Its share of finished work that was delivered and checked, in percent (None: none yet).
    Only the workstation's reading of the job log writes these counts, never the agent."""
    st = worker.get("stats") or {}
    done = int(st.get("delivered", 0)) + int(st.get("failed", 0))
    return round(100 * int(st.get("delivered", 0)) / done) if done else None


def manager_review(task: dict[str, Any], worker: dict[str, Any], home: Path,
                   used_today: int = 0) -> dict[str, Any]:
    """The productivity manager's decision. It can only say yes to low-risk internal work,
    and only where the owner's autonomy list (autonomy.py) says PRE_APPROVED."""
    from . import autonomy
    text = task.get("objective", "")
    cat = autonomy.classify(text, str(task.get("kind", "")))
    rule = autonomy.load(home)["rules"][cat]
    name = autonomy.categories()[cat]["name"]

    def no(reason: str, **extra: Any) -> dict[str, Any]:
        return {"approved": False, "reason": reason, "category": cat, **extra}

    if cat == "minors" or MINOR_REFERENCE.search(text):
        return no("refers to minors", forbidden=True)
    if rule["mode"] == "FORBIDDEN":
        return no(f"forbidden by your autonomy list: {name}", forbidden=True)
    if worker.get("suspended"):
        return no(f"suspended by the owner: {worker['suspended'].get('why') or 'no reason'}")
    if EXTERNAL.search(text):
        return no("outside effect (posting, money, legal, keys or deletion) keeps "
                  "the owner's approval")
    if task.get("kind") not in LOW_RISK:
        return no(f"not a low-risk kind: {task.get('kind')}")
    if worker.get("health", 0) < LOW_HEALTH:
        return no("health is below the work threshold; rest first")
    state, why = _approval(worker["role"], home)
    if state != "approved":
        return no((f"agent folder {worker['role']} is {state}; the owner must run "
                   f"`bau agents approve {worker['role']}` once") + (f" ({why})" if why else ""))
    if rule["mode"] == "ASK_ME":
        return no(f"ask me: your autonomy list says {name} waits for you")
    if len(active_strikes(worker)) >= STRIKES_TO_RETIRE - 1:
        return no("ask me: on probation after 2 strikes, every task waits for your yes")
    if rule["agents"] and worker["role"] not in rule["agents"]:
        return no(f"ask me: {worker['role']} is not on your list for {name}")
    if rule["min_quality"] is not None:
        q = quality(worker)
        if q is None or q < rule["min_quality"]:
            share = "not known yet" if q is None else f"{q}%"
            return no(f"ask me: its checked-work share is {share}, under your "
                      f"{rule['min_quality']}% for {name}")
    if rule["daily_limit"] is not None and used_today >= rule["daily_limit"]:
        return no(f"ask me: today's {rule['daily_limit']} pre-approved {name.lower()} are used")
    return {"approved": True, "category": cat,
            "reason": "low-risk internal work; productivity manager approved"}


def _new_task(st: dict[str, Any], role: str, objective: str, kind: str, source: str,
              source_job: str = "", home: Path | None = None,
              deadline_hours: int | None = None) -> dict[str, Any] | None:
    if any(t.get("source_job") == source_job and t["status"] in OPEN
           for t in st["tasks"] if source_job):
        return None
    t = {"id": "wt_" + secrets.token_hex(4), "role": role, "objective": objective[:OBJECTIVE_CHARS],
         "kind": kind, "source": source, "source_job": source_job, "status": "queued",
         "created": _now(), "finished": "", "result": "", "manager": {}, "deadline": ""}
    if deadline_hours is None and home is not None:
        from . import autonomy
        deadline_hours = autonomy.load(home)["rules"][autonomy.classify(objective, kind)][
            "deadline_hours"]
    if deadline_hours:
        t["deadline"] = (dt.datetime.now(dt.UTC) + dt.timedelta(hours=int(deadline_hours))
                         ).isoformat(timespec="seconds")
    st["tasks"].append(t)
    return t


def _outcome(job: Any) -> tuple[str, int, str] | None:
    if job.status == "COMPLETED":
        return "delivered", 8, "delivered work"
    if job.status in ("FAILED", "CANCELLED", "ROLLED_BACK"):
        return "failed", -25, "work failed"
    if job.status in ("PAUSED", "INTERRUPTED", "WAITING_FOR_APPROVAL", "WAITING_FOR_NETWORK"):
        return "stalled", -12, "work stalled"
    return None


def _job_task(st: dict[str, Any], job: Any, role: str, kind: str,
              home: Path | None = None) -> None:
    # The task's own words, not the job's: a coaching note in front of them hid RETRY.
    first = next((t for t in st["tasks"] if job.mission_id == f"workstation:{t['id']}"), None)
    objective = ((first or {}).get("objective") or job.objective or job.next_action
                 or "continue the last task")[:OBJECTIVE_CHARS]
    if objective.startswith(RETRY):
        return       # a retry failed too: it waits for the owner, not for a third try
    if kind == "retry":
        objective = RETRY + objective
    elif kind == "continue":
        objective = "Continue from the log: " + objective
        if job.remaining_steps:
            objective += " (steps: " + ", ".join(job.remaining_steps[:12]) + ")"
    new = _new_task(st, role, objective, kind, "job log", job.job_id, home=home)
    if new and first:                 # a customer's order follows its work (services.tick)
        new["follows"] = first["id"]
        if "service order" in first["source"]:
            new["source"] += ": " + first["source"]


def process_jobs(st: dict[str, Any], home: Path, now: str) -> None:
    store = JobStore(home)
    seen = set(st.get("seen_jobs") or [])
    for job in sorted(store.all(), key=lambda j: j.updated_at or ""):
        role = _role(job.agent)
        if _living(st, role) is None:
            continue
        if job.status == "COMPLETED" and getattr(job, "verification", "") != "VERIFIED":
            # Finished, not checked or failed the check: never rewarded as delivered work.
            if job.job_id in seen:
                continue
            seen.add(job.job_id)
            if job.verification == "FAILED":
                worker = _living(st, role)
                worker["health"] = max(0, int(worker["health"]) - 12)
                worker["stats"]["streak"] = 0
                worker["last_job"] = job.job_id
                for t in st["tasks"]:
                    if t.get("source_job") == job.job_id and t["status"] in OPEN:
                        t.update(status="review", finished=now, result=job.next_action or "")
                _event(st, "stalled", worker, f"waits for your review: {job.objective[:120]}",
                       job=job.job_id)
            continue
        if job.status == "COMPLETED":
            if job.job_id in seen:
                continue
            seen.add(job.job_id)
            worker = _living(st, role)
            worker["health"] = min(100, int(worker["health"]) + 8)
            worker["stats"]["delivered"] += 1
            worker["stats"]["streak"] += 1
            worker["last_job"] = job.job_id
            worker["status"] = "delivering"
            for t in st["tasks"]:
                if t.get("source_job") == job.job_id and t["status"] in OPEN | {"approved"}:
                    t.update(status="done", finished=now, result="delivered")
            _event(st, "delivered", worker, f"dropped off: {job.objective[:120]}",
                   job=job.job_id)
            continue
        outcome = _outcome(job)
        if outcome is None or job.job_id in seen:
            continue
        seen.add(job.job_id)
        worker = _living(st, role)
        _kind, delta, text = outcome
        if job.status == "WAITING_FOR_NETWORK" or _outside(" ".join(job.errors)):
            delta, text = 0, "held up from outside"
        else:
            worker["stats"]["failed"] += 1
            worker["stats"]["streak"] = 0
        worker["health"] = max(0, int(worker["health"]) + delta)
        worker["last_job"] = job.job_id
        worker["status"] = "idle"
        # A failure is retried and an interrupted job continued, but a job the owner
        # cancelled, or one waiting for the owner's approval, is never picked up again here.
        if job.status in ("FAILED", "ROLLED_BACK"):
            _job_task(st, job, role, "retry", home)
        elif job.status in ("PAUSED", "INTERRUPTED", "WAITING_FOR_NETWORK"):
            _job_task(st, job, role, "continue", home)
        _event(st, "failed" if delta < -15 else "stalled", worker,
               f"{text}: {job.objective[:120]}", job=job.job_id)
    st["seen_jobs"] = list(seen)[-MAX_SEEN:]


def _inherit(st: dict[str, Any], dead: dict[str, Any], successor: dict[str, Any],
             now: str) -> list[dict[str, Any]]:
    moved = [t for t in st["tasks"] if t["role"] == dead["role"] and t["status"] in OPEN]
    for t in moved:
        t["role"] = successor["role"]
        if t["status"] in ("running", "waiting_owner"):
            t["status"] = "queued"           # the heir's manager looks at it afresh
        t["manager"] = {}
        t["inherited_from"] = dead["id"]
    logs = [e for e in st["events"] if e.get("worker_id") == dead["id"]][-6:]
    successor["inherited"] = {"from": dead["id"], "name": dead["name"],
                              "generation": dead["generation"], "at": now,
                              "logs": [e["text"] for e in logs], "tasks": len(moved)}
    return moved


def _retire(st: dict[str, Any], worker: dict[str, Any], home: Path, now: str,
            cause: str) -> None:
    worker["status"] = "dead"
    worker["died_at"] = now
    worker["cause"] = cause
    st["workers"] = [w for w in st["workers"] if w["id"] != worker["id"]]
    st["graveyard"].append(worker)
    st["graveyard"] = st["graveyard"][-MAX_GRAVEYARD:]
    _event(st, "died", worker, f"retired at 0 health: {cause}")
    if worker["role"] not in _roles(home):
        return
    successor = _new_worker(worker["role"], int(worker["generation"]) + 1, now)
    successor["health"] = SUCCESSOR_HEALTH
    moved = _inherit(st, worker, successor, now)
    st["workers"].append(successor)
    _event(st, "spawned", successor,
           f"{successor['name']} replaces {worker['name']} (gen {successor['generation']}) "
           f"and inherits {len(moved)} task(s) from the logs")
    _audit(home, "successor", "process:workstation",
           {"dead": worker["id"], "successor": successor["id"], "tasks": len(moved)})


def decay(st: dict[str, Any], now: str, home: Path) -> None:
    """A day without work costs health; but a worker whose folder the owner has not approved
    yet is not on the job, and a critical one told to rest gets its rest back up to the work
    threshold (found 2026-11-21: both faded to 0 and died with no card ever shown)."""
    at = dt.datetime.fromisoformat(now)
    for w in st["workers"]:
        try:
            last = dt.datetime.fromisoformat(w.get("last_tick") or now)
        except ValueError:
            last = at
        days = max(0.0, (at - last).total_seconds() / 86400)
        if days >= 1:
            step = int(days * IDLE_DECAY_PER_DAY)
            health = int(w["health"])
            if _approval(w["role"], home)[0] != "approved":
                pass
            elif health < LOW_HEALTH:
                w["health"] = min(LOW_HEALTH, health + step)
            else:
                w["health"] = max(LOW_HEALTH, health - step)
            w["last_tick"] = now


def _used_today(st: dict[str, Any], category: str) -> int:
    today = _now()[:10]
    return sum(1 for t in st["tasks"]
               if (t.get("manager") or {}).get("category") == category
               and (t.get("manager") or {}).get("approved")
               and str(t.get("manager", {}).get("reason", "")).endswith("manager approved")
               and str(t.get("manager", {}).get("at", ""))[:10] == today)


def review(st: dict[str, Any], home: Path) -> None:
    from . import autonomy
    rules = autonomy.load(home)["rules"]
    for t in st["tasks"]:
        # A task parked only because its agent folder was not approved yet is looked at
        # again, so the owner's one `bau agents approve` lets the work go on by itself.
        # So is one parked only to let its worker rest: rested, it goes on. So is one held
        # by the autonomy list, a probation or a suspension: the owner's change applies.
        reason = str((t.get("manager") or {}).get("reason", ""))
        parked = t["status"] == "waiting_owner" and reason.startswith(
            ("agent folder ", "health is below", "ask me: ", "suspended by the owner"))
        if t["status"] == "waiting_owner" and not parked and rules[autonomy.classify(
                t["objective"], str(t.get("kind", "")))]["mode"] == "FORBIDDEN":
            parked = True                    # forbidden since it was held: no card for it
        if t["status"] != "queued" and not parked:
            continue
        worker = _living(st, t["role"])
        if worker is None:
            t["status"] = "blocked"
            t["manager"] = {"approved": False, "reason": "no living worker for this role"}
            continue
        decision = manager_review(t, worker, home,
                                  _used_today(st, autonomy.classify(
                                      t["objective"], str(t.get("kind", "")))))
        t["manager"] = {**decision, "at": _now()}
        if decision.get("forbidden"):
            t.update(status="refused", finished=_now(), result=decision["reason"])
            _event(st, "refused", worker, f"refused: {t['objective'][:120]}", task=t["id"])
            _audit(home, "refused", "process:workstation",
                   {"task": t["id"], "category": decision.get("category"),
                    "reason": decision["reason"]})
            continue
        t["status"] = "approved" if decision["approved"] else "waiting_owner"


def deadlines(st: dict[str, Any], home: Path, now: str) -> None:
    """A task whose deadline passes before it ran ends as expired: not the worker's fault
    (the queue, a held card, a slow model), so no strike; the owner can extend it."""
    for t in st["tasks"]:
        if t.get("deadline") and t["status"] in ("queued", "approved", "waiting_owner") \
                and t["deadline"] < now:
            t.update(status="expired", finished=now, result="its deadline passed before it ran")
            _event(st, "expired", _living(st, t["role"]),
                   f"deadline passed: {t['objective'][:120]}", task=t["id"])
            _audit(home, "expired", "process:workstation", {"task": t["id"]})


def strike(st: dict[str, Any], worker: dict[str, Any], home: Path, task: dict[str, Any],
           why: str) -> int:
    """One strike for a task the worker failed by itself. Returns its active strikes."""
    now = _now()
    worker.setdefault("strikes", []).append({"at": now, "task": task["id"], "why": why[:300]})
    n = len(active_strikes(worker))
    _audit(home, "strike", "process:workstation",
           {"worker": worker["id"], "task": task["id"], "strikes": n, "why": why[:300]})
    if n >= STRIKES_TO_RETIRE:
        _event(st, "strike", worker, f"strike {n} of 3: retired ({why[:140]})", task=task["id"])
        _retire(st, worker, home, now, f"three strikes: {why[:160]}")
    elif n == STRIKES_TO_RETIRE - 1:
        _event(st, "strike", worker, f"strike {n} of 3: on probation, every task now waits "
               f"for your yes ({why[:120]})", task=task["id"])
    else:
        # The diagnosis goes with its next task, as coaching.
        worker["coaching"] = (f"Your last task did not pass: {why[:240]}. Check each fact with "
                              "a tool result before you finish.")
        _event(st, "strike", worker, f"strike {n} of 3: warning ({why[:140]})", task=task["id"])
    return n


def reap(st: dict[str, Any], home: Path, now: str) -> None:
    for w in list(st["workers"]):
        if int(w.get("health", 0)) <= 0:
            _retire(st, w, home, now, "health reached zero")


def refresh(home: Path | None = None, now: dt.datetime | None = None) -> dict[str, Any]:
    home = home or bau_home()
    stamp = _now(now)
    st = _load(home)
    ensure_roster(st, home, stamp)
    decay(st, stamp, home)
    process_jobs(st, home, stamp)
    reap(st, home, stamp)
    deadlines(st, home, stamp)
    review(st, home)
    _save(home, st)
    return st


def assign(home: Path, role: str, objective: str, by: str, kind: str = "review",
           source_note: str = "", deadline_hours: int | None = None) -> dict[str, Any]:
    """Put one piece of work in a role's inbox. The manager reviews it at once."""
    if not by.startswith(("human:", "process:autopilot")):
        raise PermissionError("only the owner or the autopilot assigns work")
    objective = " ".join((objective or "").split())[:OBJECTIVE_CHARS]
    if len(objective) < 3:
        raise ValueError("say what the work is")
    if role not in _roles(home):
        raise KeyError(f"no agent folder {role!r}; have {', '.join(_roles(home)) or 'none'}")
    st = refresh(home)
    if _living(st, role) is None:
        raise ValueError(f"no living worker for {role}")
    _new_task(st, role, objective, kind, f"assigned by {by}" + (f" {source_note}"
                                                                 if source_note else ""),
              home=home, deadline_hours=deadline_hours)
    review(st, home)
    _save(home, st)
    t = st["tasks"][-1]
    _audit(home, "assigned", by, {"task": t["id"], "role": role,
                                   "manager": t.get("manager", {})})
    return t


def queued(home: Path | None = None) -> int:
    st = refresh(home)
    return sum(t["status"] in ("approved", "queued") for t in st["tasks"])


def _boss(home: Path) -> tuple[Any, dict[str, Any]] | None:
    """The team's boss model as Jarvis's own: an agent on the strong brain uses it when no
    strong model is chosen (2026-11-21: without it the researcher failed every shift with
    "no approved model to draft with")."""
    from . import team
    from .runtime import provider_for
    boss = team.show(home).get("boss")
    if not boss:
        return None
    from .assistant import pick_model
    try:
        p, rec = pick_model(home)            # Jarvis's chain: the local model backs the boss
    except (KeyError, PermissionError, ImportError, ValueError):
        p, rec = None, None
    if p is not None and (rec or {}).get("id") == boss:
        return p, rec
    if p is not None and (rec or {}).get("deployment") == "local":
        # 2026-12-22: offline (DNS down for hours) Jarvis's chain is the local model alone;
        # the hosted boss cannot answer either, so the shift gets the local model.
        return p, rec
    try:
        bp, brec = provider_for(boss, home)
    except (KeyError, PermissionError, ImportError, ValueError):
        return None
    brec = {**brec, "id": boss}
    if p is not None and hasattr(bp, "waits"):
        # Online: the boss answers first and Jarvis's chain (its local model last) backs it,
        # so a busy reply (429) or a dropped lookup is not a failed task.
        from .models.providers import FallbackProvider
        rest = [rec["id"], *rec.get("fallbacks", [])]
        return FallbackProvider([bp, p], [boss, rec["id"]]), {**brec, "fallbacks": rest}
    return bp, brec


def run_shift(home: Path | None = None, audit: Any = None, runner: Callable[..., Any] | None = None,
              max_tasks: int = 1, by: str = "process:autopilot") -> dict[str, Any]:
    """Run manager-approved work. The runner defaults to an approved agent folder; a test
    can pass its own. No confirm card is created for manager-approved internal work."""
    home = home or bau_home()
    if not by.startswith(("human:", "process:autopilot")):
        raise PermissionError("only the owner or the autopilot can run a shift")
    st = refresh(home)
    done: list[dict[str, Any]] = []
    for _ in range(max(0, int(max_tasks))):
        task = next((t for t in st["tasks"] if t["status"] == "approved"), None)
        if task is None:
            break
        worker = _living(st, task["role"])
        if worker is None:
            task["status"], task["manager"] = "blocked", {
                "approved": False, "reason": "worker retired before the shift"}
            break
        task["status"] = "running"
        task["started"] = _now()               # the page's progress bar (real time only)
        worker["status"] = "working"
        _save(home, st)
        try:
            # The same path as a mission: one job through the executive controller, every
            # tool through the gateway, then the same check (jarvis.run_checked). A result
            # that does not pass waits for the owner's review; only a checked one is done.
            from .jarvis import run_checked
            if runner is None:
                from . import agentfolders as AF

                def runner(name: str, objective: str, mission_id: str, job: Any) -> Any:
                    return AF.run(name, objective, home, audit, mission_id=mission_id, job=job,
                                  jarvis=_boss(home))
            coach = worker.pop("coaching", None)     # strike 1's diagnosis, used once
            objective = f"{coach}\n\n{task['objective']}" if coach else task["objective"]
            checked = run_checked(home, task["role"], objective,
                                  f"workstation:{task['id']}", runner)
            status, text = checked["status"], checked["report"] or ""
            ok = checked["verified"]
            task.update(status="done" if ok else
                        "review" if status == "COMPLETED" else "failed",
                        finished=_now(), source_job=checked["job_id"],
                        result=(text if ok else checked["why_not_verified"] or text)[:600],
                        report=text[:4000])   # what the owner reads on the delivered card
            whole = checked.get("full_report") or ""
            if len(whole) > len(task["report"]):       # the customer's copy is never cut
                f = _path(home).parent / "reports" / f"{task['id']}.md"
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_text(whole)
                task["report_file"] = str(f.relative_to(home))
            linked = next((j for j in JobStore(home).all()
                           if j.job_id == checked["job_id"]), None)
            if linked is not None:
                # The real agent made a job: its log drives health and the drop-off walk.
                process_jobs(st, home, _now())
            elif ok:
                worker["stats"]["delivered"] += 1
                worker["stats"]["streak"] += 1
                worker["health"] = min(100, int(worker["health"]) + 8)
                _event(st, "delivered", worker, f"dropped off: {task['objective'][:120]}",
                       task=task["id"])
            elif task["status"] == "failed" and _outside(task["result"]):
                _event(st, "blocked", worker, f"held up: {task['result'][:120]}",
                       task=task["id"])
            else:
                worker["stats"]["failed"] += 1
                worker["stats"]["streak"] = 0
                worker["health"] = max(0, int(worker["health"]) - 20)
                _event(st, "failed", worker, f"{status}: {text[:120]}", task=task["id"])
        except Exception as e:  # noqa: BLE001 - a failed shift is evidence, not a crash
            task.update(status="failed", finished=_now(),
                        result=f"{type(e).__name__}: {e}"[:600])
            if _outside(task["result"]):
                _event(st, "blocked", worker, f"held up: {e}"[:180], task=task["id"])
            else:
                worker["stats"]["failed"] += 1
                worker["health"] = max(0, int(worker["health"]) - 20)
                _event(st, "failed", worker, f"shift failed: {e}"[:180], task=task["id"])
        why = str(task.get("result") or "")
        said = f"{why} {task.get('report') or ''}"   # the checker's reason and the run's words
        # One task, one strike: its automatic retry or continuation does not add another.
        if (task["status"] == "review" or task["status"] == "failed"
                and not BLOCKER.search(said)) and task["kind"] not in ("retry", "continue") \
                and _living(st, worker["role"]) is worker:
            strike(st, worker, home, task, ("its result failed the check: " if
                                            task["status"] == "review" else "") + why)
        worker["status"] = "idle"
        worker["last_tick"] = _now()
        _audit(home, "shift", by, {"task": task["id"], "role": task["role"],
                                    "result": task["status"]})
        _save(home, st)
        done.append({k: task.get(k) for k in ("id", "role", "objective", "status", "result")})
    reap(st, home, _now())
    review(st, home)
    _save(home, st)
    return {**view_from(st, home), "ran": done}


PACE_DEFAULT_S = 300                       # no finished run yet: a guess, shown as one
JUST_FINISHED_S = 1800


def pace(st: dict[str, Any], now: dt.datetime | None = None) -> dict[str, dict[str, Any]]:
    """Each role's live pace from its real task records (the owner, 2026-12-10: a livelier
    workstation): the running task and how long it has run against her usual run time, what
    she just finished, and how many tasks she finished today. Never invented: no record, no
    number."""
    now = now or dt.datetime.now(dt.UTC)
    today = now.date().isoformat()
    out: dict[str, dict[str, Any]] = {}
    runs: dict[str, list[float]] = {}
    for t in st["tasks"]:
        if t.get("started") and t.get("finished"):
            try:
                secs = (dt.datetime.fromisoformat(t["finished"])
                        - dt.datetime.fromisoformat(t["started"])).total_seconds()
            except ValueError:
                continue
            if secs >= 0:
                runs.setdefault(t["role"], []).append(secs)
    for t in st["tasks"]:
        p = out.setdefault(t["role"], {"done_today": 0, "running": None,
                                       "just_finished": None})
        fin = t.get("finished") or ""
        if t["status"] == "done" and fin[:10] == today:
            p["done_today"] += 1
        if fin and t["status"] in ("done", "review", "failed"):
            try:
                ago = (now - dt.datetime.fromisoformat(fin)).total_seconds()
            except ValueError:
                ago = None
            if ago is not None and 0 <= ago <= JUST_FINISHED_S and (
                    p["just_finished"] is None or ago < p["just_finished"]["ago_s"]):
                p["just_finished"] = {"objective": t["objective"][:160],
                                      "status": t["status"], "ago_s": int(ago)}
        if t["status"] == "running" and t.get("started"):
            try:
                ran = (now - dt.datetime.fromisoformat(t["started"])).total_seconds()
            except ValueError:
                continue
            past = sorted(runs.get(t["role"], []))
            usual = past[len(past) // 2] if past else None
            p["running"] = {"id": t["id"], "elapsed_s": max(0, int(ran)),
                            "usual_s": int(usual) if usual else None,
                            "percent": min(95, int(100 * ran / (usual or PACE_DEFAULT_S)))}
    return out


def view_from(st: dict[str, Any], home: Path) -> dict[str, Any]:
    tasks = [t for t in st["tasks"] if t["status"] in OPEN]
    paces = pace(st)
    cost: dict[str, float] = {}               # model spend per worker since it was hired
    hired = {w["role"]: w.get("hired_at", "") for w in st["workers"]}
    for j in JobStore(home).all():
        role = _role(j.agent)
        if role in hired and (j.updated_at or "") >= hired[role]:
            cost[role] = cost.get(role, 0.0) + float(j.cost_usd or 0)
    for t in tasks:
        t["manager"] = t.get("manager") or {}
    graveyard = [{"id": w["id"], "name": w["name"], "role": w["role"],
                  "generation": w["generation"], "died_at": w.get("died_at"),
                  "cause": w.get("cause"), "stats": w.get("stats")}
                 for w in st["graveyard"][-10:]]
    return {"auto": True, "manager": {
                "name": "Productivity manager", "mode": "autopilot",
                "note": "approves low-risk internal work your autonomy list pre-approves; "
                        "posting, money, legal, keys and deletion keep the owner's approval"},
            "workers": [{"id": w["id"], "name": w["name"], "role": w["role"],
                         "generation": w["generation"], "health": w["health"],
                         "mood": _mood(w["health"]), "status": w["status"],
                         "stats": w["stats"], "last_job": w["last_job"],
                         "record": record(w, cost.get(w["role"], 0.0)),
                         "suspended": w.get("suspended") or {},
                         "strikes": active_strikes(w),
                         "inherited": w.get("inherited") or {},
                         "tasks": [t["id"] for t in tasks if t["role"] == w["role"]],
                         "pace": paces.get(w["role"]) or {"done_today": 0, "running": None,
                                                          "just_finished": None}}
                        for w in st["workers"]],
            "done_today": sum(p["done_today"] for p in paces.values()),
            "tasks": [{"id": t["id"], "role": t["role"], "objective": t["objective"],
                       "kind": t["kind"], "source": t["source"], "state": t["status"],
                       "manager": t.get("manager", {}), "created": t["created"],
                       "deadline": t.get("deadline", ""),
                       "inherited_from": t.get("inherited_from", "")} for t in tasks],
            "graveyard": graveyard,
            "floor": floor(home, st["workers"]),
            "events": st["events"][-20:],
            "outbox": sum(e["kind"] == "delivered" for e in st["events"]),
            "seq": st["seq"]}


def floor(home: Path, workers: list[dict[str, Any]],
          now: dt.datetime | None = None) -> dict[str, Any]:
    """Every department of the operations world as a station, and who stands at which: the
    room is the one the world gives for that AI's latest real job (world.place, world.jarvis),
    so a worker walks only when its job really changes (the owner, 2026-11-21: "all sections
    and AI models have motion when delivering or walking to different stations")."""
    from . import team
    from . import world as WD
    now = now or dt.datetime.now(dt.UTC)
    latest: dict[str, Any] = {}
    for job in JobStore(home).all():
        name = _role(job.agent)
        if name not in latest or (job.updated_at or "") >= (latest[name].updated_at or ""):
            latest[name] = job
    me = WD.jarvis(home, now)
    people = [{"id": "jarvis", "name": "Jarvis", "role": "jarvis", "room": me["room"],
               "state": me["state"], "task": ((me["job"] or {}).get("objective") or "")[:160],
               "model": team.show(home).get("boss"), "mood": "steady", "look": "jarvis"}]
    for w in workers:
        job = latest.get(w["role"])
        room, state = WD.place(w["role"], job, now)
        people.append({"id": w["id"], "name": w["name"], "role": w["role"], "room": room,
                       "state": state, "task": job.objective[:160] if job else "",
                       "model": job.model if job else None, "mood": _mood(w["health"]),
                       "look": WD.look(w["role"])})
    return {"rooms": [{"id": r, "name": n, "who": who} for r, n, who in WD.ROOMS],
            "agents": people}


def view(home: Path | None = None) -> dict[str, Any]:
    home = home or bau_home()
    return view_from(refresh(home), home)


def delivered_unseen(home: Path | None = None) -> list[dict[str, Any]]:
    """Finished work the owner has not looked at yet: done (checked) or waiting for review."""
    st = _load(home or bau_home())
    return [t for t in st["tasks"] if t["status"] in ("done", "review") and not t.get("seen")]


def mark_seen(home: Path, task_id: str, by: str, kept: bool) -> dict[str, Any]:
    """The owner read a delivered piece of work (kept: Accept, else Not now)."""
    if not by.startswith("human:"):
        raise PermissionError("only the owner files delivered work")
    st = _load(home)
    t = next((t for t in st["tasks"] if t["id"] == task_id), None)
    if t is None:
        raise KeyError(task_id)
    t["seen"] = {"by": by, "at": _now(), "kept": bool(kept)}
    if t["status"] == "review":
        # Filed by the owner: no longer open, so the department's next standing task can
        # come (found 2026-11-21: one filed review stopped that department for good).
        t["status"] = "filed"
    _save(home, st)
    _audit(home, "seen", by, {"task": task_id, "kept": bool(kept)})
    return t


def held(home: Path | None = None) -> list[dict[str, Any]]:
    """Work the productivity manager held for the owner. Each becomes a card, so the office
    runs on by itself and stops only at his yes (the owner, 2026-11-21: "other people's AI
    virtual offices can run most tasks, stopping at confirming"). Not: work held only
    because its folder is unapproved (that has its own card), or work about minors."""
    st = _load(home or bau_home())
    out = []
    for t in st["tasks"]:
        why = str((t.get("manager") or {}).get("reason", ""))
        if t["status"] == "waiting_owner" and not why.startswith("agent folder ") \
                and why != "refers to minors" and not MINOR_REFERENCE.search(t["objective"]):
            out.append(t)
    return out


def owner_decide(home: Path, task_id: str, by: str, yes: bool) -> dict[str, Any]:
    """The owner's answer to held work: yes, it runs on the next shift (the agent's own
    gateway still stops at every post, payment or send); no, it is dropped."""
    if not by.startswith("human:"):
        raise PermissionError("only the owner answers held work")
    st = _load(home)
    t = next((t for t in st["tasks"] if t["id"] == task_id), None)
    if t is None or t["status"] != "waiting_owner":
        raise KeyError(f"no held work {task_id}")
    if MINOR_REFERENCE.search(t["objective"]):
        raise PermissionError("refers to minors")
    from . import autonomy
    if yes and autonomy.load(home)["rules"][autonomy.classify(
            t["objective"], str(t.get("kind", "")))]["mode"] == "FORBIDDEN":
        raise PermissionError("forbidden by your autonomy list; change the list first")
    if yes:
        t.update(status="approved", manager={"approved": True, "reason": f"approved by {by}"})
    else:
        t.update(status="declined", finished=_now(), result=f"dropped by {by}")
    _event(st, "approved" if yes else "declined", _living(st, t["role"]),
           f"{'you approved' if yes else 'you dropped'}: {t['objective'][:120]}", task=task_id)
    _save(home, st)
    _audit(home, "owner_decided", by, {"task": task_id, "yes": bool(yes)})
    return t



def _owner_only(by: str) -> None:
    if not str(by).startswith("human:"):
        raise PermissionError("only the owner runs the workstation console")


def _worker_for(st: dict[str, Any], role: str) -> dict[str, Any]:
    w = _living(st, role)
    if w is None:
        raise KeyError(f"no living worker for {role!r}")
    return w


def suspend(home: Path, role: str, by: str, why: str = "") -> dict[str, Any]:
    """The owner stops a worker at once (for example after a security problem): it gets no
    work until restored; its approved tasks go back to the manager, which holds them."""
    _owner_only(by)
    st = refresh(home)
    w = _worker_for(st, role)
    w["suspended"] = {"by": by, "at": _now(), "why": " ".join(why.split())[:300]}
    for t in st["tasks"]:
        if t["role"] == role and t["status"] == "approved":
            t["status"] = "queued"
    review(st, home)
    _event(st, "suspended", w, f"suspended by you: {w['suspended']['why'] or 'no reason'}")
    _save(home, st)
    _audit(home, "suspended", by, {"worker": w["id"], "why": w["suspended"]["why"]})
    return w


def restore(home: Path, role: str, by: str) -> dict[str, Any]:
    """The owner lifts a suspension and clears the worker's strikes (they stay in its log)."""
    _owner_only(by)
    st = refresh(home)
    w = _worker_for(st, role)
    w.pop("suspended", None)
    w.pop("coaching", None)
    w["strikes_cleared"] = _now()
    review(st, home)
    _event(st, "restored", w, "restored by you: strikes cleared")
    _save(home, st)
    _audit(home, "restored", by, {"worker": w["id"]})
    return w


def replace(home: Path, role: str, by: str, why: str = "") -> dict[str, Any]:
    """The owner retires a worker now; a successor inherits its open tasks, as at 0 health."""
    _owner_only(by)
    st = refresh(home)
    w = _worker_for(st, role)
    _retire(st, w, home, _now(), "replaced by the owner" + (f": {why[:200]}" if why else ""))
    review(st, home)
    _save(home, st)
    _audit(home, "replaced", by, {"worker": w["id"], "why": why[:200]})
    return _living(st, role) or {}


def extend(home: Path, task_id: str, hours: int, by: str) -> dict[str, Any]:
    """The owner moves a task's deadline; an expired task is reopened for the manager."""
    _owner_only(by)
    hours = int(hours)
    if not 1 <= hours <= 24 * 90:
        raise ValueError("hours must be between 1 and 2160")
    st = refresh(home)
    t = next((t for t in st["tasks"] if t["id"] == task_id), None)
    if t is None:
        raise KeyError(f"no task {task_id}")
    if t["status"] not in OPEN | {"expired"}:
        raise ValueError(f"task {task_id} is {t['status']}; only open or expired tasks move")
    t["deadline"] = (dt.datetime.now(dt.UTC) + dt.timedelta(hours=hours)
                     ).isoformat(timespec="seconds")
    if t["status"] == "expired":
        t.update(status="queued", finished="", result="", manager={})
    review(st, home)
    _event(st, "extended", _living(st, t["role"]), f"deadline moved by you: {t['objective'][:120]}",
           task=task_id)
    _save(home, st)
    _audit(home, "extended", by, {"task": task_id, "deadline": t["deadline"]})
    return t


def record(worker: dict[str, Any], cost_usd: float = 0.0) -> dict[str, Any]:
    """Its score sheet, from checked outcomes only: experience is 10 per delivered and
    checked task; reliability its checked-work share; reputation that share less 15 per
    active strike. Nothing an agent says about itself moves these numbers."""
    stats = worker.get("stats") or {}
    q = quality(worker)
    strikes = len(active_strikes(worker))
    return {"xp": 10 * int(stats.get("delivered", 0)),
            "delivered": int(stats.get("delivered", 0)), "failed": int(stats.get("failed", 0)),
            "reliability": q, "strikes": strikes,
            "reputation": None if q is None else max(0, q - 15 * strikes),
            "cost_usd": round(cost_usd, 4), "suspended": bool(worker.get("suspended"))}
