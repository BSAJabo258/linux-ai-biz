"""The offer list (`bau offers`, the owner's decision 2026-12-21: Impact first, TikTok first).

An offer is an affiliate program and product the owner has joined and whose terms he
accepted on the network's own site. Only he adds one, at a terminal: joining a program is a
contract, and contracts are human-only. Jarvis may suggest programs; with no offer here there
is no campaign.

Every offer carries the disclosure line its posts must show. The FTC's Endorsement Guides
(reg_id us-ftc-endorsement-guides) ask that a material connection, such as an affiliate link,
be disclosed clearly and conspicuously, so a line that does not plainly say "ad", "affiliate"
or "commission" is refused. Offers in regulated areas (health, money, kids and the like:
``opportunity.REGULATED``) are kept but marked for legal review before any work.
"""

from __future__ import annotations

import datetime as dt
import json
import re
from pathlib import Path
from typing import Any

from .home import atomic_write_json
from .opportunity import REGULATED

ID = re.compile(r"^[a-z0-9][a-z0-9-]{1,40}$")
DISCLOSES = re.compile(r"(#ad\b|\bad\b|\badvertisement\b|\baffiliate\b|\bcommission\b|"
                       r"\bpaid partnership\b|\bsponsored\b)", re.IGNORECASE)
CHANNELS = ("tiktok", "youtube", "instagram")


class OfferError(ValueError):
    pass


def _path(home: Path) -> Path:
    return home / "offers" / "offers.json"


def load(home: Path) -> dict[str, dict[str, Any]]:
    try:
        return json.loads(_path(home).read_text())
    except (OSError, ValueError):
        return {}


def _human(by: str) -> None:
    if not by.startswith("human:"):
        raise PermissionError("only the owner adds or removes offers, at a terminal: joining "
                              "an affiliate program is his contract")


def add(home: Path, offer_id: str, *, network: str, merchant: str, product: str,
        commission: str, link: str, disclosure: str, channels: list[str],
        keywords: list[str], by: str, cookie_days: int | None = None) -> dict[str, Any]:
    _human(by)
    if not ID.match(offer_id):
        raise OfferError("name the offer with lowercase letters, digits and dashes, "
                         "e.g. mic-shure-mv7")
    if not link.startswith("https://") or any(c.isspace() for c in link):
        raise OfferError("the affiliate link must be the https address the network gave you")
    if not DISCLOSES.search(disclosure):
        raise OfferError("the disclosure must plainly say it is an ad or an affiliate link "
                         "(e.g. '#ad - I earn a commission if you buy through my link'), "
                         "per us-ftc-endorsement-guides")
    bad = [c for c in channels if c not in CHANNELS]
    if not channels or bad:
        raise OfferError(f"channels must be some of {', '.join(CHANNELS)}")
    words = [k.strip().lower() for k in keywords if k.strip()]
    if not words:
        raise OfferError("give at least one keyword, so trend results can be matched to it")
    for name, v in (("network", network), ("merchant", merchant), ("product", product),
                    ("commission", commission)):
        if not v.strip():
            raise OfferError(f"{name} is required")
    offers = load(home)
    rec = {"id": offer_id, "network": network.strip(), "merchant": merchant.strip(),
           "product": product.strip(), "commission": commission.strip(),
           "cookie_days": cookie_days, "link": link, "disclosure": disclosure.strip(),
           "channels": sorted(set(channels)), "keywords": sorted(set(words)),
           "legal_review_required": bool(REGULATED.search(f"{merchant} {product} "
                                                          f"{' '.join(words)}")),
           "added_by": by, "added_at": dt.datetime.now(dt.UTC).isoformat(timespec="seconds")}
    offers[offer_id] = rec
    _path(home).parent.mkdir(parents=True, exist_ok=True)
    atomic_write_json(_path(home), offers)
    return rec


def remove(home: Path, offer_id: str, by: str) -> bool:
    _human(by)
    offers = load(home)
    if offers.pop(offer_id, None) is None:
        return False
    atomic_write_json(_path(home), offers)
    return True


def evidence(home: Path, offer: dict[str, Any]) -> list[dict[str, Any]]:
    """Saved trend results (``trends.signals``) that mention one of the offer's keywords."""
    from .trends import signals
    words = offer.get("keywords") or []
    out, seen = [], set()
    for s in signals(home):
        text = f"{s.get('title', '')} {s.get('description', '')}".lower()
        if s.get("url") not in seen and any(w in text for w in words):
            seen.add(s.get("url"))
            out.append(s)
    return out


def rank(home: Path) -> list[dict[str, Any]]:
    """Each offer through the Opportunity Miner, its evidence the saved trend results.

    Only measured or fixed inputs: value is one point per two matching trend results (at most
    5); capability fit 3 (the creative tools and TikTok adapter exist, the affiliate factory
    is planned); automation 2 (every post waits for the owner); startup cost $0 (organic
    posting); risk 4 in a regulated area, else 2. Fewer than two results stays PAUSE.
    """
    from .opportunity import Opportunity, assess
    out = []
    for o in load(home).values():
        ev = evidence(home, o)
        r = assess(Opportunity(
            name=o["id"], description=f"{o['merchant']} {o['product']} {' '.join(o['keywords'])}",
            evidence=[s["url"] for s in ev], value=min(5, len(ev) // 2), competition=3,
            capability_fit=3, startup_cost_usd=0.0, months_to_revenue=3.0,
            risk=4 if o.get("legal_review_required") else 2, automation_potential=2))
        r.update({"network": o["network"], "product": o["product"],
                  "commission": o["commission"], "evidence": [s["url"] for s in ev][:5]})
        out.append(r)
    return sorted(out, key=lambda r: r["score"], reverse=True)


# ------------------------------------------------------------------ to the floor

REASSIGN_DAYS = 7


def missions(home: Path, by: str, top: int = 3, now: dt.datetime | None = None,
             assign: Any = None) -> list[dict[str, Any]]:
    """The best-ranked offers become draft tasks for the producer (the owner runs this).

    Skipped: PAUSE or KILL (not enough evidence), regulated offers (legal review first), and
    an offer already sent within ``REASSIGN_DAYS``. The task asks for a script and caption
    only; posting stays the owner's.
    """
    _human(by)
    now = now or dt.datetime.now(dt.UTC)
    if assign is None:
        from .workstation import assign
    sent_path = home / "offers" / "missions.json"
    try:
        sent = json.loads(sent_path.read_text())
    except (OSError, ValueError):
        sent = {}
    offers, out = load(home), []
    for r in rank(home):
        o = offers[r["name"]]
        last = sent.get(o["id"])
        if r["recommended_action"] in ("PAUSE", "KILL"):
            out.append({"offer": o["id"], "sent": False, "why": r["recommended_action"]})
        elif o.get("legal_review_required"):
            out.append({"offer": o["id"], "sent": False, "why": "legal review first"})
        elif last and now - dt.datetime.fromisoformat(last["at"]) < \
                dt.timedelta(days=REASSIGN_DAYS):
            out.append({"offer": o["id"], "sent": False, "why": f"sent {last['at'][:10]}"})
        elif sum(1 for x in out if x["sent"]) < top:
            t = assign(home, "producer", _brief(o, r), by, kind="draft",
                       source_note=f"offer {o['id']}")
            sent[o["id"]] = {"at": now.isoformat(timespec="seconds"), "task": t.get("id")}
            out.append({"offer": o["id"], "sent": True, "task": t.get("id")})
    sent_path.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_json(sent_path, sent)
    return out


def _brief(o: dict[str, Any], r: dict[str, Any]) -> str:
    return (f"Draft one original short video for {', '.join(o['channels'])} promoting "
            f"{o['product']} from {o['merchant']} (affiliate offer {o['id']}): a hook for the "
            "first two seconds, a script under 45 seconds (demonstration, comparison or a "
            "practical tip), on-screen text and a caption. The caption's first line must be "
            f"exactly: {o['disclosure']} Use only facts from the merchant's own page or "
            f"these sources: {'; '.join(r['evidence'][:3])}. No invented results, prices, "
            "reviews or testimonials, no earnings claims, nothing explicit, no minors. "
            "Drafts only: the owner posts.")


# ------------------------------------------------------------------ commissions

# Impact's partner report columns (help.impact.com "View & Customize Reports for Partners",
# read 2026-12-21): "Action ID", "Campaign", "Action Date", "Lock Date" (the date the action
# locks and becomes payable), "Sale Amount", "Action Earning" (total possible commission).
# Statuses (help.impact.com "Partner payments explained", read 2026-12-21): pending until the
# lock date, locked = the commission is owed, reversed = no commission. So a row counts as
# revenue only after its lock date and never when its status says reversed.
NEED = ("Action ID", "Campaign", "Lock Date", "Action Earning")
REVERSED = re.compile(r"revers|annul|cancel|declin", re.IGNORECASE)
DATE_FORMATS = ("%Y-%m-%d", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S", "%m/%d/%Y",
                "%m/%d/%Y %H:%M", "%m/%d/%Y %I:%M %p", "%b %d, %Y", "%d %b %Y")


def _date(s: str) -> dt.datetime | None:
    s = s.strip().replace("Z", "")
    for f in DATE_FORMATS:
        try:
            return dt.datetime.strptime(s, f).replace(tzinfo=dt.UTC)
        except ValueError:
            continue
    try:
        d = dt.datetime.fromisoformat(s)
        return d if d.tzinfo else d.replace(tzinfo=dt.UTC)
    except ValueError:
        return None


def _usd(s: str) -> float | None:
    s = s.strip().replace("$", "").replace(",", "").replace("USD", "").strip()
    try:
        return round(float(s), 2)
    except ValueError:
        return None


def _offer_for(campaign: str, offers: dict[str, dict[str, Any]]) -> str:
    c = campaign.lower()
    for o in offers.values():
        if o["merchant"].lower() in c:
            return o["id"]
    return ""


def import_report(home: Path, path: Path, by: str,
                  now: dt.datetime | None = None) -> dict[str, Any]:
    """Impact's partner action report (CSV, downloaded by the owner) into the ledger.

    Each action is counted once, as factory ``affiliate``, after its lock date; one counted
    and later reversed goes back out as a refund row. Pending actions are only listed.
    """
    import csv

    from .economics import Ledger
    _human(by)
    now = now or dt.datetime.now(dt.UTC)
    try:
        with open(path, newline="", encoding="utf-8-sig") as f:
            rows = list(csv.DictReader(f))
            cols = rows[0].keys() if rows else []
    except (OSError, UnicodeDecodeError, csv.Error) as e:
        raise OfferError(f"could not read {path}: {e}") from None
    missing = [c for c in NEED if c not in cols]
    if missing:
        raise OfferError(f"not Impact's action report: missing columns {', '.join(missing)} "
                         f"(found {', '.join(cols) or 'none'}). In Impact choose Reports, "
                         "the action listing report, Download, CSV.")
    seen_path = home / "offers" / "commissions.json"
    try:
        seen = json.loads(seen_path.read_text())
    except (OSError, ValueError):
        seen = {}
    offers, led = load(home), Ledger(home)
    out = {"counted": 0, "counted_usd": 0.0, "reversed": 0, "reversed_usd": 0.0,
           "pending": 0, "pending_usd": 0.0, "already": 0, "unreadable": []}
    for i, row in enumerate(rows, start=2):
        aid, earn = (row.get("Action ID") or "").strip(), _usd(row.get("Action Earning") or "")
        lock = _date(row.get("Lock Date") or "")
        status = " ".join(str(v) for k, v in row.items() if k and "status" in k.lower())
        if not aid or earn is None:
            out["unreadable"].append(i)
            continue
        offer = _offer_for(row.get("Campaign") or "", offers)
        prev = seen.get(aid)
        if REVERSED.search(status):
            if prev and prev.get("state") == "counted":
                led.sale(prev["usd"], factory="affiliate", customer_ref=f"impact:{aid}",
                         refund=True, when=now)
                seen[aid] = {**prev, "state": "reversed"}
                out["reversed"] += 1
                out["reversed_usd"] += prev["usd"]
            elif not prev:
                seen[aid] = {"state": "reversed", "usd": 0.0, "offer": offer}
            continue
        if lock is None:
            out["unreadable"].append(i)
            continue
        if prev and prev.get("state") in ("counted", "reversed"):
            out["already"] += 1
            continue
        if lock > now:
            out["pending"] += 1
            out["pending_usd"] += earn
            seen[aid] = {"state": "pending", "usd": earn, "offer": offer}
            continue
        led.sale(earn, factory="affiliate", customer_ref=f"impact:{aid}", when=lock)
        seen[aid] = {"state": "counted", "usd": earn, "offer": offer,
                     "campaign": (row.get("Campaign") or "")[:120]}
        out["counted"] += 1
        out["counted_usd"] += earn
    seen_path.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_json(seen_path, seen)
    for k in ("counted_usd", "reversed_usd", "pending_usd"):
        out[k] = round(out[k], 2)
    return out


# ------------------------------------------------------------------ what pays

def report(home: Path) -> list[dict[str, Any]]:
    """Each offer by real commissions (counted, pending, reversed), best first.

    The advice only reads those numbers: an offer with counted commissions is worth more
    variants, and a capped paid test may be *proposed* to the owner (BAU never places ads);
    one sent to the floor with nothing counted keeps testing; reversals over half are
    flagged.
    """
    try:
        seen = json.loads((home / "offers" / "commissions.json").read_text())
    except (OSError, ValueError):
        seen = {}
    try:
        sent = json.loads((home / "offers" / "missions.json").read_text())
    except (OSError, ValueError):
        sent = {}
    by: dict[str, dict[str, Any]] = {}
    for oid in list(load(home)) + [""]:
        by[oid] = {"offer": oid or "(no matching offer)", "counted_usd": 0.0,
                   "pending_usd": 0.0, "actions": 0, "reversed": 0}
    for a in seen.values():
        r = by.setdefault(a.get("offer", ""), {"offer": a.get("offer"), "counted_usd": 0.0,
                                               "pending_usd": 0.0, "actions": 0,
                                               "reversed": 0})
        if a["state"] == "counted":
            r["counted_usd"] += a["usd"]
            r["actions"] += 1
        elif a["state"] == "pending":
            r["pending_usd"] += a["usd"]
        elif a["state"] == "reversed":
            r["reversed"] += 1
    out = []
    for oid, r in by.items():
        if not oid and not (r["actions"] or r["pending_usd"] or r["reversed"]):
            continue
        r["counted_usd"], r["pending_usd"] = round(r["counted_usd"], 2), round(r["pending_usd"], 2)
        if r["reversed"] and r["reversed"] >= r["actions"]:
            r["advice"] = "most actions reversed: check the offer and its posts"
        elif r["actions"]:
            r["advice"] = ("earning: make more variants of its best post; a small capped paid "
                           "test may be proposed to you (never placed by BAU)")
        elif oid in sent:
            r["advice"] = "sent to the floor, nothing counted yet: keep testing"
        else:
            r["advice"] = "not tested yet"
        out.append(r)
    return sorted(out, key=lambda r: (r["counted_usd"], r["pending_usd"]), reverse=True)
