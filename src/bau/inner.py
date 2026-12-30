"""Jarvis's inner loop: he looks at everything, notices what matters, and picks his next step
(docs/INNER-LOOP.md).

The owner's ask (2026-12-14): Jarvis should run more like a mind of his own. The hands were
already there (the autopilot's queue, the workstation floor, the governor's watch); nothing
looked at all of it at once. Each tick here does four things:

  observe   read the autopilot, the floor, the governor and the missions. Read only.
  notice    rank what matters: a HOLD, findings that need the owner, cards waiting more than
            a day, workers on probation, stalled missions, a paused autopilot, what got done.
  decide    when nothing waits anywhere, queue one piece of research toward the compass goal
            looked at least lately. Research is the autopilot's GO lane; at most
            MAX_ACTS_PER_DAY a day. Nothing here posts, spends, sends, deletes or approves.
  journal   every tick goes to inner/journal.jsonl and the audit chain. The top new thought is
            what Jarvis says on his screen; the same thought is not said again for SAY_AGAIN_H.

Only the owner turns it off or on (``by`` must be ``human:``). It runs after every autopilot
run (bau-autopilot.timer, every 30 minutes) and needs no model, so it works offline and on
the laptop's 8 GB.
"""

from __future__ import annotations

import datetime as dt
import json
import secrets
from pathlib import Path
from typing import Any

from .audit import AuditLog
from .home import atomic_write_json

MIN_GAP_MIN = 10          # a second tick sooner than this does nothing (unless forced)
SAY_AGAIN_H = 6           # the same thought is not said twice inside this
MAX_ACTS_PER_DAY = 6      # research queued by the loop itself, per day
OWNER_WAIT_H = 24         # work waiting on the owner longer than this is worth a word
FLOOR_FAILS = 3           # this many floor failures in a day is worth a word
JOURNAL_KEEP = 500        # lines kept when the journal is trimmed
STALLED = {"PAUSED", "BLOCKED", "NEEDS_REVIEW", "FAILED"}
ACTOR = "jarvis:inner"


# ------------------------------------------------------------------ files
def _dir(home: Path) -> Path:
    return home / "inner"


def _now(now: dt.datetime | None = None) -> dt.datetime:
    return now or dt.datetime.now(dt.UTC)


def _ts(s: str) -> dt.datetime | None:
    try:
        t = dt.datetime.fromisoformat(s)
    except (TypeError, ValueError):
        return None
    return t if t.tzinfo else t.replace(tzinfo=dt.UTC)


def _load(home: Path) -> dict[str, Any]:
    try:
        st = json.loads((_dir(home) / "state.json").read_text())
    except (OSError, ValueError):
        st = {}
    base: dict[str, Any] = {"on": True, "last_at": "", "said": {}, "acts": [], "seen": {},
                            "researched": {}}
    base.update(st if isinstance(st, dict) else {})
    return base


def _save(home: Path, st: dict[str, Any]) -> None:
    atomic_write_json(_dir(home) / "state.json", st)


def _audit(home: Path, event: str, who: str, data: dict[str, Any]) -> None:
    AuditLog(home / "audit" / "chain.jsonl").append(f"inner.{event}", who, data)


def set_on(home: Path, on: bool, by: str) -> dict[str, Any]:
    """The owner's switch. No model or agent has a tool for it."""
    if not by.startswith("human:"):
        raise PermissionError("only the owner turns Jarvis's inner loop on or off")
    st = _load(home)
    st["on"] = bool(on)
    _save(home, st)
    _audit(home, "switched", by, {"on": st["on"]})
    return status(home)


# ------------------------------------------------------------------ observe
def observe(home: Path, now: dt.datetime | None = None) -> dict[str, Any]:
    """Everything the loop looks at, read from the real stores. A store that cannot be read
    is reported as unreadable, never guessed."""
    now = _now(now)
    day_ago = (now - dt.timedelta(hours=24)).isoformat()
    snap: dict[str, Any] = {"at": now.isoformat(timespec="seconds"), "unreadable": []}

    try:
        from . import autopilot as A
        ap = A._load(home)
        tasks = ap["tasks"]
        snap["autopilot"] = {
            "paused": bool(ap.get("paused")), "focus": ap.get("focus", ""),
            "queued": sum(t["state"] == "queued" for t in tasks),
            "running": sum(t["state"] == "running" for t in tasks),
            "questions": [t["title"] for t in tasks if t["state"] == "waiting_owner"],
            "done_24h": sum(t["state"] == "done" and (t.get("finished") or "") >= day_ago
                            for t in tasks),
            "failed_24h": sum(t["state"] == "failed" and (t.get("finished") or "") >= day_ago
                              for t in tasks)}
    except Exception:  # noqa: BLE001 - one unreadable store must not stop the others
        snap["unreadable"].append("autopilot")

    try:
        from . import workstation as W
        ws = W._load(home)
        owners = [t for t in ws["tasks"] if t["status"] in ("waiting_owner", "review")]
        waited = []
        for t in owners:
            c = _ts(t.get("created", ""))
            if c is not None:
                waited.append(((now - c).total_seconds() / 3600, t["objective"][:120]))
        waited.sort(reverse=True)
        snap["floor"] = {
            "workers": len(ws["workers"]),
            "probation": [w["name"] for w in ws["workers"]
                          if len(W.active_strikes(w, now)) == 2 and not w.get("suspended")],
            "suspended": [w["name"] for w in ws["workers"] if w.get("suspended")],
            "open": sum(t["status"] in ("queued", "approved", "running") for t in ws["tasks"]),
            "owners_turn": len(owners),
            "oldest_wait_h": round(waited[0][0], 1) if waited else 0.0,
            "oldest_wait": waited[0][1] if waited else "",
            "done_24h": sum(t["status"] == "done" and (t.get("finished") or "") >= day_ago
                            for t in ws["tasks"]),
            "failed_24h": sum(t["status"] == "failed" and (t.get("finished") or "") >= day_ago
                              for t in ws["tasks"])}
    except Exception:  # noqa: BLE001
        snap["unreadable"].append("floor")

    try:
        from .governor import Governor, hold_reason
        g = {"hold": hold_reason(home), "needs_you": []}
        if (home / "governor").exists():
            g["needs_you"] = [f["subject"] for f in Governor(home).open_findings()
                              if f["severity"] in ("ACTION", "CRITICAL") and not f.get("remedy")]
        snap["governor"] = g
    except Exception:  # noqa: BLE001
        snap["unreadable"].append("governor")

    try:
        from .jarvis import _latest, _mission
        stalled = []
        for row in _latest(home).values():
            m = _mission(row)
            if m.status in STALLED:
                stalled.append({"id": m.mission_id, "objective": m.objective[:120],
                                "status": m.status})
        snap["missions"] = {"stalled": stalled}
    except Exception:  # noqa: BLE001
        snap["unreadable"].append("missions")
    return snap


# ------------------------------------------------------------------ notice
def _plural(n: int, word: str) -> str:
    return f"{n} {word}{'s' * (n != 1)}"


def notice(snap: dict[str, Any]) -> list[dict[str, Any]]:
    """What matters in a snapshot, most important first. Each has a stable key (so the same
    thing is not said over and over) and the words Jarvis would say."""
    out: list[dict[str, Any]] = []

    def add(key: str, weight: int, say: str) -> None:
        out.append({"key": key, "weight": weight, "say": say})

    g, ap, fl = snap.get("governor") or {}, snap.get("autopilot") or {}, snap.get("floor") or {}
    if g.get("hold"):
        add("hold", 100, f"BAU is on HOLD ({g['hold']}). Only read-only work runs until you "
                         "lift it.")
    if g.get("needs_you"):
        n = len(g["needs_you"])
        add("governor:" + "|".join(sorted(g["needs_you"]))[:200], 80,
            f"The governor has {_plural(n, 'finding')} that need{'s' * (n == 1)} you: "
            f"{g['needs_you'][0]}" + (" and more." if n > 1 else "."))
    if fl.get("owners_turn") and fl.get("oldest_wait_h", 0) >= OWNER_WAIT_H:
        add(f"owners_turn:{fl['owners_turn']}", 70,
            f"{_plural(fl['owners_turn'], 'task')} on the floor wait on your yes; the oldest "
            f"has waited {int(fl['oldest_wait_h'])} hours: {fl['oldest_wait']}")
    if ap.get("questions"):
        n = len(ap["questions"])
        add(f"questions:{n}", 60, f"I have {_plural(n, 'question')} for you. The first: "
                                  f"{ap['questions'][0]}")
    for name in fl.get("probation", []):
        add(f"probation:{name}", 50, f"{name} is on probation after 2 strikes, so each of "
                                     "her tasks waits for your yes. One more and she retires.")
    if fl.get("failed_24h", 0) >= FLOOR_FAILS:
        add(f"floor_fails:{fl['failed_24h']}", 45,
            f"{_plural(fl['failed_24h'], 'floor task')} failed in the last day. Worth a look "
            "on the workstation.")
    for m in (snap.get("missions") or {}).get("stalled", [])[:3]:
        add(f"mission:{m['id']}:{m['status']}", 40,
            f"Mission {m['id']} is {m['status'].lower().replace('_', ' ')}: {m['objective']}")
    if ap.get("paused"):
        add("paused", 30, "The autopilot is paused, so I'm not starting new work. Say "
                          "\"resume\" when you want me working again.")
    if snap.get("unreadable"):
        add("unreadable:" + ",".join(snap["unreadable"]), 25,
            "I couldn't read: " + ", ".join(snap["unreadable"]) + ".")
    done = ap.get("done_24h", 0) + fl.get("done_24h", 0)
    if done:
        add(f"done:{done}", 10, f"In the last day, {_plural(done, 'job')} got done.")
    out.sort(key=lambda x: -x["weight"])
    return out


def idle(snap: dict[str, Any]) -> bool:
    """Nothing queued, running or waiting anywhere, and nothing stopping new work."""
    ap, fl = snap.get("autopilot"), snap.get("floor")
    if ap is None or fl is None or snap.get("unreadable"):
        return False
    if (snap.get("governor") or {}).get("hold") or ap["paused"]:
        return False
    return not (ap["queued"] or ap["running"] or ap["questions"] or fl["open"]
                or fl["owners_turn"])


# ------------------------------------------------------------------ decide
def _compass(home: Path) -> dict[str, Any]:
    from .autopilot import compass
    return compass(home) or {}


def pick_research(home: Path, st: dict[str, Any], snap: dict[str, Any]) -> str | None:
    """The owner's focus if he set one, else the compass goal researched least lately,
    heaviest first. Returns a search query."""
    focus = ((snap.get("autopilot") or {}).get("focus") or "").strip()
    if focus:
        return focus[:120]
    goals = [g for g in _compass(home).get("goals", []) if g.get("words")]
    if not goals:
        return None
    from . import autopilot as A
    from .self_memory import declined_before
    turned_down = {t["title"] for t in A._load(home)["tasks"]
                   if t["state"] in ("skipped", "declined")}
    goals = [g for g in goals if f"look into {_query(g)}" not in turned_down
             and not declined_before(home, _query(g))]     # what the owner said no to
    if not goals:
        return None
    done = st.get("researched", {})
    g = min(goals, key=lambda g: (done.get(g["name"], ""), -int(g.get("weight", 1))))
    return _query(g)


def _query(goal: dict[str, Any]) -> str:
    return f"{' '.join(goal['words'][:3])} open source"


def _acts_today(st: dict[str, Any], now: dt.datetime) -> int:
    day = now.date().isoformat()
    return sum(1 for a in st.get("acts", []) if a[:10] == day)


def decide(home: Path, st: dict[str, Any], snap: dict[str, Any],
           now: dt.datetime) -> dict[str, Any] | None:
    if not idle(snap) or _acts_today(st, now) >= MAX_ACTS_PER_DAY:
        return None
    query = pick_research(home, st, snap)
    if not query:
        return None
    from . import autopilot as A
    t = A.add(home, "research", f"look into {query}", {"query": query},
              source="jarvis (inner loop)")
    if t is None:
        return None
    goal = next((g["name"] for g in _compass(home).get("goals", [])
                 if query.startswith(" ".join(g.get("words", [])[:3]))), None)
    if goal:
        st.setdefault("researched", {})[goal] = now.isoformat(timespec="seconds")
    st.setdefault("acts", []).append(now.isoformat(timespec="seconds"))
    st["acts"] = st["acts"][-50:]
    return {"queued": t["id"], "kind": "research", "query": query,
            "say": f"Nothing was waiting, so I queued research: {query}."}


# ------------------------------------------------------------------ the tick
def _journal(home: Path, entry: dict[str, Any]) -> None:
    p = _dir(home) / "journal.jsonl"
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a") as fh:
        fh.write(json.dumps(entry, default=str) + "\n")
    lines = p.read_text().splitlines()
    if len(lines) > 2 * JOURNAL_KEEP:
        p.write_text("\n".join(lines[-JOURNAL_KEEP:]) + "\n")


def tick(home: Path, now: dt.datetime | None = None, force: bool = False
         ) -> dict[str, Any] | None:
    """One look around. None when switched off, or (unless forced) too soon after the last."""
    now = _now(now)
    st = _load(home)
    if not st["on"]:
        return None
    last = _ts(st.get("last_at", ""))
    if not force and last is not None and now - last < dt.timedelta(minutes=MIN_GAP_MIN):
        return None
    day_before = st.get("last_at", "")[:10]
    if day_before and day_before < now.date().isoformat() and \
            st.get("summarized", "") < day_before:          # his day, once, into memory
        from .self_memory import summarize_day
        try:
            summarize_day(home, day_before, journal(home, JOURNAL_KEEP))
        except Exception:  # noqa: BLE001 - memory must never stop a look
            pass
        st["summarized"] = day_before
    snap = observe(home, now)
    noticed = notice(snap)
    did = decide(home, st, snap, now)
    # What to say: the action first (it is news), else the weightiest thing not said lately.
    said = st.get("said", {})
    cutoff = (now - dt.timedelta(hours=SAY_AGAIN_H)).isoformat()
    fresh = [n for n in noticed if said.get(n["key"], "") < cutoff]
    say = did["say"] if did else (fresh[0]["say"] if fresh else "")
    if not did and fresh:
        said[fresh[0]["key"]] = now.isoformat(timespec="seconds")
    st["said"] = {k: v for k, v in said.items() if v >= cutoff}
    st["last_at"] = now.isoformat(timespec="seconds")
    entry = {"id": "th_" + secrets.token_hex(4), "at": st["last_at"],
             "noticed": [{"key": n["key"], "weight": n["weight"]} for n in noticed],
             "did": did, "say": say, "idle": idle(snap),
             "saw": {k: snap.get(k) for k in ("autopilot", "floor", "governor")}}
    _save(home, st)
    _journal(home, entry)
    _audit(home, "acted" if did else "thought", ACTOR,
           {"id": entry["id"], "noticed": len(noticed), "said": bool(say),
            **({"queued": did["queued"]} if did else {})})
    return entry


# ------------------------------------------------------------------ reading it
def journal(home: Path, n: int = 20) -> list[dict[str, Any]]:
    p = _dir(home) / "journal.jsonl"
    if not p.exists():
        return []
    out = []
    for line in p.read_text().splitlines()[-n:]:
        try:
            out.append(json.loads(line))
        except ValueError:
            continue
    return out


def latest_thought(home: Path, hours: float = 12, now: dt.datetime | None = None
                   ) -> dict[str, Any] | None:
    """The newest thought worth saying, if it is recent: what Jarvis's screen shows."""
    cutoff = (_now(now) - dt.timedelta(hours=hours)).isoformat()
    for e in reversed(journal(home, 50)):
        if e.get("at", "") < cutoff:
            return None
        if e.get("say"):
            return {"id": e["id"], "at": e["at"], "say": e["say"]}
    return None


def status(home: Path) -> dict[str, Any]:
    st = _load(home)
    now = _now()
    return {"on": st["on"], "last_at": st.get("last_at") or None,
            "acts_today": _acts_today(st, now), "max_acts_per_day": MAX_ACTS_PER_DAY,
            "thought": latest_thought(home, now=now)}


def explain(home: Path) -> str:
    """Plain words for the owner: what Jarvis is noticing right now (no tick is recorded)."""
    snap = observe(home)
    noticed = notice(snap)
    lines = [n["say"] for n in noticed[:5]] or ["Nothing needs you right now."]
    if idle(snap):
        lines.append("Nothing is waiting anywhere; on my next look I'll queue research.")
    return "\n".join(lines)

