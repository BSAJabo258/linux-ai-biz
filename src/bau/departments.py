"""The departments' standing work: each approved agent gets its recurring tasks in its
workstation inbox (src/bau/data/departments.yaml), and the autopilot's shifts run them
(docs/WORKSTATION.md).

A role may have several standing tasks, each with its own `every_hours` (the owner,
2026-12-10: the floor should always be busy). A worker holds at most MAX_OPEN of them at a
time. A job whose last result still waits for the owner is not given out again, and with
MAX_WAITING of hers waiting she gets nothing new, so cards never pile up in the Inbox; until
2026-12-31 a single waiting card stopped all of a worker's other jobs.

Nothing here approves anything: the owner approves each agent folder, and the productivity
manager (workstation.manager_review) reviews every task as before."""

from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Any

import yaml

from .home import shipped_data

MAX_OPEN = 2                    # standing tasks one worker holds at once
MAX_WAITING = 3                 # results of hers waiting for the owner before she pauses
OUTSIDE_RETRY_HOURS = 1         # a job an outside failure stopped is tried again this soon
OWNERS_TURN = {"waiting_owner", "review"}


def standing() -> list[dict[str, Any]]:
    return yaml.safe_load((shipped_data() / "departments.yaml").read_text()) or []


def _is_standing(t: dict[str, Any]) -> bool:
    return t.get("source", "").endswith("(standing)")


def _last(tasks: list[dict[str, Any]], d: dict[str, Any]) -> str:
    """When this standing job was last given out ("" if never)."""
    return max((t["created"] for t in tasks if t["objective"] == d["objective"]), default="")


def _waiting(tasks: list[dict[str, Any]]) -> int:
    return sum(t["status"] in OWNERS_TURN for t in tasks)


def _wait_hours(same: list[dict[str, Any]], d: dict[str, Any]) -> float:
    """Hours before this standing job is given out again. When its last run failed because of
    something outside the worker (Z.ai busy, the network down), an hour, not its usual clock
    (the owner, 2026-12-20: "still no agents working or moving about" after a day of Z.ai
    outages left every worker idle until the next day)."""
    from . import workstation as W
    every = float(d.get("every_hours", 24))
    last = max(same, key=lambda t: t["created"], default=None)
    if last and last["status"] == "failed" and W._outside(str(last.get("result") or "")):
        return min(every, OUTSIDE_RETRY_HOURS)
    return every


def due(home: Path, now: dt.datetime | None = None) -> list[dict[str, Any]]:
    """Put each department's standing tasks in its inbox when they are due. Returns them."""
    from . import workstation as W
    now = now or dt.datetime.now(dt.UTC)
    st = W.refresh(home)
    roles: dict[str, list[dict[str, Any]]] = {}
    for d in standing():
        roles.setdefault(d["role"], []).append(d)
    made = []
    for role, entries in roles.items():
        if W._approval(role, home)[0] != "approved":
            continue                       # the owner's approval card comes first
        mine = [t for t in st["tasks"] if t["role"] == role and _is_standing(t)]
        if _waiting(mine) >= MAX_WAITING:
            continue                       # the owner's turn first: no pile of cards
        open_n = sum(t["status"] in W.OPEN - OWNERS_TURN for t in mine)

        for d in sorted(entries, key=lambda d, m=mine: _last(m, d)):  # longest-waiting first
            if open_n >= MAX_OPEN:
                break
            same = [t for t in mine if t["objective"] == d["objective"]]
            if any(t["status"] in W.OPEN for t in same):
                continue                   # on her desk already, or its result is with the owner
            when = _last(mine, d)
            if when and now - dt.datetime.fromisoformat(when) < dt.timedelta(
                    hours=_wait_hours(same, d)):
                continue
            try:
                t = W.assign(home, role, d["objective"], "process:autopilot",
                             kind=d["kind"], source_note="(standing)")
            except (KeyError, ValueError):
                break                      # no worker for this role yet
            made.append(t)
            open_n += t["status"] not in OWNERS_TURN      # on probation it waits for the owner
            st = W.refresh(home)
            mine = [t for t in st["tasks"] if t["role"] == role and _is_standing(t)]
            if _waiting(mine) >= MAX_WAITING:
                break
    return made
