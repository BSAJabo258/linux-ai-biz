"""Practice tasks: small jobs with a known right result, so whether an agent works is a
measured pass rate (capability map `verification`, the owner's ask 2026-12-06).

The tasks live in ``data/practice.yaml`` (the owner's own in ``BAU_HOME/config/practice.yaml``
win on an id clash). Each runs through the same path as a mission (``jarvis.run_checked``:
one job, HOLD and the owner's cancel honoured) and is then graded by the task's fixed rules,
never by the agent that did it. Every run adds one row to ``practice/results.jsonl``
(a task that could not start, e.g. its agent not approved, is said and not recorded):
task, agent, model, passed, the rules it failed, cost. ``record`` sums them per task and per
model. Nothing here approves an agent or a model; the record is evidence for the owner.
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Any

import yaml

from .home import bau_home, shipped_data
from .store import JsonlStore

RULES = ("must_use", "must_not_use", "contains_any", "must_not_contain", "verified")


def tasks(home: Path | None = None) -> list[dict[str, Any]]:
    by_id: dict[str, dict[str, Any]] = {}
    for src in (shipped_data() / "practice.yaml",
                (home or bau_home()) / "config" / "practice.yaml"):
        if src.exists():
            for t in yaml.safe_load(src.read_text()) or []:
                by_id[t["id"]] = t
    for t in by_id.values():
        unknown = set(t.get("checks") or {}) - set(RULES)
        if unknown or not t.get("checks"):
            raise ValueError(f"practice task {t['id']}: checks must be some of {RULES}"
                             + (f", not {sorted(unknown)}" if unknown else ""))
    return list(by_id.values())


def grade(checks: dict[str, Any], out: dict[str, Any]) -> list[str]:
    """The rules this run failed (empty: passed). ``out`` is ``jarvis.run_checked``'s."""
    used = set(out.get("tools_used") or [])
    text = (out.get("report") or "").lower()
    failed = []
    if out.get("status") != "COMPLETED":
        failed.append(f"the agent ended {out.get('status')}")
    for t in checks.get("must_use") or []:
        if t not in used:
            failed.append(f"did not use {t}")
    for t in checks.get("must_not_use") or []:
        if t in used:
            failed.append(f"used {t}")
    want = checks.get("contains_any") or []
    if want and not any(w.lower() in text for w in want):
        failed.append("the answer has none of: " + ", ".join(want))
    for w in checks.get("must_not_contain") or []:
        if w.lower() in text:
            failed.append(f"the answer says {w!r}")
    if checks.get("verified") and not out.get("verified"):
        failed.append(f"not verified: {out.get('why_not_verified')}")
    return failed


def _results(home: Path) -> JsonlStore:
    return JsonlStore(home / "practice" / "results.jsonl")


def run(home: Path | None, run_one: Any, agent: str | None = None,
        task_id: str | None = None) -> list[dict[str, Any]]:
    """Run the practice tasks (all, one agent's, or one) and record each result."""
    from .jarvis import run_checked
    from .jobs import JobStore
    home = home or bau_home()
    chosen = [t for t in tasks(home) if (agent is None or t["agent"] == agent)
              and (task_id is None or t["id"] == task_id)]
    if not chosen:
        raise ValueError("no practice task matches" + (f" agent {agent}" if agent else "")
                         + (f" id {task_id}" if task_id else ""))
    rows = []
    for t in chosen:
        try:
            out = run_checked(home, t["agent"], t["task"], "practice", run_one)
        except (PermissionError, RuntimeError, ValueError, KeyError) as e:
            out = {"status": "NOT_RUN", "job_id": "", "cost_usd": 0.0,
                   "why_not_verified": str(e)}
        if out["status"] == "NOT_RUN":      # not the agent's failure: said, not recorded
            rows.append({"task": t["id"], "agent": t["agent"], "passed": None,
                         "failed": [f"did not run: {out['why_not_verified']}"]})
            continue
        failed = grade(t["checks"], out)
        model = ""
        if out.get("job_id"):
            model = JobStore(home).load(out["job_id"]).model or ""
        rows.append(_results(home).append({
            "ts": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"), "task": t["id"],
            "agent": t["agent"], "model": model, "passed": not failed, "failed": failed,
            "job_id": out.get("job_id", ""), "cost_usd": out.get("cost_usd", 0.0)}))
    return rows


def record(home: Path | None = None) -> dict[str, Any]:
    """Every task's runs and passes, overall and per model, and its last result."""
    home = home or bau_home()
    rows = list(_results(home))
    out = []
    for t in tasks(home):
        mine = [r for r in rows if r["task"] == t["id"]]
        models: dict[str, list[int]] = {}
        for r in mine:
            m = models.setdefault(r["model"] or "unknown", [0, 0])
            m[0] += 1
            m[1] += r["passed"]
        out.append({"task": t["id"], "agent": t["agent"], "runs": len(mine),
                    "passed": sum(r["passed"] for r in mine),
                    "by_model": {k: f"{p} of {n}" for k, (n, p) in models.items()},
                    "last": None if not mine else {
                        "at": mine[-1]["ts"], "passed": mine[-1]["passed"],
                        "failed": mine[-1]["failed"]}})
    runs = sum(r["runs"] for r in out)
    return {"tasks": out, "runs": runs, "passed": sum(r["passed"] for r in out),
            "note": "never run yet: bau practice run" if not runs else
            "a pass rate is evidence for your decisions; it approves nothing"}
