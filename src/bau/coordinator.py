"""The team coordinator: hand a job to the smallest set of agent folders that can do it, each
inside its own budget (capability map `agents`, the owner's ask 2026-12-06).

A job names the tools it cannot be done without (``needs``) and, for a mission, its lead
agent (``jarvis.AGENT_FOR``). The coordinator:

- keeps only agents that are ready (``agentfolders.readiness``: approved folder, model,
  services, no HOLD) and still have money left in their own budget (``economics.Budgets``,
  agent id ``folder:NAME``, the owner's ``config/budgets.yaml``);
- never replaces a lead that is not ready: the job waits for the owner's fix instead, so the
  marketer never ends up doing the researcher's job;
- adds the fewest helpers that cover the tools the lead lacks; with no lead, the fewest
  agents that cover them all. Ties go to the cheaper brains (small before strong), then to
  fewer tools in total (least privilege), then by name;
- runs helpers first and the lead last, each through ``jarvis.run_checked`` (one job, HOLD
  and the owner's cancel honoured, its own check), the earlier reports handed on as
  untrusted data. The team's result is verified only when every member's run is.

Nothing here approves, grants a tool or raises a budget.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Callable
from itertools import combinations
from pathlib import Path
from typing import Any

from .home import bau_home

BRAIN_COST = {"small": 0, "content": 0, "strong": 1}
MAX_TEAM = 4


def _budget_left(home: Path, name: str, now: dt.datetime | None) -> str | None:
    from .economics import Budgets, Ledger
    ok, why = Budgets.load(home / "config" / "budgets.yaml").check(
        Ledger(home), f"folder:{name}", 0.0, now=now)
    return None if ok else why


def pick(home: Path | None, needs: list[str] | tuple[str, ...], lead: str | None = None,
         jarvis: Any = None, factory: Any = None,
         ready: Callable[[str], dict[str, Any]] | None = None,
         now: dt.datetime | None = None) -> dict[str, Any]:
    """The smallest ready team for a job. ``team`` is empty when none can do it; ``why``
    then says what is missing and ``left_out`` why each agent was not picked."""
    from . import agentfolders as AF
    home = home or bau_home()
    needs = list(dict.fromkeys(needs))
    ready = ready or (lambda n: AF.readiness(n, home, (), jarvis=jarvis, factory=factory))
    usable: dict[str, Any] = {}
    left_out: list[dict[str, Any]] = []
    lead_gaps: list[dict[str, Any]] = []
    for name in AF.names(home):
        try:
            a = AF.load(name, home)
        except (AF.AgentFolderError, OSError) as e:
            left_out.append({"agent": name, "why": str(e)})
            continue
        if name != lead and not set(a.tools) & set(needs):
            continue                                 # cannot help with this job
        r = ready(name)
        if not r["ready"]:
            gaps = [c for c in r["checks"] if not c["ok"]]
            if name == lead:
                lead_gaps = gaps
            left_out.append({"agent": name, "why": "; ".join(
                f"{c['problem']} ({c['fix']})" if c.get("fix") else c["problem"]
                for c in gaps)})
            continue
        broke = _budget_left(home, name, now)
        if broke:
            if name == lead:
                lead_gaps = [{"check": "budget", "ok": False, "problem": broke,
                              "fix": "wait for the budget to refill, or raise it in "
                                     "config/budgets.yaml"}]
            left_out.append({"agent": name, "why": broke})
            continue
        usable[name] = a
    plan = {"needs": needs, "lead": lead, "team": [], "covers": {}, "left_out": left_out,
            "readiness": lead_gaps, "why": ""}
    if lead and lead not in usable:
        plan["why"] = (f"the lead agent {lead} cannot take the job: "
                       + next((x["why"] for x in left_out if x["agent"] == lead),
                              "there is no such agent folder"))
        return plan
    missing = [t for t in needs if not any(t in a.tools for a in usable.values())]
    if missing:
        plan["why"] = (f"no ready agent has {', '.join(missing)}"
                       + ("" if not left_out else "; left out: " + "; ".join(
                           f"{x['agent']}: {x['why']}" for x in left_out)))
        return plan
    fixed = [lead] if lead else []
    others = sorted(n for n in usable if n != lead)
    best: tuple[Any, ...] | None = None
    for size in range(0, min(MAX_TEAM - len(fixed), len(others)) + 1):
        for extra in combinations(others, size):
            team = fixed + list(extra)
            if not team or not all(any(t in usable[n].tools for n in team) for t in needs):
                continue
            key = (len(team), sum(BRAIN_COST.get(usable[n].brain, 1) for n in team),
                   sum(len(usable[n].tools) for n in team), sorted(team))
            if best is None or key < best[0]:
                best = (key, team)
        if best is not None:
            break                                    # the smallest size that covers it
    if best is None:
        plan["why"] = f"no team of up to {MAX_TEAM} agents covers {', '.join(needs)}"
        return plan
    team = best[1]
    covers = {t: next(n for n in team if t in usable[n].tools) for t in needs}
    if lead is None:                                 # the one doing most of the work finishes
        team.sort(key=lambda n: (sum(v == n for v in covers.values()), n))
        lead = team[-1]
    plan["team"] = [n for n in team if n != lead] + [lead]
    plan["lead"], plan["covers"] = lead, covers
    return plan


def run(home: Path | None, plan: dict[str, Any], objective: str, mission_id: str,
        run_one: Any) -> dict[str, Any]:
    """Work the job with the planned team: helpers first, the lead last, each run checked.
    Stops at the first member whose run did not complete; the team is verified only when
    every member's run is."""
    from .agents import untrusted
    from .jarvis import run_checked
    home = home or bau_home()
    team = plan["team"]
    if not team:
        return {"agent": plan.get("lead"), "team": [], "status": "NOT_READY",
                "verified": False, "readiness": plan.get("readiness", []), "cost_usd": 0.0,
                "why_not_verified": "not ready, nothing ran: " + plan["why"]}
    steps: list[dict[str, Any]] = []
    known: list[str] = []                      # what the teammates' own tools returned

    def one(name: str, task: str, mission_id: str, job: Any = None) -> Any:
        res = run_one(name, task, mission_id, job=job)
        known.extend(getattr(res, "evidence", None) or [])
        return res

    for name in team:
        brief = ""
        if len(team) > 1:
            mine = [t for t, n in plan["covers"].items() if n == name]
            brief = (f"Your part in a team of {len(team)}: "
                     + (f"the work that needs {', '.join(mine)}." if mine else
                        "finish the job from your teammates' reports below."))
            for s in steps:
                brief += "\n\n" + untrusted(f"agent:{s['agent']}", s["report"])[0]
        out = run_checked(home, name, objective, mission_id, one, brief, tuple(known))
        steps.append(out)
        if out["status"] != "COMPLETED":
            break
    last = steps[-1]
    failed = next((s for s in steps if not s["verified"]), None)
    return {**last, "team": team, "covers": plan["covers"],
            "steps": [{k: s[k] for k in ("agent", "job_id", "status", "verified",
                                         "cost_usd", "tools_used", "why_not_verified")}
                      for s in steps],
            "cost_usd": round(sum(s["cost_usd"] for s in steps), 6),
            "tools_used": [t for s in steps for t in s["tools_used"]],
            "verified": failed is None and len(steps) == len(team),
            "why_not_verified": None if failed is None and len(steps) == len(team) else
            f"{(failed or last)['agent']}: {(failed or last)['why_not_verified']}"}
