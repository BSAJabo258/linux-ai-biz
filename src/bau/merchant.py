"""BAU as its own merchant (`bau merchant`, the owner's direction 2026-12-21: "BAUBSA should
become its own merchant"; our own products first, affiliate offers second).

Two inventories:
  ours      products made from the owner's own work (beats, kits, MIDI, designs, templates),
            sold through his own store (Gumroad today: docs/GUMROAD.md);
  partners  affiliate offers he joined (src/bau/offers.py), where the merchant fulfils.

What is here:
  scan      the owner points at a folder; BAU lists what is in it by kind (audio, MIDI,
            projects, images, documents), read only. Nothing is uploaded, moved or changed.
  products  product lines the owner adds (name, price, keywords, which folders and kinds).
  package   a product's files into a zip, plus a small free sampler zip, ready for
            `bau gumroad add`. Only on the owner's word that every file is his own work:
            selling someone else's samples is not ours to do.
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
LINES = ("music", "workflow", "design", "apparel", "software", "research", "other")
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


# ------------------------------------------------------------------ the board


def board(home: Path, now: dt.datetime | None = None, days: int = 7) -> dict[str, Any]:
    """Trend evidence of the last ``days`` beside what we own and what we promote."""
    from . import offers as OF
    from . import trends as TR
    now = now or dt.datetime.now(dt.UTC)
    since = (now - dt.timedelta(days=days)).isoformat()
    recent = [s for s in TR.signals(home) if str(s.get("at", "")) >= since]

    def evidence(words: list[str]) -> list[dict[str, Any]]:
        out = []
        for s in recent:
            text = f"{s.get('title', '')} {s.get('description', '')}".lower()
            if any(w in text for w in words):
                out.append({"title": s.get("title", ""), "url": s.get("url", "")})
        return out

    matched: set[str] = set()
    ours = []
    for p in products(home).values():
        ev = evidence(p["keywords"])
        matched |= {e["url"] for e in ev}
        ours.append({"id": p["id"], "name": p["name"], "line": p["line"],
                     "status": p["status"], "price_usd": p.get("price_usd"),
                     "net_per_sale_usd": net_per_sale(p.get("price_usd")),
                     "evidence": len(ev), "links": [e["url"] for e in ev[:3]]})
    partners = []
    for o in OF.load(home).values():
        ev = evidence(o.get("keywords") or [])
        matched |= {e["url"] for e in ev}
        partners.append({"id": o["id"], "product": o["product"], "merchant": o["merchant"],
                         "commission": o["commission"], "evidence": len(ev),
                         "links": [e["url"] for e in ev[:3]],
                         "net_per_1000_views": "unknown: clicks and sales not measured yet",
                         "legal_review": bool(o.get("legal_review_required"))})
    ours.sort(key=lambda r: -r["evidence"])
    partners.sort(key=lambda r: -r["evidence"])
    unmet = [{"title": s.get("title", ""), "url": s.get("url", "")} for s in recent
             if s.get("url") not in matched][:10]
    return {"at": now.isoformat(timespec="seconds"), "days": days,
            "signals": len(recent), "ours": ours, "partners": partners,
            "demand_we_do_not_serve_yet": unmet}


def board_text(b: dict[str, Any]) -> str:
    lines = [f"Commercial opportunity board, {b['at'][:10]} ({b['signals']} trend results "
             f"from the last {b['days']} days)", "", "OURS (we make it, we set the price):"]
    for r in b["ours"] or [{"none": True}]:
        if r.get("none"):
            lines.append("- none yet: the owner adds product lines (bau merchant add)")
            continue
        net = f"nets ${r['net_per_sale_usd']} a sale" if r["net_per_sale_usd"] else "no price yet"
        lines.append(f"- {r['name']} [{r['line']}, {r['status']}], {net}, "
                     f"{r['evidence']} trend results: {' '.join(r['links'])}")
    lines += ["", "PARTNERS (we refer it, the merchant fulfils):"]
    for r in b["partners"] or [{"none": True}]:
        if r.get("none"):
            lines.append("- none yet: the owner adds offers he joined (bau offers add)")
            continue
        lines.append(f"- {r['product']} by {r['merchant']}, {r['commission']}, "
                     f"{r['evidence']} trend results"
                     + (", legal review first" if r["legal_review"] else "")
                     + f": {' '.join(r['links'])}")
    lines += ["", "DEMAND WE DO NOT SERVE YET:"]
    lines += [f"- {u['title']} {u['url']}" for u in b["demand_we_do_not_serve_yet"]] or ["- none"]
    return "\n".join(lines)


NOVA_BRIEF = (
    "From the commercial opportunity board below, pick up to three pairings of real demand "
    "(a trend result with its link) with something we own or promote. For each: which product "
    "or offer, why the link shows people want it, and one short video idea for it (hook, "
    "three beats, the call to action, and the disclosure line if it is an affiliate offer). "
    "Then name one product we could make from our own work for the demand we do not serve "
    "yet, or say plainly that nothing fits. Use only facts from the board and its links; no "
    "invented results, reviews or earnings. Drafts only: the owner lists, prices and posts.\n\n")


def tick(home: Path, *, now: dt.datetime | None = None, assign: Any = None,
         audit: Any = None) -> int:
    """Once a day: write the board and give it to the producer. Returns 1 when sent."""
    from .governor import hold_reason
    from .station import is_station
    now = now or dt.datetime.now(dt.UTC)
    if is_station() or hold_reason(home) is not None:
        return 0
    from . import offers as OF
    if not products(home) and not OF.load(home):
        return 0
    st_path = _dir(home) / "board_state.json"
    st = _read(st_path, {})
    if st.get("day") == now.date().isoformat():
        return 0
    b = board(home, now)
    text = board_text(b)
    _dir(home).mkdir(parents=True, exist_ok=True)
    (_dir(home) / "board.md").write_text(text + "\n")
    if assign is None:
        from .workstation import assign
    try:
        t = assign(home, "producer", NOVA_BRIEF + text, "process:autopilot", kind="draft",
                   source_note="merchant board")
        st.update(day=now.date().isoformat(), task=t.get("id"), note=None)
        sent = 1
    except (KeyError, ValueError, PermissionError) as e:   # e.g. the producer not approved
        st.update(day=now.date().isoformat(), task=None, note=f"not sent: {e}"[:200])
        sent = 0
    atomic_write_json(st_path, st)
    if audit is not None and sent:
        audit.append("merchant.board", "process:autopilot", {"task": st["task"]})
    return sent
