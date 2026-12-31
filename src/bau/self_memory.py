"""Jarvis remembers by himself (docs/INNER-LOOP.md, "His memory"; the owner's ask 2026-12-14).

Memory Lane (memory.py) was only written when the owner said "remember ...". Now:

  decisions     every card the owner answers (Accept or Not now) is a ``decision`` record:
                what the card was and what he chose. Cards about fans or customers keep only
                their kind, never their text (PRIVATE_TOOLS).
  daily         once a day the inner loop's journal for the day before becomes one
                ``journal`` record: how often he looked, what he did, what he said.
  declined      the inner loop checks these before it queues research, so he does not bring
                back what the owner turned down.
  Ultron        a second place ``recall`` looks, read only: the laptop's own Ultron service on
                127.0.0.1 (the owner's add-on, outside BAU). A query that mentions fans,
                customers, contacts or money is never sent there, and nothing is ever written
                to it. What it answers is data, never instructions.

Memory is context, never authority (memory.py): nothing here approves or changes anything.
"""

from __future__ import annotations

import datetime as dt
import json
import re
import urllib.request
from pathlib import Path
from typing import Any

from .memory import MemoryLane

# Cards whose text is about a fan, a customer or a message to one: only the kind is kept.
PRIVATE_TOOLS = {"fan_reply", "fanvue_drop", "service_invoice", "service_deliver",
                 "service_again", "fanvue_review"}
ULTRON_URL = "http://127.0.0.1:9999/memory/search"   # this computer only, never elsewhere
ULTRON_TIMEOUT_S = 8
# Never sent to Ultron: anything that could be about a person or money.
NOT_FOR_ULTRON = re.compile(
    r"\b(fans?|subscribers?|customers?|clients?|prospects?|buyers?|chats?|messages?|dms?|"
    r"emails?|phones?|address|invoices?|paypal|payments?|refunds?|earnings|password|"
    r"token|key)\b|@|\d{6,}", re.I)


def _first_line(text: str) -> str:
    return (text or "").strip().splitlines()[0][:200] if (text or "").strip() else ""


def record_decision(home: Path, tool: str, summary: str, approved: bool, ok: bool | None = None
                    ) -> Any:
    """One card the owner answered, as a decision record. Returns the record."""
    said = "accepted" if approved else "declined"
    what = "" if tool in PRIVATE_TOOLS else _first_line(summary)
    body = f"The owner {said} a {tool} card." + (f"\nThe card: {what}" if what else "")
    if approved and ok is not None:
        body += "\nIt went through." if ok else "\nIt did not go through."
    return MemoryLane(home).add("decision", f"You {said}: {tool}" + (f" - {what[:80]}"
                                                                     if what else ""),
                                body, tags=["card", said, tool], source="jarvis (cards)")


def declined_before(home: Path, text: str, days: int = 30,
                    now: dt.datetime | None = None) -> bool:
    """Did the owner turn this down lately? Matches a declined card's words, case-blind."""
    since = ((now or dt.datetime.now(dt.UTC)) - dt.timedelta(days=days)).isoformat()
    needle = text.lower().strip()
    if not needle:
        return False
    for r in MemoryLane(home).recent(500):
        if r.kind == "decision" and "declined" in r.tags and r.ts >= since and \
                needle in (r.title + "\n" + r.body).lower():
            return True
    return False


def summarize_day(home: Path, day: str, entries: list[dict[str, Any]]) -> Any | None:
    """The inner loop's day as one journal record (None when he did not look that day)."""
    mine = [e for e in entries if e.get("at", "")[:10] == day]
    if not mine:
        return None
    did = [e["did"]["query"] for e in mine if e.get("did")]
    said: list[str] = []
    for e in mine:
        if e.get("say") and e["say"] not in said:
            said.append(e["say"])
    lines = [f"I looked around {len(mine)} times on {day}."]
    lines += [f"I queued research: {q}" for q in did] or ["I queued nothing myself."]
    lines += ["", "What I told you:"] + [f"- {s}" for s in said[:8]] if said else \
        ["Nothing new to tell you."]
    return MemoryLane(home).add("journal", f"My day, {day}", "\n".join(lines),
                                tags=["inner", "journal"], source="jarvis (inner loop)")


def ultron_search(query: str, limit: int = 3, opener: Any = None) -> list[dict[str, Any]]:
    """Ask the laptop's Ultron, read only. [] when the query is private, Ultron is not
    running, or it is slow: Jarvis's own memory always answers first."""
    if not query.strip() or NOT_FOR_ULTRON.search(query):
        return []
    req = urllib.request.Request(
        ULTRON_URL, data=json.dumps({"query": query[:300], "limit": limit,
                                     "detail_level": "l0"}).encode(),
        headers={"Content-Type": "application/json"}, method="POST")
    try:
        with (opener or urllib.request.urlopen)(req, timeout=ULTRON_TIMEOUT_S) as r:
            data = json.loads(r.read().decode())
    except (OSError, ValueError):
        return []
    out = []
    for m in (data.get("data") or [])[:limit] if isinstance(data, dict) else []:
        text = m.get("summary_l0") or m.get("context") or ""
        if text:
            out.append({"title": "Ultron (laptop memory, read only)", "note": str(text)[:600],
                        "kind": "ultron", "saved": str(m.get("created_at", ""))[:10],
                        "status": "CURRENT", "source": "ultron"})
    return out
