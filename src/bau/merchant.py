"""BAU as its own merchant (`bau merchant`, the owner's direction 2026-12-21: "BAUBSA should
become its own merchant"; later the same day: music is out, discover demand first, Christmas
then New Year then year-round). Merchant intelligence (opportunities, scoring, discovery and
the daily brief) is the second half of this file.

Two inventories:
  ours      products made from the owner's own work (designs, printables, templates, guides),
            sold through his own store (Gumroad today: docs/GUMROAD.md);
  partners  affiliate offers he joined (src/bau/offers.py), where the merchant fulfils.

What is here:
  scan      the owner points at a folder; BAU lists what is in it by kind (audio, MIDI,
            projects, images, documents), read only. Nothing is uploaded, moved or changed.
  products  product lines the owner adds (name, price, keywords, which folders and kinds).
  package   a product's files into a zip, plus a small free sampler zip, ready for
            `bau gumroad add`. Only on the owner's word that every file is his own work:
            selling someone else's work is not ours to do.
  board     the daily commercial opportunity board: trend evidence beside what we own and what
            we promote, with what each sale nets where the numbers are known.
  tick      once a day the autopilot writes the board and gives it to the producer as a draft
            task: pair demand with something we own or promote, and draft the video idea for
            each. Drafts only; listing, posting and prices stay the owner's.

Net per sale for our own products uses Gumroad's published fees (10% + $0.50 a sale through
the owner's own link; read 2026-12-20, see gumroad.FEES). For an affiliate offer the net per
1,000 views needs a click rate and a conversion rate, and BAU has measured neither yet, so the
board says so rather than guessing.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import re
import zipfile
from decimal import Decimal
from pathlib import Path
from typing import Any

from .home import atomic_write_json

KINDS = {
    "audio": (".wav", ".aif", ".aiff", ".mp3", ".flac", ".ogg", ".m4a"),
    "midi": (".mid", ".midi"),
    "project": (".flp", ".als", ".ptx", ".rpp", ".logicx", ".cpr", ".song", ".bwproject"),
    "image": (".png", ".jpg", ".jpeg", ".svg", ".webp", ".tif", ".tiff", ".psd", ".ai",
              ".eps"),
    "document": (".pdf", ".docx", ".md", ".txt", ".xlsx", ".csv", ".pptx", ".epub"),
}
EXT = {e: k for k, exts in KINDS.items() for e in exts}
MAX_FILES = 50_000
MAX_ZIP = 20 * 1024 ** 3                     # Gumroad's 20 GB a file (gumroad.MAX_FILE)
ID = re.compile(r"^[a-z0-9][a-z0-9-]{1,40}$")
LINES = ("workflow", "design", "apparel", "software", "research", "printable", "other")
GUMROAD_PCT, GUMROAD_FIXED = Decimal("0.10"), Decimal("0.50")
SAMPLER_PER_KIND = 5


class MerchantError(ValueError):
    pass


def _dir(home: Path) -> Path:
    return home / "merchant"


def _read(p: Path, default: Any) -> Any:
    try:
        return json.loads(p.read_text())
    except (OSError, ValueError):
        return default


def _human(by: str, what: str) -> None:
    if not by.startswith("human:"):
        raise PermissionError(f"only the owner {what}, at a terminal")


# ------------------------------------------------------------------ what we own


def assets(home: Path) -> dict[str, Any]:
    """Every folder scanned: {folder: {scanned_at, counts, bytes, files: [...]}}."""
    return _read(_dir(home) / "assets.json", {})


def scan(home: Path, folder: Path, by: str, now: dt.datetime | None = None) -> dict[str, Any]:
    """List a folder's files by kind, read only. Hidden folders and links are skipped."""
    _human(by, "points BAU at a folder")
    now = now or dt.datetime.now(dt.UTC)
    root = folder.expanduser().resolve()
    if not root.is_dir():
        raise MerchantError(f"no folder at {root}")
    if "artifacts/media" in root.as_posix() or root == home.resolve():
        raise MerchantError("the creator's media and BAU's own files are never inventory")
    files: list[dict[str, Any]] = []
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames[:] = sorted(d for d in dirnames if not d.startswith("."))
        for n in sorted(filenames):
            if n.startswith("."):
                continue
            p = Path(dirpath) / n
            kind = EXT.get(p.suffix.lower())
            if kind is None or p.is_symlink():
                continue
            try:
                size = p.stat().st_size
            except OSError:
                continue
            files.append({"path": str(p.relative_to(root)), "kind": kind, "bytes": size})
            if len(files) >= MAX_FILES:
                break
        if len(files) >= MAX_FILES:
            break
    counts: dict[str, int] = {}
    for f in files:
        counts[f["kind"]] = counts.get(f["kind"], 0) + 1
    rec = {"scanned_at": now.isoformat(timespec="seconds"), "counts": counts,
           "bytes": sum(f["bytes"] for f in files), "files": files,
           "cut_short": len(files) >= MAX_FILES}
    a = assets(home)
    a[str(root)] = rec
    _dir(home).mkdir(parents=True, exist_ok=True)
    atomic_write_json(_dir(home) / "assets.json", a)
    return {"folder": str(root), **{k: v for k, v in rec.items() if k != "files"}}


# ------------------------------------------------------------------ product lines


def products(home: Path) -> dict[str, dict[str, Any]]:
    return _read(_dir(home) / "products.json", {})


def net_per_sale(price_usd: float | None) -> float | None:
    """What a sale through the owner's own Gumroad link leaves him (10% + $0.50)."""
    if not price_usd:
        return None
    p = Decimal(str(price_usd))
    return float((p - p * GUMROAD_PCT - GUMROAD_FIXED).quantize(Decimal("0.01")))


def add_product(home: Path, pid: str, *, name: str, line: str, price: float | None,
                keywords: list[str], sources: list[str], kinds: list[str], by: str,
                note: str = "") -> dict[str, Any]:
    _human(by, "adds a product line")
    if not ID.match(pid):
        raise MerchantError("an id is 2-41 lowercase letters, digits and dashes")
    if line not in LINES:
        raise MerchantError(f"line is one of {', '.join(LINES)}")
    bad = [k for k in kinds if k not in KINDS]
    if bad:
        raise MerchantError(f"unknown kind {bad[0]!r}: {', '.join(KINDS)}")
    words = sorted({k.strip().lower() for k in keywords if k.strip()})
    if not words:
        raise MerchantError("give at least one keyword buyers would search for")
    if price is not None and price <= 0:
        raise MerchantError("a price is above $0 (leave it out while undecided)")
    srcs = [str(Path(s).expanduser().resolve()) for s in sources]
    known = assets(home)
    missing = [s for s in srcs if s not in known]
    if missing:
        raise MerchantError(f"scan {missing[0]} first (bau merchant scan FOLDER)")
    rows = products(home)
    rows[pid] = {"id": pid, "name": name.strip(), "line": line, "price_usd": price,
                 "keywords": words, "sources": srcs, "kinds": sorted(set(kinds)),
                 "status": rows.get(pid, {}).get("status", "idea"), "note": note.strip(),
                 "added_by": by,
                 "added_at": dt.datetime.now(dt.UTC).isoformat(timespec="seconds")}
    _dir(home).mkdir(parents=True, exist_ok=True)
    atomic_write_json(_dir(home) / "products.json", rows)
    return rows[pid]


def _files_for(home: Path, p: dict[str, Any]) -> list[tuple[Path, str, str]]:
    """(absolute path, path inside the zip, kind) for a product's chosen kinds."""
    a, out = assets(home), []
    for src in p["sources"]:
        root = Path(src)
        for f in a.get(src, {}).get("files", []):
            if f["kind"] in p["kinds"]:
                out.append((root / f["path"], f"{root.name}/{f['path']}", f["kind"]))
    return out


def package(home: Path, pid: str, *, by: str, own_work: bool,
            sampler: int = SAMPLER_PER_KIND, license_file: Path | None = None,
            now: dt.datetime | None = None) -> dict[str, Any]:
    """The product's files into one zip, and a free sampler zip of a few files per kind.

    Files are read where they are (as the last scan listed them); a file gone or changed in
    size since the scan stops the packaging: scan again first."""
    _human(by, "packages a product for sale")
    if not own_work:
        raise MerchantError("packaging needs your word that every file is your own original "
                            "work, with no one else's samples or art (--own-work)")
    now = now or dt.datetime.now(dt.UTC)
    rows = products(home)
    if pid not in rows:
        raise MerchantError(f"no product {pid!r} (bau merchant products)")
    p = rows[pid]
    files = _files_for(home, p)
    if not files:
        raise MerchantError(f"no {', '.join(p['kinds'])} files in its folders' last scan")
    a = assets(home)
    sizes = {str(Path(s) / f["path"]): f["bytes"] for s in p["sources"]
             for f in a.get(s, {}).get("files", [])}
    total = 0
    for path, _, _ in files:
        try:
            now_size = path.stat().st_size
        except OSError:
            raise MerchantError(f"{path} is gone since the scan: scan again") from None
        if now_size != sizes.get(str(path)):
            raise MerchantError(f"{path} changed since the scan: scan again")
        total += now_size
    if total > MAX_ZIP:
        raise MerchantError("over Gumroad's 20 GB a file: split it into editions")
    lic = license_file.expanduser().read_text() if license_file else None
    out_dir = _dir(home) / "packages"
    out_dir.mkdir(parents=True, exist_ok=True)
    readme = (f"{p['name']}\n\n{len(files)} files: " +
              ", ".join(f"{sum(1 for f in files if f[2] == k)} {k}" for k in p["kinds"]) +
              "\n\nMade by the seller. " +
              ("Licence: see LICENSE.txt.\n" if lic else
               "Licence terms are on the product page.\n"))

    def write(target: Path, chosen: list[tuple[Path, str, str]], title: str) -> dict[str, Any]:
        tmp = target.with_suffix(".zip.part")
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("README.txt", title + readme[len(p["name"]):])
            if lic:
                z.writestr("LICENSE.txt", lic)
            for path, arc, _ in chosen:
                z.write(path, arc)
        tmp.replace(target)
        return {"file": str(target), "files": len(chosen), "bytes": target.stat().st_size}

    full = write(out_dir / f"{pid}.zip", files, p["name"])
    pick: list[tuple[Path, str, str]] = []
    for k in p["kinds"]:
        pick += sorted((f for f in files if f[2] == k), key=lambda f: f[1])[:max(0, sampler)]
    free = write(out_dir / f"{pid}-sampler.zip", pick, f"{p['name']} (free sampler)") \
        if pick and sampler > 0 else None
    p.update(status="packaged", packaged_at=now.isoformat(timespec="seconds"),
             own_work_confirmed_by=by, package=full, sampler=free)
    atomic_write_json(_dir(home) / "products.json", rows)
    return {"product": pid, "full": full, "sampler": free,
            "next": f"bau gumroad add '{p['name']}' --file {full['file']} --price "
                    f"{p['price_usd'] or 'PRICE'} --description '...' (then Accept in Jarvis)"}



# ------------------------------------------------------------------ merchant intelligence
# The owner's brief (2026-12-21, "BAUBSA Merchant Intelligence & Commerce Engine"): discover
# what people are buying before making or promoting anything; keep every piece of evidence
# with its source; score on his weights; two independent sources before anything is
# recommended; never call views, searches or listings sales; nothing bought, no supplier
# committed, nothing published, no ad placed by BAU. Music is excluded from this work.
#
# Evidence kinds, by where Firecrawl found the page (the owner's distinction: views are
# attention, searches are interest, reviews are feedback, sold listings are transactions,
# commission and margin are money):
#   sold        an eBay listing marked sold (LH_Sold / LH_Complete in the address)
#   sales_rank  Amazon's Best Sellers or Movers & Shakers pages
#   listing     a product listed for sale (Amazon, Walmart, Etsy, eBay, Target, TikTok Shop)
#   feedback    people talking about it (Reddit, reviews)
#   attention   videos and posts (TikTok, YouTube, Instagram, Pinterest pins)
#   interest    search trends (Google Trends, Pinterest Trends, TikTok Creative Center)
#   article     anything else (news, gift guides)

SALES_KINDS = ("sold", "sales_rank")
OPP_STATES = ("DISCOVERED", "NEEDS_EVIDENCE", "QUALIFIED", "OWNER_REVIEW", "APPROVED",
              "ACTIVE", "PAUSED", "REJECTED")
OWNER_STATES = ("APPROVED", "ACTIVE", "PAUSED", "REJECTED")
METHODS = ("affiliate", "resale", "supplier", "own")
FULFILMENT = ("digital", "local", "affiliate", "ship", "unknown")
WEIGHTS = {"demand": 25, "sales": 20, "profit": 20, "fulfilment": 15, "competition": 10,
           "fit": 10}
EXCLUDED = re.compile(r"\b(music|beats?|sample packs?|sound kits?|drum kits?|loops?|midi|"
                      r"bc-16|music production)\b", re.I)
REJECT = re.compile(r"\b(replica|counterfeit|knock-?off|dupe|fake (brand|designer)|"
                    r"unbranded (designer|luxury))\b", re.I)
# Research queues by season (month, day) - (month, day); year-round always runs.
SEASONS: dict[str, tuple[tuple[int, int], tuple[int, int], list[str]]] = {
    "christmas": ((11, 15), (12, 25), [
        "last minute christmas gifts", "stocking stuffers", "gift wrapping supplies",
        "instant digital gifts", "family game night gifts", "winter comfort gifts",
        "tech gifts under 50", "beauty gift sets"]),
    "new-year": ((12, 20), (1, 20), [
        "2027 planner", "home organization reset", "printable 2027 calendar",
        "desk organization", "digital planner"]),
    "year-round": ((1, 1), (12, 31), [
        "printable wall art", "phone accessories", "kitchen gadgets", "travel accessories",
        "self care gift ideas", "cable organizer"]),
}
# Each query is asked of one place at a time, so the evidence comes from different sources.
SOURCES = ("{q} best sellers site:amazon.com", "{q} sold site:ebay.com",
           "{q} site:reddit.com", "{q} site:etsy.com", "{q} site:walmart.com", "{q}")
DISCOVERY_MAX = 5           # 5 searches x 10 results = about 10 credits a day
REPEAT_DAYS = 7


def evidence_kind(url: str) -> str:
    u = url.lower()
    host = re.sub(r"^https?://(www\.)?", "", u).split("/")[0]
    if "ebay." in host:
        return "sold" if re.search(r"lh_(sold|complete)=1", u) else "listing"
    if "amazon." in host:
        return "sales_rank" if re.search(r"/(gp/)?(bestsellers|movers-and-shakers|zgbs)", u) \
            else "listing"
    if "trends.google." in host or "trends.pinterest." in host or \
            "ads.tiktok.com/business/creativecenter" in u:
        return "interest"
    if "shop.tiktok.com" in u or any(h in host for h in ("walmart.", "etsy.", "target.")):
        return "listing"
    if "reddit." in host or "trustpilot." in host:
        return "feedback"
    if any(h in host for h in ("tiktok.", "youtube.", "youtu.be", "instagram.", "pinterest.")):
        return "attention"
    return "article"


def _host(url: str) -> str:
    return re.sub(r"^https?://(www\.)?", "", url.lower()).split("/")[0]


def opportunities(home: Path) -> dict[str, dict[str, Any]]:
    return _read(_dir(home) / "opportunities.json", {})


def _save_opps(home: Path, rows: dict[str, dict[str, Any]]) -> None:
    _dir(home).mkdir(parents=True, exist_ok=True)
    atomic_write_json(_dir(home) / "opportunities.json", rows)


def profit(o: dict[str, Any]) -> dict[str, Any]:
    """Estimated net per sale by method; None where a number it needs is missing.
    Affiliate commission is kept apart from resale revenue (the owner's rule)."""
    c = o.get("costs") or {}
    price = o.get("price_usd")
    refund = float(c.get("refund_pct") or 0) / 100
    if not price:
        return {"net_usd": None, "margin_pct": None, "missing": "price"}
    m = o.get("method")
    if m == "affiliate":
        rate = c.get("commission_pct")
        if rate is None:
            return {"net_usd": None, "margin_pct": None, "missing": "commission_pct"}
        net = price * float(rate) / 100 * (1 - refund)
        return {"net_usd": round(net, 2), "margin_pct": None, "kind": "commission"}
    if m == "own":
        base = net_per_sale(price) or 0.0
        net = base - price * refund - float(c.get("support_usd") or 0)
        return {"net_usd": round(net, 2), "margin_pct": round(net / price * 100, 1),
                "kind": "own product"}
    need = [k for k in ("cost_usd", "shipping_usd", "fees_usd") if c.get(k) is None]
    if need:
        return {"net_usd": None, "margin_pct": None, "missing": ", ".join(need)}
    net = (price - float(c["cost_usd"]) - float(c["shipping_usd"]) - float(c["fees_usd"])
           - float(c.get("fulfilment_usd") or 0) - price * refund - float(c.get("ads_usd") or 0))
    return {"net_usd": round(net, 2), "margin_pct": round(net / price * 100, 1),
            "kind": "resale"}


def score(o: dict[str, Any], now: dt.datetime | None = None) -> dict[str, Any]:
    """The owner's weights. Unknown parts score low and say so; nothing is guessed."""
    now = now or dt.datetime.now(dt.UTC)
    ev = o.get("evidence") or []
    hosts = {_host(e["url"]) for e in ev}
    kinds = {e["kind"] for e in ev}
    parts, notes = {}, []
    parts["demand"] = min(1.0, len(hosts) / 3)
    if kinds & set(SALES_KINDS):
        parts["sales"] = 1.0
    elif sum(1 for e in ev if e["kind"] == "listing") >= 2:
        parts["sales"], _ = 0.4, notes.append("listed for sale, no sales evidence yet")
    else:
        parts["sales"], _ = 0.0, notes.append("no sales evidence")
    pr = profit(o)
    if pr["net_usd"] is None:
        parts["profit"], _ = 0.0, notes.append(f"profit unknown: needs {pr['missing']}")
    elif pr["net_usd"] <= 0:
        parts["profit"] = 0.0
    elif pr.get("margin_pct") is None:                       # commission: no margin %
        parts["profit"] = 1.0 if pr["net_usd"] >= 5 else 0.5
    else:
        parts["profit"] = 1.0 if pr["margin_pct"] >= 30 else 0.6 if pr["margin_pct"] >= 15 \
            else 0.3
    ful = o.get("fulfilment", "unknown")
    late = o.get("category_season") == "christmas" and (now.month, now.day) >= (12, 18)
    parts["fulfilment"] = {"digital": 1.0, "affiliate": 1.0, "local": 0.8,
                           "ship": 0.0 if late else 0.5}.get(ful, 0.0)
    if ful == "ship" and late:
        notes.append("too late to promise Christmas delivery by mail")
    parts["competition"] = {"low": 1.0, "medium": 0.5, "high": 0.2}.get(
        o.get("competition") or "", 0.5)
    if not o.get("competition"):
        notes.append("competition not measured")
    parts["fit"] = 1.0 if o.get("method") == "own" else 0.6 if o.get("method") == "affiliate" \
        else 0.4
    total = round(sum(WEIGHTS[k] * v for k, v in parts.items()), 1)
    return {"score": total, "parts": {k: round(v, 2) for k, v in parts.items()},
            "sources": len(hosts), "notes": notes, "profit": pr}


def _decide(o: dict[str, Any], now: dt.datetime) -> None:
    """Rejections first, then the two-source rule; the owner's own states are kept."""
    from .opportunity import REGULATED
    text = f"{o['name']} {o.get('category', '')} {o.get('notes', '')}"
    sc = score(o, now)
    o["scored"] = sc
    o["legal_review"] = bool(REGULATED.search(text))
    risks = []
    if EXCLUDED.search(text):
        risks.append("music is out of this initiative (the owner, 2026-12-21)")
    if REJECT.search(text):
        risks.append("looks counterfeit or unauthorized")
    if sc["profit"]["net_usd"] is not None and sc["profit"]["net_usd"] <= 0:
        risks.append("negative margin")
    o["risks"] = risks + (["regulated area: legal review first"] if o["legal_review"] else [])
    if o.get("state") in OWNER_STATES:
        return
    if risks:
        o["state"], o["next_action"] = "REJECTED", risks[0]
    elif not o.get("evidence"):
        o["state"], o["next_action"] = "DISCOVERED", "find evidence"
    elif sc["sources"] < 2:
        o["state"], o["next_action"] = "NEEDS_EVIDENCE", "find a second independent source"
    elif o["legal_review"] or sc["score"] < 60 or sc["profit"]["net_usd"] is None:
        o["state"] = "QUALIFIED"
        o["next_action"] = ("legal review first" if o["legal_review"] else
                            sc["notes"][0] if sc["notes"] else "raise the score")
    else:
        o["state"], o["next_action"] = "OWNER_REVIEW", "the owner decides: approve or reject"


def _signals_by_url(home: Path) -> dict[str, dict[str, Any]]:
    from . import trends as TR
    return {s["url"]: s for s in TR.signals(home) if s.get("url")}


def add_opportunity(home: Path, oid: str, *, name: str, category: str, method: str,
                    fulfilment: str, evidence: list[str], by: str,
                    price: float | None = None, notes: str = "",
                    now: dt.datetime | None = None) -> dict[str, Any]:
    """An opportunity with its evidence. Evidence must be pages BAU itself fetched (in the
    trend results): a link a model or anyone else typed in is not evidence."""
    if not by.startswith(("human:", "process:autopilot")):
        raise PermissionError("opportunities come from the owner or the autopilot's research")
    now = now or dt.datetime.now(dt.UTC)
    if not ID.match(oid):
        raise MerchantError("an id is 2-41 lowercase letters, digits and dashes")
    if method not in METHODS or fulfilment not in FULFILMENT:
        raise MerchantError(f"method is one of {', '.join(METHODS)}; fulfilment one of "
                            f"{', '.join(FULFILMENT)}")
    known = _signals_by_url(home)
    ev, dropped = [], []
    for url in dict.fromkeys(u.strip() for u in evidence if u.strip()):
        s = known.get(url)
        if s is None:
            dropped.append(url)
            continue
        ev.append({"url": url, "kind": evidence_kind(url), "title": s.get("title", ""),
                   "at": s.get("at")})
    if price is not None:
        # A price is kept only when it appears on a fetched page's title or description.
        shown = any(re.search(rf"\$\s?{re.escape(f'{price:g}')}\b",
                              f"{known[e['url']].get('title', '')} "
                              f"{known[e['url']].get('description', '')}") for e in ev)
        if not shown and not by.startswith("human:"):
            price = None
    season = next((k for k, (_, _, qs) in SEASONS.items()
                   if any(q in category.lower() for q in qs) or k in category.lower()), None)
    rows = opportunities(home)
    old = rows.get(oid, {})
    o = {**old, "id": oid, "name": name.strip()[:120], "category": category.strip()[:80],
         "category_season": season, "method": method, "fulfilment": fulfilment,
         "evidence": (old.get("evidence") or []) + [e for e in ev if e["url"] not in
                                                    {x["url"] for x in old.get("evidence", [])}],
         "price_usd": price if price is not None else old.get("price_usd"),
         "costs": old.get("costs") or {}, "notes": notes.strip()[:300] or old.get("notes", ""),
         "found_by": old.get("found_by", by),
         "found_at": old.get("found_at", now.isoformat(timespec="seconds")),
         "updated_at": now.isoformat(timespec="seconds"), "dropped_links": dropped}
    _decide(o, now)
    rows[oid] = o
    _save_opps(home, rows)
    return o


def set_opportunity(home: Path, oid: str, by: str, *, state: str | None = None,
                    price: float | None = None, competition: str | None = None,
                    costs: dict[str, float] | None = None,
                    now: dt.datetime | None = None) -> dict[str, Any]:
    """The owner's numbers and decisions: approve, activate, pause or reject; costs."""
    _human(by, "decides on an opportunity")
    now = now or dt.datetime.now(dt.UTC)
    rows = opportunities(home)
    if oid not in rows:
        raise MerchantError(f"no opportunity {oid!r} (bau merchant opps)")
    o = rows[oid]
    if state is not None:
        if state not in OWNER_STATES:
            raise MerchantError(f"you set one of {', '.join(OWNER_STATES)}")
        if state in ("APPROVED", "ACTIVE") and (o.get("risks") or
                                                score(o, now)["sources"] < 2):
            raise MerchantError("not with fewer than two sources or an open risk: "
                                + "; ".join(o.get("risks") or ["one source"]))
        o["state"] = state
        o["decided_by"], o["decided_at"] = by, now.isoformat(timespec="seconds")
    if price is not None:
        o["price_usd"] = price
    if competition is not None:
        if competition not in ("low", "medium", "high"):
            raise MerchantError("competition is low, medium or high")
        o["competition"] = competition
    if costs:
        o["costs"] = {**(o.get("costs") or {}), **costs}
    _decide(o, now)
    rows[oid] = o
    _save_opps(home, rows)
    return o


# ------------------------------------------------------------------ discovery


def active_queries(now: dt.datetime) -> list[tuple[str, str]]:
    """(season, query) for every season open today, Christmas first."""
    md = (now.month, now.day)
    out = []
    for season, (start, end, qs) in SEASONS.items():
        open_ = start <= md <= end if start <= end else (md >= start or md <= end)
        if open_:
            out += [(season, q) for q in qs]
    return out


def discover(home: Path, *, now: dt.datetime | None = None, find: Any = None,
             max_searches: int = DISCOVERY_MAX, audit: Any = None) -> dict[str, Any]:
    """One discovery cycle inside the owner's Firecrawl caps: each category asked of a
    different place in turn, no query repeated within a week, stops at the first refusal."""
    from . import trends
    now = now or dt.datetime.now(dt.UTC)
    find = find or trends.find
    st = _read(_dir(home) / "discovery.json", {})
    asked = st.get("asked", {})
    turn = st.get("turn", {})
    since = (now - dt.timedelta(days=REPEAT_DAYS)).isoformat()
    plan = []
    for season, q in active_queries(now):
        for i in range(len(SOURCES)):
            k = (int(turn.get(q, 0)) + i) % len(SOURCES)
            query = SOURCES[k].format(q=q)
            if asked.get(query, {}).get("at", "") < since:
                plan.append((season, q, query, k))
                break
    done, credits, new, stopped = [], 0, 0, None
    for season, q, query, k in plan[:max(0, max_searches)]:
        try:
            r = find(home, query, 10, now=now, audit=audit)
        except trends.TrendError as e:
            stopped = str(e)[:200]
            break
        asked[query] = {"at": now.isoformat(timespec="seconds"), "category": q,
                        "season": season}
        turn[q] = k + 1
        done.append(query)
        credits += int(r.get("credits") or 0)
        new += int(r.get("new") or 0)
    _dir(home).mkdir(parents=True, exist_ok=True)
    atomic_write_json(_dir(home) / "discovery.json", {"asked": asked, "turn": turn})
    return {"searched": done, "credits": credits, "new_results": new, "stopped": stopped}


def _category_of(home: Path) -> dict[str, tuple[str, str]]:
    """Trend-result query -> (season, category) for what discovery asked."""
    asked = _read(_dir(home) / "discovery.json", {}).get("asked", {})
    return {qq: (v.get("season", ""), v.get("category", "")) for qq, v in asked.items()}


# ------------------------------------------------------------------ the daily brief


def board(home: Path, now: dt.datetime | None = None, days: int = 7) -> dict[str, Any]:
    """The daily merchant brief: demand by category, opportunities by what they need, our
    products and partner offers beside them. Every number from a saved record."""
    from . import offers as OF
    from . import trends as TR
    now = now or dt.datetime.now(dt.UTC)
    since = (now - dt.timedelta(days=days)).isoformat()
    day_ago = (now - dt.timedelta(days=1)).isoformat()
    recent = [s for s in TR.signals(home) if str(s.get("at", "")) >= since]
    cats = _category_of(home)
    by_cat: dict[str, dict[str, Any]] = {}
    for s in recent:
        season, cat = cats.get(s.get("query", ""), ("", ""))
        if not cat:
            continue
        c = by_cat.setdefault(cat, {"category": cat, "season": season, "results": 0,
                                    "today": 0, "kinds": {}, "links": []})
        c["results"] += 1
        c["today"] += str(s.get("at", "")) >= day_ago
        k = evidence_kind(s["url"])
        c["kinds"][k] = c["kinds"].get(k, 0) + 1
        if len(c["links"]) < 4:
            c["links"].append({"title": s.get("title", ""), "url": s["url"], "kind": k})
    opps = list(opportunities(home).values())
    for o in opps:
        _decide(o, now)
    live = [o for o in opps if o["state"] != "REJECTED"]
    known_profit = [o for o in live if o["scored"]["profit"]["net_usd"] is not None]
    actions = []
    for o in sorted(live, key=lambda o: -o["scored"]["score"]):
        if len(actions) >= 3:
            break
        if o["state"] == "OWNER_REVIEW":
            actions.append(f"decide on {o['name']} (bau merchant opp {o['id']} --state "
                           "APPROVED or REJECTED)")
        elif o["state"] in ("NEEDS_EVIDENCE", "QUALIFIED", "DISCOVERED"):
            actions.append(f"{o['name']}: {o['next_action']}")
    if len(actions) < 3 and not opps:
        actions.append("no opportunities recorded yet: the producer proposes them from this "
                       "brief, or you add one (bau merchant opp-add)")
    ours = [{"id": p["id"], "name": p["name"], "status": p["status"],
             "net_per_sale_usd": net_per_sale(p.get("price_usd"))}
            for p in products(home).values()]
    partners = [{"id": o["id"], "product": o["product"], "merchant": o["merchant"],
                 "commission": o["commission"]} for o in OF.load(home).values()]
    return {
        "at": now.isoformat(timespec="seconds"), "days": days, "signals": len(recent),
        "new": sorted((o for o in live if o.get("found_at", "") >= day_ago),
                      key=lambda o: -o["scored"]["score"]),
        "demand": sorted(by_cat.values(), key=lambda c: (-c["today"], -c["results"])),
        "sales_evidence": [o for o in live if {e["kind"] for e in o["evidence"]}
                           & set(SALES_KINDS)],
        "margins": sorted(known_profit, key=lambda o: -(o["scored"]["profit"]["net_usd"])),
        "fast": [o for o in live if o.get("fulfilment") in ("digital", "local", "affiliate")],
        "affiliate_to_apply": [o for o in live if o.get("method") == "affiliate"],
        "suppliers": [o for o in live if o.get("method") in ("supplier", "resale")],
        "ours_to_make": [o for o in live if o.get("method") == "own"],
        "rejected": [o for o in opps if o["state"] == "REJECTED" or o.get("risks")],
        "actions": actions, "ours": ours, "partners": partners}


def _o_line(o: dict[str, Any]) -> str:
    sc = o["scored"]
    pr = sc["profit"]
    money = (f"nets ${pr['net_usd']} a sale ({pr['kind']})" if pr["net_usd"] is not None
             else f"profit unknown ({pr['missing']})")
    return (f"- {o['name']} [{o['state']}, score {sc['score']}/100, {sc['sources']} sources, "
            f"{o['method']}, {o['fulfilment']}], {money}")


def board_text(b: dict[str, Any]) -> str:
    def section(title: str, rows: list[str]) -> list[str]:
        return ["", title] + (rows or ["- none yet"])

    out = [f"BAUBSA daily merchant brief, {b['at'][:10]} ({b['signals']} research results "
           f"from the last {b['days']} days). Views, searches and listings are not sales."]
    out += section("1. NEW OPPORTUNITIES", [_o_line(o) for o in b["new"]])
    out += section("2. EMERGING DEMAND (by category)", [
        f"- {c['category']} ({c['season']}): {c['results']} results, {c['today']} today; "
        + ", ".join(f"{n} {k}" for k, n in sorted(c["kinds"].items()))
        for c in b["demand"][:8]])
    out += section("3. VERIFIED SALES EVIDENCE (sold listings, best-seller ranks)",
                   [_o_line(o) for o in b["sales_evidence"]])
    out += section("4. BEST KNOWN MARGINS", [_o_line(o) for o in b["margins"][:5]])
    out += section("5. FAST FULFILMENT (digital, local pickup, affiliate)",
                   [_o_line(o) for o in b["fast"][:5]])
    out += section("6. AFFILIATE OFFERS WORTH APPLYING FOR",
                   [_o_line(o) for o in b["affiliate_to_apply"][:5]])
    out += section("7. SUPPLIER AND RESALE OPPORTUNITIES",
                   [_o_line(o) for o in b["suppliers"][:5]])
    out += section("8. WHAT WE CAN MAKE FROM OUR OWN ASSETS",
                   [_o_line(o) for o in b["ours_to_make"][:5]]
                   + [f"- product line {p['name']} ({p['status']})" for p in b["ours"]])
    out += section("9. RISKS AND REJECTED", [
        f"- {o['name']}: {'; '.join(o['risks'])}" for o in b["rejected"][:8]])
    out += section("10. NEXT THREE ACTIONS", [f"- {a}" for a in b["actions"]])
    if b["partners"]:
        out += section("Offers you joined", [f"- {p['product']} by {p['merchant']}, "
                                             f"{p['commission']}" for p in b["partners"]])
    return "\n".join(out)


def evidence_text(b: dict[str, Any]) -> str:
    """The research results behind the brief: web text, handed over only as data."""
    rows = []
    for c in b["demand"]:
        for ln in c["links"]:
            rows.append(f"{c['category']} | {ln['kind']} | {ln['title']} | {ln['url']}")
    return "\n".join(rows)


NOVA_BRIEF = (
    "You are the merchant researcher. Below are today's merchant brief and the research "
    "results behind it (category | kind | title | link). Propose up to five product "
    "opportunities people are buying now (Christmas first, then New Year, then year-round; "
    "nothing to do with music). One line each, exactly:\n"
    "OPPORTUNITY: product name | category | affiliate, resale, supplier or own | digital, "
    "local, affiliate, ship or unknown | link, link (only links from the results below; at "
    "least two from different sites) | price in dollars if a result shows it, else blank\n"
    "Then two sentences on which commercial method fits each and why. Views, searches and "
    "listings are not sales; do not call them sales. Invent no prices, reviews, sales numbers "
    "or delivery dates. No counterfeit, unauthorized or unsafe products. Research only: you "
    "buy nothing, contact no supplier and publish nothing.\n\n")
OPP_LINE = re.compile(r"^\s*OPPORTUNITY:\s*(.+)$", re.M)


def collect(home: Path, report: str, now: dt.datetime | None = None) -> dict[str, Any]:
    """Turn the producer's OPPORTUNITY lines into records. Links not in BAU's own research
    results are dropped, and a line left with none is not recorded."""
    now = now or dt.datetime.now(dt.UTC)
    kept, skipped = [], []
    for m in OPP_LINE.finditer(report or ""):
        parts = [p.strip() for p in m.group(1).split("|")]
        if len(parts) < 5:
            skipped.append(m.group(1)[:80])
            continue
        name, cat, method, ful, links = parts[:5]
        price_s = parts[5] if len(parts) > 5 else ""
        method, ful = method.lower(), ful.lower()
        if method not in METHODS or ful not in FULFILMENT:
            skipped.append(name[:80])
            continue
        oid = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:41]
        if len(oid) < 2:
            continue
        try:
            price = float(re.sub(r"[^0-9.]", "", price_s)) if re.search(r"\d", price_s) else None
        except ValueError:
            price = None
        urls = re.findall(r"https?://\S+", links)
        known = _signals_by_url(home)
        if not any(u.rstrip(",") in known for u in urls):
            skipped.append(f"{name[:60]} (no link from BAU's own research)")
            continue
        o = add_opportunity(home, oid, name=name, category=cat, method=method, fulfilment=ful,
                            evidence=[u.rstrip(",") for u in urls], price=price,
                            by="process:autopilot", now=now)
        kept.append(o["id"])
    return {"recorded": kept, "skipped": skipped}


def tick(home: Path, *, now: dt.datetime | None = None, assign: Any = None,
         find: Any = None, task: Any = None, audit: Any = None) -> int:
    """Once a day: collect yesterday's proposals, run a discovery cycle (only while the
    owner's research switch is on: `bau offers auto on`), write the brief, and give it to
    the producer. Returns 1 when the brief went out."""
    from . import offers as OF
    from .governor import hold_reason
    from .station import is_station
    now = now or dt.datetime.now(dt.UTC)
    if is_station() or hold_reason(home) is not None:
        return 0
    st_path = _dir(home) / "board_state.json"
    st = _read(st_path, {})
    if st.get("day") == now.date().isoformat():
        return 0
    if st.get("task"):
        if task is None:
            from . import workstation as W

            def task(tid: str) -> dict[str, Any] | None:
                return next((t for t in W._load(home)["tasks"] if t["id"] == tid), None)
        t = task(st["task"])
        if t and t.get("status") in ("done", "review"):
            st["collected"] = collect(home, str(t.get("report") or t.get("result") or ""), now)
            st["task"] = None
    if OF.auto(home)["on"]:
        st["discovery"] = discover(home, now=now, find=find, audit=audit)
    b = board(home, now)
    text = board_text(b)
    _dir(home).mkdir(parents=True, exist_ok=True)
    (_dir(home) / "board.md").write_text(text + "\n")
    if not b["signals"] and not b["ours"] and not b["partners"] and not opportunities(home):
        st["note"] = "nothing researched yet"          # tried again on the next run
        atomic_write_json(st_path, st)
        return 0
    from .agents import untrusted
    wrapped, _ = untrusted("firecrawl search results", evidence_text(b) or "(none)")
    if assign is None:
        from .workstation import assign
    try:
        t = assign(home, "producer", NOVA_BRIEF + text + "\n\n" + wrapped, "process:autopilot",
                   kind="draft", source_note="merchant brief")
        st.update(day=now.date().isoformat(), task=t.get("id"), note=None)
        sent = 1
    except (KeyError, ValueError, PermissionError) as e:   # e.g. the producer not approved
        st.update(day=now.date().isoformat(), task=None, note=f"not sent: {e}"[:200])
        sent = 0
    atomic_write_json(st_path, st)
    if audit is not None and sent:
        audit.append("merchant.brief", "process:autopilot", {"task": st["task"]})
    return sent
