"""The department desk: what each department needs to know, in one read-only answer.

The owner's ask (2026-12-26): every part of the workstation should know what it can do, where
its work stands and what waits on him, with the connected sites' own data, so the business
runs from one picture. Jarvis's `desk` tool and the workers' `data.desk` tool both answer
from here.

Each department answers the same way: what it is for (`about`), what BAU does by itself
(`bau_does`), what only the owner does (`owner_does`), where things stand now (`state`) and
the next step (`next`). It only reads: BAU's own records on this computer, and for connected
accounts the platforms' own read endpoints, at most once every 15 minutes (`LIVE_MINUTES`),
the answer kept in `BAU_HOME/desk/live.json`. Nothing is posted, sent, bought or changed. No
customer email, address or phone number is in any answer.

Platform facts (read 2026-12-26):
- Gumroad GET /v2/products (gumroad.com/api): "Retrieve all of the existing products for the
  authenticated user", each with name, published, price (cents), formatted_price, short_url,
  and with the view_sales or account scope sales_count and sales_usd_cents. It also lists
  products made on Gumroad's own site, which BAU's product list does not hold.
- TikTok POST /v2/post/publish/creator_info/query/ (already used by `tiktok.py`): the signed-in
  creator's username, nickname, privacy options and longest video.
- YouTube: BAU asks only for youtube.upload (`youtube.SCOPE`), which cannot read the channel's
  numbers, so the desk says connected or not and nothing more.
"""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from typing import Any

from .home import atomic_write_json

LIVE_MINUTES = 15

DEPARTMENTS = ("sales", "services", "affiliate", "clips", "products", "platforms", "floor")

ABOUT: dict[str, dict[str, Any]] = {
    "sales": {
        "about": "Finding local businesses that lose customers on their own website, and "
                 "the first message to each (the prospect hunt).",
        "bau_does": ["searches the owner's trades in his cities every 6 hours once he "
                     "switches it on", "reads each business's own pages and scores the gaps "
                     "with proof", "writes the first message and the follow-ups"],
        "owner_does": ["keeps or drops each lead (bau hunt keep / drop)",
                       "sends every message himself", "marks replies and wins"]},
    "services": {
        "about": "The four service packages sold by PayPal invoice, and the reports the "
                 "researcher delivers.",
        "bau_does": ["sends the PayPal invoice on the owner's Accept", "sees the payment",
                     "gives the paid order to the researcher", "puts the report on a card"],
        "owner_does": ["sets each price (bau services offer)", "takes the order "
                       "(bau services order)", "sends the finished report to the customer"]},
    "affiliate": {
        "about": "Affiliate offers (Impact first) and the trend results that rank them.",
        "bau_does": ["searches trends within the owner's credit caps", "ranks each offer by "
                     "evidence", "sends the top offers to the producer as video drafts, once a "
                     "week each", "counts commissions from Impact's report after the lock date"],
        "owner_does": ["adds each offer and its link (bau offers add)", "posts every video",
                       "imports Impact's action report (bau offers import)"]},
    "clips": {
        "about": "Paid clipping campaigns: vertical clips cut from the campaign's footage.",
        "bau_does": ["cuts clips from new streams or the shared footage folder",
                     "adds the #ad and paid-clip lines", "puts each clip, or a batch, on a "
                     "card"],
        "owner_does": ["joins each campaign and copies it in (bau clips campaign)",
                       "chooses privacy and presses Accept to post", "submits each posted "
                       "link to the campaign"]},
    "products": {
        "about": "Digital products on Gumroad, the owner's own product lines and how-to "
                 "guides.",
        "bau_does": ["drafts one product a day", "writes guide chapters from the owner's "
                     "notes", "uploads a product on the owner's Accept", "counts each sale "
                     "once"],
        "owner_does": ["adds the finished file and its price (bau gumroad add)",
                       "builds and posts guides (bau guides build / post)"]},
    "platforms": {
        "about": "Which sites BAU is signed in to, and what each one answered last.",
        "bau_does": ["checks each connection with a real call", "renews sign-ins that can "
                     "renew themselves"],
        "owner_does": ["signs in at a terminal (bau tiktok login, bau youtube login, "
                       "bau fanvue login)", "sets keys (sudo bau keys set NAME)"]},
    "floor": {
        "about": "The workers on the workstation floor: their health and their open work.",
        "bau_does": ["runs one approved task per shift and checks every result",
                     "gives a stuck worker's tasks to a successor"],
        "owner_does": ["approves each worker's folder", "answers work waiting for his yes"]},
}


def _now(now: dt.datetime | None = None) -> dt.datetime:
    return now or dt.datetime.now(dt.UTC)


def _safe(fn: Any, *a: Any, **kw: Any) -> Any:
    """One source that fails says so in its own place; the rest of the desk still answers."""
    try:
        return fn(*a, **kw)
    except Exception as e:  # noqa: BLE001 - the error is the answer for that source
        return {"error": f"{type(e).__name__}: {e}"[:200]}


# ------------------------------------------------------------------ live reads

def _live(home: Path, name: str, fetch: Any, now: dt.datetime | None = None) -> dict[str, Any]:
    """`fetch()` at most once every LIVE_MINUTES; the saved answer with its time otherwise."""
    path = home / "desk" / "live.json"
    try:
        saved = json.loads(path.read_text())
    except (OSError, ValueError):
        saved = {}
    rec = saved.get(name) or {}
    at = rec.get("at", "")
    if at and _now(now) - dt.datetime.fromisoformat(at) < dt.timedelta(minutes=LIVE_MINUTES):
        return rec
    rec = {"at": _now(now).isoformat(timespec="seconds"), **_safe(fetch)}
    saved[name] = rec
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_json(path, saved)
    return rec


def gumroad_products(client: Any) -> dict[str, Any]:
    keep = ("name", "published", "formatted_price", "short_url", "sales_count",
            "sales_usd_cents")
    rows = client.call("GET", "/products").get("products") or []
    return {"products": [{k: p.get(k) for k in keep} for p in rows if not p.get("deleted")]}


def tiktok_creator(client: Any) -> dict[str, Any]:
    info = client.creator_info()
    return {k: info.get(k) for k in ("creator_username", "creator_nickname",
                                     "privacy_level_options", "max_video_post_duration_sec")}


# ------------------------------------------------------------------ each department

def sales(home: Path, **_: Any) -> dict[str, Any]:
    from . import hunt, prospects
    from .services import prices
    s = hunt.settings(home)
    today = hunt.today(home)
    price = prices(home)
    best = sorted(hunt.candidates(home), key=lambda c: -c.get("score", 0))[:10]
    state = {"hunt_on": bool(s.get("on")), "cities": s.get("cities", []),
             "trades": s.get("trades", []), "last_run": today.get("last_run"),
             "leads_to_review": len(hunt.candidates(home)),
             # each lead with what its own pages lacked, so a first message can name it
             "top_leads": [{"id": c["id"], "name": c["name"], "url": c["url"],
                            "trade": c.get("trade"), "city": c.get("city"),
                            "score": c.get("score"), "offer": c.get("offer"),
                            "offer_price": price.get(c.get("offer", "")),
                            "gaps": [g.get("said") for g in c.get("signals") or []]}
                           for c in best],
             "kept": prospects.counts(home),
             "messages_to_send": len(today["to_send"]),
             "follow_ups_due": len(today["follow_ups"])}
    if not s.get("cities"):
        nxt = "choose cities and trades: bau hunt setup --city \"CITY, ST\" --trade TRADE"
    elif state["leads_to_review"]:
        nxt = f"review {state['leads_to_review']} leads: bau hunt today"
    elif state["follow_ups_due"]:
        nxt = f"send {state['follow_ups_due']} follow-ups"
    else:
        nxt = "nothing waiting; the hunt runs every 6 hours" if s.get("on") else \
            "switch the hunt on: bau hunt setup --on"
    return {"state": state, "next": nxt}


def services(home: Path, **_: Any) -> dict[str, Any]:
    from . import services as SV
    orders = SV.orders(home)
    by: dict[str, int] = {}
    for o in orders:
        by[o.get("status", "?")] = by.get(o.get("status", "?"), 0) + 1
    prices = SV.prices(home)
    state = {"offers": {k: {"name": v.get("name"), "price": prices.get(k)}
                        for k, v in SV.OFFERS.items()},
             "orders_by_status": by}
    unpriced = [k for k in SV.OFFERS if not prices.get(k)]
    nxt = (f"set a price for {', '.join(unpriced)}: bau services offer" if unpriced else
           "take an order when a lead says yes: bau services order" if not orders else
           "orders move by themselves; check the cards in Jarvis")
    return {"state": state, "next": nxt}


def affiliate(home: Path, **_: Any) -> dict[str, Any]:
    from . import offers, trends
    try:
        sent = json.loads((home / "offers" / "missions.json").read_text())
    except (OSError, ValueError):
        sent = {}
    got = _safe(offers.rank, home)
    ranked = {r["name"]: r for r in got} if isinstance(got, list) else {}
    rows = []
    for o in offers.load(home).values():
        r = ranked.get(o["id"], {})
        rows.append({"id": o["id"], "network": o["network"], "merchant": o["merchant"],
                     "product": o["product"], "commission": o["commission"],
                     "link": o["link"], "disclosure": o.get("disclosure"),
                     "channels": o.get("channels"), "keywords": o.get("keywords"),
                     "legal_review": bool(o.get("legal_review_required")),
                     "verdict": r.get("recommended_action"), "score": r.get("score"),
                     "evidence": len(r.get("evidence") or []),
                     "last_sent_to_producer": (sent.get(o["id"]) or {}).get("at")
                     if isinstance(sent.get(o["id"]), dict) else sent.get(o["id"])})
    caps, spent = trends.caps(home), _safe(trends.spent, home)
    state = {"offers": rows, "trend_caps": caps, "trend_credits_spent": spent,
             "trend_results_saved": len(trends.signals(home)),
             "auto_missions": offers.auto(home).get("on"),
             "commissions": _safe(offers.report, home)}
    if not rows:
        nxt = "add an offer: bau offers add"
    elif not caps.get("daily"):
        nxt = "set the trend credit caps: bau trends cap --daily N --monthly N"
    elif not any(r["evidence"] for r in rows):
        nxt = "find trend evidence: bau trends find \"KEYWORD\""
    else:
        nxt = "the producer drafts the top offers weekly; post the drafts you like"
    return {"state": state, "next": nxt}


def clips(home: Path, **_: Any) -> dict[str, Any]:
    from . import clips as CL
    items = CL.items(home)
    camps = []
    for cid, c in CL.campaigns(home).items():
        folder = Path(c["footage"]) if c.get("footage") else None
        files = (sum(1 for p in folder.iterdir() if p.is_file())
                 if folder and folder.is_dir() else None)
        mine = [i for i in items if i.get("campaign") == cid]
        by: dict[str, int] = {}
        for i in mine:
            by[i["status"]] = by.get(i["status"], 0) + 1
        camps.append({"id": cid, "name": c.get("name"), "network": c.get("network"),
                      "url": c.get("url"), "platforms": c.get("platforms"),
                      "payout": [c.get("min_payout"), c.get("max_payout")],
                      "rate_per_1k": c.get("rate_per_1k"), "per_day": c.get("per_day"),
                      "engine": c.get("engine"), "footage_files": files,
                      "caption": c.get("caption"), "hashtags": c.get("hashtags"),
                      "seconds": c.get("seconds"),
                      "clips_by_status": by})
    waiting = sum(1 for i in items if i["status"] == "REVIEW")
    state = {"campaigns": camps, "clips_waiting_for_owner": waiting,
             "chopify": CL.chopify_ready(home) or "ready"}
    if not camps:
        nxt = "join a campaign and copy it in: bau clips campaign"
    elif waiting:
        nxt = f"{waiting} clips wait for your Accept in Jarvis"
    elif any(c["footage_files"] == 0 for c in camps):
        nxt = "a campaign's footage folder is empty: the clips start once its footage is in"
    else:
        nxt = "clips are cut each autopilot run"
    return {"state": state, "next": nxt}


def products(home: Path, *, gumroad_client: Any = None, now: dt.datetime | None = None,
             **_: Any) -> dict[str, Any]:
    from . import guides, gumroad, merchant
    bau_list = [{"name": p.get("name"), "status": p.get("status"), "price": p.get("price")}
                for p in gumroad.products(home)]
    live: dict[str, Any] = {"note": "Gumroad is not connected"}
    if gumroad.status(home).get("connected"):
        live = _live(home, "gumroad_products",
                     lambda: gumroad_products(gumroad_client or gumroad.GumroadClient()), now)
    on_gumroad = live.get("products") or []
    state = {"on_gumroad": on_gumroad, "in_bau_list": bau_list,
             "gumroad_checked_at": live.get("at"), "gumroad_error": live.get("error"),
             "sales_total": sum(int(p.get("sales_count") or 0) for p in on_gumroad),
             "revenue_usd": round(sum(int(p.get("sales_usd_cents") or 0)
                                      for p in on_gumroad) / 100, 2),
             "product_lines": list(merchant.products(home)),
             "guides": [{"id": g.get("id"), "title": g.get("title")}
                        for g in guides.guides(home)]}
    published = [p for p in on_gumroad if p.get("published")]
    nxt = ("connect Gumroad: sudo bau keys set GUMROAD_ACCESS_TOKEN"
           if live.get("note") else
           "add a finished product: bau gumroad add" if not published else
           f"{len(published)} products live; share their links")
    return {"state": state, "next": nxt}


def platforms(home: Path, *, tiktok_client: Any = None, now: dt.datetime | None = None,
              **_: Any) -> dict[str, Any]:
    from . import gumroad, paypal, youtube
    from .integrations import state as istate
    tk = _safe(istate, "tiktok", home)
    fv = _safe(istate, "fanvue", home)
    yt = _safe(lambda: youtube.YouTubeClient(home, creds=("", "")).connected())
    state: dict[str, Any] = {
        "gumroad": {k: gumroad.status(home).get(k) for k in ("connected", "account",
                                                             "checked_at")},
        "paypal": {k: paypal.status(home).get(k) for k in ("mode", "connected",
                                                           "checked_at")},
        "youtube": {"connected": yt if isinstance(yt, bool) else False,
                    "note": "uploads only; the channel's numbers need a read scope BAU "
                            "does not ask for"},
        "tiktok": {"state": tk.get("state"), "why": tk.get("why") or tk.get("error")},
        "fanvue": {"state": fv.get("state"), "why": fv.get("why") or fv.get("error")},
    }
    if tk.get("state") in ("AUTHENTICATED", "API_VERIFIED", "REFRESH_REQUIRED"):
        from .tiktok import TikTokClient
        state["tiktok"]["creator"] = _live(
            home, "tiktok_creator", lambda: tiktok_creator(tiktok_client or TikTokClient(home)),
            now)
    off = [n for n, v in state.items()
           if not (v.get("connected") or v.get("state") in ("AUTHENTICATED", "API_VERIFIED",
                                                            "REFRESH_REQUIRED"))]
    nxt = f"not connected: {', '.join(off)}" if off else "every site is connected"
    return {"state": state, "next": nxt}


def floor(home: Path, **_: Any) -> dict[str, Any]:
    from .workstation import OPEN, _approval, _load
    from .world import look
    st = _load(home)
    workers = []
    for w in st["workers"]:
        tasks = [t for t in st["tasks"] if t["role"] == w["role"]]
        workers.append({"name": w["name"], "role": w["role"], "look": look(w["role"]),
                        "health": w["health"],
                        "status": w["status"], "approval": _approval(w["role"], home)[0],
                        "open_tasks": sum(t["status"] in OPEN for t in tasks),
                        "waiting_for_owner": sum(t["status"] in ("held", "waiting_owner")
                                                 for t in tasks)})
    weak = [w["name"] for w in workers if w["health"] < 40]
    unapproved = [w["role"] for w in workers if w["approval"] != "approved"]
    nxt = (f"approve these workers on their cards in Jarvis: {', '.join(unapproved)}"
           if unapproved else f"low health: {', '.join(weak)}" if weak else
           "the floor is working")
    return {"state": {"workers": workers}, "next": nxt}


READERS = {"sales": sales, "services": services, "affiliate": affiliate, "clips": clips,
           "products": products, "platforms": platforms, "floor": floor}


def desk(home: Path, department: str = "all", **kw: Any) -> dict[str, Any]:
    """One department's desk, or every one (`all`): about, bau_does, owner_does, state, next."""
    names = DEPARTMENTS if department in ("all", "", None) else (department,)
    out: dict[str, Any] = {}
    for d in names:
        if d not in READERS:
            raise ValueError(f"no department {d!r}; have {', '.join(DEPARTMENTS)} or all")
        got = _safe(READERS[d], home, **kw)
        out[d] = {**ABOUT[d], **(got if "state" in got else {"state": got, "next": None})}
    return out
