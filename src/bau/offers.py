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
