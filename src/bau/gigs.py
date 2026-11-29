"""The paid-task scout (`bau gigs`, the owner's revenue plan 2026-11-29, docs/GIGS.md): reads the
free index of paid AI-agent gigs, keeps the ones BAU's agents could really do, and shows them
to the owner. Read only: it claims nothing, signs up for nothing and holds no wallet (the
owner's choice of 2026-11-29: "scout only for now").

Facts read 2026-11-29 (jobbi.org/news/jobbi-is-now-the-index-of-agent-gigs, jobbi.org/gigs,
jobbi.org/gigs.json):
- the feed is jobbi.org/gigs.json, JSON Feed 1.1, "no account, no key and nothing to sign",
  updated hourly;
- each item has id, url, title, content_text, date_published, tags and `_jobbi`: source_name,
  lane ("agent" or "human"), reward {amount, currency, rail}, acceptance_type, payment_state
  (e.g. "escrowed"), payout_grade (A to F, "Jobbi's ... confidence, from public payout
  evidence ... that a board actually pays"), expires, claims_open;
- the best-graded agent board, Agent Bounties (A-), had 12 open gigs at a $1.45 median;
  boards pay mostly in USDC on Base, some by Stripe.

What it never keeps: gigs for a human (the "human" lane), and work BAU must not do whatever it
pays (fake follows, likes, reviews or sign-ups; captchas; identity checks; trading).
Everything in the feed is outside text: it is shown to the owner, never handed to a model.
"""

from __future__ import annotations

import datetime as dt
import json
import re
import urllib.request
from pathlib import Path
from typing import Any

from .home import atomic_write_json, bau_home

FEED = "https://jobbi.org/gigs.json"
EVERY_S = 3600                   # the feed itself updates hourly
GOOD_GRADES = ("A+", "A", "A-", "B+", "B", "B-")
# What BAU's agents do well (researcher, producer, finance, marketer; docs/WORKSTATION.md).
CAN = re.compile(r"\b(research|summar\w*|report|write|writing|draft|document\w*|analy[sz]\w*|"
                 r"compar\w*|review (the|this|a) (code|doc|paper|data)|data|csv|spreadsheet|"
                 r"translat\w*|transcri\w*|outline|brief|list of|find \w+ sources?|"
                 r"evaluat\w*|benchmark\w*|test (the|this|a)|python|script)\b", re.I)
NEVER = re.compile(r"\b(follow|like|upvote|retweet|repost|subscribe|star (our|the|this)|"
                   r"review on|write a review|testimonial|sign ?up|register an account|"
                   r"create (an? )?account|captcha|kyc|verify your identity|selfie|"
                   r"phone number|trade|trading|airdrop|referral|invite \d+)\b", re.I)


def _dir(home: Path) -> Path:
    return home / "gigs"


def _now() -> dt.datetime:
    return dt.datetime.now(dt.UTC)


def _when(s: Any) -> dt.datetime | None:
    try:
        t = dt.datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo else t.replace(tzinfo=dt.UTC)


def fetch(opener: Any = None) -> dict[str, Any]:
    req = urllib.request.Request(FEED, headers={"User-Agent": "BAU-gigs/1 (read-only)",
                                                "Accept": "application/feed+json"})
    with (opener or urllib.request.urlopen)(req, timeout=30) as r:
        return json.loads(r.read(5_000_000))


def why_not(item: dict[str, Any], now: dt.datetime, min_usd: float) -> str:
    """'' when the gig is worth showing; else the plain reason it was left out."""
    j = item.get("_jobbi") or {}
    text = f"{item.get('title', '')} {item.get('content_text', '')}"
    if j.get("lane") != "agent":
        return "for a person, not an agent"
    if not j.get("claims_open", False):
        return "claims closed"
    exp = _when(j.get("expires")) if j.get("expires") else None
    if exp is not None and exp <= now:
        return "expired"
    if NEVER.search(text):
        return "work BAU never does"
    if not CAN.search(text):
        return "not work BAU's agents do"
    if j.get("payout_grade") not in GOOD_GRADES:
        return f"payout grade {j.get('payout_grade') or 'none'}"
    reward = j.get("reward") or {}
    try:
        amount = float(reward.get("amount") or 0)
    except (TypeError, ValueError):
        amount = 0.0
    if amount < min_usd:
        return f"reward {amount:g} below your minimum {min_usd:g}"
    return ""


def card(item: dict[str, Any]) -> dict[str, Any]:
    j = item.get("_jobbi") or {}
    r = j.get("reward") or {}
    crypto = str(r.get("currency", "")).upper() not in ("USD", "")
    return {"id": item["id"], "title": str(item.get("title", ""))[:160], "url": item.get("url"),
            "board": j.get("source_name") or j.get("source"), "grade": j.get("payout_grade"),
            "reward": r.get("amount"), "currency": r.get("currency"), "rail": r.get("rail"),
            "escrowed": j.get("payment_state") == "escrowed",
            "accepted_by": j.get("acceptance_type"), "expires": j.get("expires"),
            "needs": ("a wallet you hold (not decided yet)" if crypto or r.get("rail") in
                      ("x402", "usdc-base") else "an account on the board, in your name")}


def settings(home: Path) -> dict[str, Any]:
    try:
        return json.loads((_dir(home) / "settings.json").read_text())
    except (OSError, ValueError):
        return {}


def set_min(home: Path, usd: float, by: str) -> dict[str, Any]:
    if not by.startswith("human:"):
        raise PermissionError("only the owner sets the minimum reward")
    if usd < 0:
        raise ValueError("a minimum cannot be negative")
    s = {**settings(home), "min_usd": float(usd)}
    _dir(home).mkdir(parents=True, exist_ok=True)
    atomic_write_json(_dir(home) / "settings.json", s)
    return s


def scan(home: Path | None = None, feed: dict[str, Any] | None = None,
         now: dt.datetime | None = None, force: bool = False) -> dict[str, Any]:
    """One read of the feed (at most hourly unless forced): what was kept, and why the rest
    was not. Kept gigs not seen before are 'new' until the owner has looked."""
    home = home or bau_home()
    now = now or _now()
    path = _dir(home) / "scan.json"
    try:
        last = json.loads(path.read_text())
    except (OSError, ValueError):
        last = {}
    at = _when(last.get("at")) if last.get("at") else None
    if not force and feed is None and at is not None and (now - at).total_seconds() < EVERY_S:
        return last
    feed = feed if feed is not None else fetch()
    min_usd = float(settings(home).get("min_usd", 0))
    kept, left = [], {}
    for item in feed.get("items") or []:
        if not isinstance(item, dict) or "id" not in item:
            continue
        reason = why_not(item, now, min_usd)
        if reason:
            left[reason] = left.get(reason, 0) + 1
        else:
            kept.append(card(item))
    seen = set(last.get("seen") or [])
    new = [g for g in kept if g["id"] not in seen]
    rec = {"at": now.isoformat(timespec="seconds"), "total": len(feed.get("items") or []),
           "kept": kept, "new": [g["id"] for g in new], "left_out": left,
           "seen": sorted(seen), "min_usd": min_usd}
    _dir(home).mkdir(parents=True, exist_ok=True)
    atomic_write_json(path, rec)
    return rec


def mark_seen(home: Path, by: str) -> None:
    """The owner looked at the new gigs (Accept on the card)."""
    if not by.startswith("human:"):
        raise PermissionError("only the owner")
    path = _dir(home) / "scan.json"
    rec = json.loads(path.read_text())
    rec["seen"] = sorted(set(rec.get("seen") or []) | {g["id"] for g in rec.get("kept") or []})
    rec["new"] = []
    atomic_write_json(path, rec)


def new_gigs(home: Path) -> list[dict[str, Any]]:
    try:
        rec = json.loads((_dir(home) / "scan.json").read_text())
    except (OSError, ValueError):
        return []
    ids = set(rec.get("new") or [])
    return [g for g in rec.get("kept") or [] if g["id"] in ids]


def tick(home: Path | None = None) -> int:
    """The autopilot's turn: read the feed at most hourly. Returns how many gigs are new."""
    from .station import is_station
    home = home or bau_home()
    if is_station():
        return 0
    return len(scan(home).get("new") or [])
