"""The owner's autonomy list: what the workstation's productivity manager may approve alone.

The owner's ask (2026-12-03): "there should be a list of autonomy ... some things don't need
me, only certain things. As long as I set the first parameters and already know the quality
factor ... I have a manager in place." Each kind of work has one of three settings:

  PRE_APPROVED  the manager approves it without a card, inside the owner's limits
  ASK_ME        it waits on a card (Jarvis, the workstation, the tablet)
  FORBIDDEN     it is refused; no card is made, so nothing can let it through

Limits on a PRE_APPROVED row: how many a day, the worker's lowest verified-work share
(``min_quality``), which agents, and a deadline for the task. Anything past a limit is not
refused: it falls back to ASK_ME, so the owner sees it.

Hard rules sit above the list and no setting changes them: anything about minors is
FORBIDDEN; money leaving, credentials, purchases, deletion, installs and signing can only be
ASK_ME or FORBIDDEN (money out still needs the laptop's signed ``bau approve``). The manager
decides only whether a task may *start*: every tool the agent then calls still goes through
the gateway, which stops at every post, payment and send exactly as before. Pre-approved
posting stays the owner's existing switches (Fanvue autopost, fan-chat auto-send).

Only the owner sets the list (``by`` must be ``human:``); no model or agent gets a tool for
it. Every change and every manager decision is written to the audit chain.
"""

from __future__ import annotations

import datetime as dt
import json
import re
from pathlib import Path
from typing import Any

from .home import atomic_write_json, bau_home
from .virtual_creator import MINOR_REFERENCE

MODES = ("PRE_APPROVED", "ASK_ME", "FORBIDDEN")
MAX_HISTORY = 200

# Hard rules: never PRE_APPROVED, whatever the list says. Checked in this order.
# The categories split the manager's own word list (workstation.EXTERNAL) and add no word
# to it, so nothing that runs today is held because of this list.
PROTECTED: dict[str, tuple[str, re.Pattern[str]]] = {
    "payments": ("Payments and money leaving accounts",
                 re.compile(r"\b(pay|money|transfer)\b", re.I)),
    "credentials": ("Passwords, credentials and API keys",
                    re.compile(r"\b(password|api.?key)\b", re.I)),
    "purchases": ("Purchases and financial commitments",
                  re.compile(r"\b(spend|buy|purchase|trade)\b", re.I)),
    "deletion": ("Deleting things", re.compile(r"\b(delete|remove)\b", re.I)),
    "installs": ("Installing or deploying software", re.compile(r"\b(deploy|install)\b", re.I)),
    "signing": ("Signing or approving agreements", re.compile(r"\b(sign|approve)\b", re.I)),
}
# Outside effects that are not protected but still reach the world: the gateway asks at every
# one of them, so the manager can only send them on (ASK_ME) or refuse them.
OUTSIDE: dict[str, tuple[str, re.Pattern[str]]] = {
    "publishing": ("Posting, publishing, uploading",
                   re.compile(r"\b(post|publish|upload)\b", re.I)),
    "messages": ("Sending email or messages", re.compile(r"\b(send|email|sms)\b", re.I)),
}
# Internal work by its kind (the workstation's LOW_RISK kinds).
INTERNAL: dict[str, tuple[str, tuple[str, ...]]] = {
    "research": ("Research", ("research",)),
    "draft": ("Drafts", ("draft",)),
    "review": ("Reviews", ("review",)),
    "organise": ("Organising", ("organise", "organize")),
    "fix_test": ("Fixes and tests", ("fix", "test")),
    "retry": ("Retries and continuing a job", ("retry", "continue")),
}


def categories() -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for cid, (name, kinds) in INTERNAL.items():
        out[cid] = {"name": name, "group": "internal", "modes": list(MODES),
                    "default": "PRE_APPROVED", "kinds": list(kinds)}
    for cid, (name, _rx) in OUTSIDE.items():
        out[cid] = {"name": name, "group": "outside", "modes": ["ASK_ME", "FORBIDDEN"],
                    "default": "ASK_ME"}
    for cid, (name, _rx) in PROTECTED.items():
        out[cid] = {"name": name, "group": "protected", "modes": ["ASK_ME", "FORBIDDEN"],
                    "default": "ASK_ME"}
    out["minors"] = {"name": "Anything involving minors", "group": "protected",
                     "modes": ["FORBIDDEN"], "default": "FORBIDDEN"}
    out["other"] = {"name": "Anything else", "group": "outside", "modes": ["ASK_ME",
                    "FORBIDDEN"], "default": "ASK_ME"}
    return out


def _path(home: Path) -> Path:
    return home / "autonomy" / "policy.json"


def _blank(cid: str, cat: dict[str, Any]) -> dict[str, Any]:
    return {"mode": cat["default"], "daily_limit": None, "min_quality": None,
            "agents": [], "deadline_hours": None}


def load(home: Path | None = None) -> dict[str, Any]:
    home = home or bau_home()
    try:
        raw = json.loads(_path(home).read_text())
    except (OSError, ValueError):
        raw = {}
    rules = raw.get("rules") if isinstance(raw, dict) else None
    rules = rules if isinstance(rules, dict) else {}
    out: dict[str, Any] = {"rules": {}, "history": list(raw.get("history") or [])
                           if isinstance(raw, dict) else []}
    for cid, cat in categories().items():
        r = _blank(cid, cat)
        got = rules.get(cid)
        if isinstance(got, dict):
            r.update({k: got[k] for k in r if k in got})
        if r["mode"] not in cat["modes"]:      # a hand-edited file cannot unlock a hard rule
            r["mode"] = cat["default"]
        out["rules"][cid] = r
    return out


def _int(v: Any, lo: int, hi: int, what: str) -> int | None:
    if v in (None, ""):
        return None
    try:
        n = int(v)
    except (TypeError, ValueError):
        raise ValueError(f"{what} must be a whole number") from None
    if not lo <= n <= hi:
        raise ValueError(f"{what} must be between {lo} and {hi}")
    return n


def set_rule(home: Path | None, category: str, by: str, mode: str | None = None,
             daily_limit: Any = "keep", min_quality: Any = "keep", agents: Any = "keep",
             deadline_hours: Any = "keep", audit: Any = None) -> dict[str, Any]:
    """The owner changes one row. ``"keep"`` leaves a field as it is; ``None`` clears it."""
    if not str(by).startswith("human:"):
        raise PermissionError("only the owner sets the autonomy list")
    home = home or bau_home()
    cats = categories()
    if category not in cats:
        raise KeyError(f"no category {category!r}; have {', '.join(cats)}")
    cat = cats[category]
    pol = load(home)
    rule = dict(pol["rules"][category])
    before = dict(rule)
    if mode is not None:
        mode = str(mode).upper().replace("-", "_").replace(" ", "_")
        if mode not in MODES:
            raise ValueError(f"mode must be one of {', '.join(MODES)}")
        if mode not in cat["modes"]:
            raise PermissionError(f"{cat['name']} can only be {' or '.join(cat['modes'])}: "
                                  "a hard rule no setting changes")
        rule["mode"] = mode
    if daily_limit != "keep":
        rule["daily_limit"] = _int(daily_limit, 0, 1000, "daily limit")
    if min_quality != "keep":
        rule["min_quality"] = _int(min_quality, 0, 100, "quality (percent)")
    if deadline_hours != "keep":
        rule["deadline_hours"] = _int(deadline_hours, 1, 24 * 90, "deadline (hours)")
    if agents != "keep":
        names = agents if isinstance(agents, list) else str(agents or "").split(",")
        clean = sorted({str(n).strip() for n in names if str(n).strip()})
        if any(not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,60}", n) for n in clean):
            raise ValueError("agents: plain agent folder names, comma separated")
        rule["agents"] = clean
    pol["rules"][category] = rule
    entry = {"at": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"), "by": by,
             "category": category, "before": before, "after": rule}
    pol["history"] = (pol["history"] + [entry])[-MAX_HISTORY:]
    atomic_write_json(_path(home), pol)
    from .audit import AuditLog
    (audit or AuditLog(home / "audit" / "chain.jsonl")).append(
        "autonomy.set", by, {"category": category, "before": before, "after": rule})
    return rule


def classify(objective: str, kind: str) -> str:
    """Which row of the list a task falls under. The words of the objective are checked
    before its kind, so a "draft" that would pay someone is a payment."""
    if MINOR_REFERENCE.search(objective or ""):
        return "minors"
    for cid, (_n, rx) in PROTECTED.items():
        if rx.search(objective or ""):
            return cid
    for cid, (_n, rx) in OUTSIDE.items():
        if rx.search(objective or ""):
            return cid
    for cid, (_n, kinds) in INTERNAL.items():
        if kind in kinds:
            return cid
    return "other"


def view(home: Path | None = None) -> dict[str, Any]:
    pol = load(home)
    cats = categories()
    return {"modes": list(MODES),
            "rows": [{"id": cid, **{k: cat[k] for k in ("name", "group", "modes")},
                      **pol["rules"][cid]} for cid, cat in cats.items()],
            "history": pol["history"][-20:],
            "note": "PRE_APPROVED lets the manager start the work without a card. Every "
                    "post, payment or send it then makes still stops at your approval."}
