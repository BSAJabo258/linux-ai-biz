"""Is the money machine running? (the owner, 2026-11-18: "test all values to make sure this is
money making ready ... I don't see no activities").

Every link from the creator to Fanvue earnings, in the order the money flows, each read live
from its real record on this computer, with the exact fix when it is not ready. Nothing here
changes anything: ``bau money`` only looks. The operations world shows the same score.

The links that must all be ready before Jarvis can earn by himself:
  creator profile -> boss model -> pictures running -> Fanvue app keys -> Fanvue connected ->
  prices -> autopilot on -> autopost on -> no HOLD
Then what has really happened: posts waiting for you, queued, posted, money received.

Every channel (the owner, 2026-12-14: "the best money making system, all sections firing"):
``channels`` reads each way BAU can earn the same way, one line each with its next fix and
the money really received from it (ledger rows by their ``factory``): the services
(lead recovery, receptionist, reputation and QuickStart through PayPal, with the
prospects), Fanvue, campaign clips and the paid-task scout; the channels not built yet are
said, never shown as running.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

Probe = Callable[[str], Any]


def _probe(what: str) -> Any:
    """Live facts about this computer, read-only."""
    from . import setup_steps
    if what == "pictures_running":
        return setup_steps._answers("http://127.0.0.1:8188/system_stats")
    if what == "pictures_installed":
        return setup_steps.pictures_installed()
    if what == "pictures_laptop":
        from .media import sdcpp
        return sdcpp.ready()
    if what == "autopilot_timer":
        return bool(setup_steps._probe("autopilot"))
    if what == "face_ready":
        from .media import comfy
        return comfy.face_ready()
    if what == "fanvue_keys":
        from . import fanvue
        try:
            fanvue.app_credentials()
        except fanvue.FanvueError:
            return False
        return True
    if what.startswith("paypal_keys_"):
        from . import paypal
        try:
            paypal.app_credentials(what.removeprefix("paypal_keys_"))
        except paypal.PayPalError:
            return False
        return True
    if what == "gumroad_token":
        from . import gumroad
        try:
            gumroad.access_token()
        except gumroad.GumroadError:
            return False
        return True
    if what == "firecrawl_key":
        from . import trends
        try:
            trends.api_key()
        except trends.TrendError:
            return False
        return True
    if what == "youtube_keys":
        from . import youtube
        try:
            youtube.app_credentials()
        except youtube.YouTubeError:
            return False
        return True
    raise ValueError(what)


def _boss(home: Path) -> tuple[bool, str]:
    from . import team
    from .registry import CapabilityRegistry
    boss = team.show(home).get("boss")
    if not boss:
        return False, "no boss model named"
    p = home / "registry" / "capabilities.yaml"
    rec = CapabilityRegistry(p).data.get("model", {}).get(boss, {}) if p.exists() else {}
    if rec.get("status") not in ("APPROVED", "ACTIVE"):
        return False, f"{boss} is not approved (status {rec.get('status') or 'unknown'})"
    return True, boss


def links(home: Path, probe: Probe | None = None) -> list[dict[str, Any]]:
    """Each link: name, ok, what it found, and the fix (the exact command or card)."""
    import yaml

    from . import autopilot, fanvue, setup_steps
    from .governor import hold_reason
    probe = probe or _probe
    out: list[dict[str, Any]] = []

    def add(name: str, ok: bool, found: str, fix: str) -> None:
        out.append({"link": name, "ok": bool(ok), "found": found, "fix": "" if ok else fix})

    prof_path = setup_steps._profile(home)
    prof = (yaml.safe_load(prof_path.read_text()) or {}) if prof_path else {}
    add("creator profile", prof_path is not None,
        prof_path.name if prof_path else "none",
        "bau creator init, then fill in her details (docs/VIRTUAL-CREATOR.md)")
    ok, found = _boss(home)
    add("boss model (writes captions, runs the agents)", ok, found,
        "approve a local model after its benchmark, then: bau team set --boss MODEL (docs/TEAM.md)")
    running = bool(probe("pictures_running"))
    laptop = not running and bool(probe("pictures_laptop"))   # starts for each picture
    add("pictures (ComfyUI on this computer)", running or laptop,
        "running" if running else "ready on the processor (starts for each picture)" if laptop
        else ("installed, not running" if probe("pictures_installed") else "not set up"),
        "sudo systemctl start bau-pictures.service" if probe("pictures_installed")
        else "press Accept on the 'Set up pictures on this computer' card in Jarvis")
    if prof_path is not None:
        from .face import locked
        installed = bool(probe("face_ready"))
        face = locked(home, prof) is not None
        add("her face lock (same woman in every sfw picture)", installed and face,
            "locked" if face and installed else ("locked, face nodes not installed" if face
                                                 else "not locked"),
            "bau creator face draw, then bau creator face pick N" if installed
            else "sudo bash bau-face-setup.sh (docs/PICTURES.md)")
    keys = bool(probe("fanvue_keys"))
    add("Fanvue app keys", keys, "on this computer" if keys else "missing",
        "press Accept on the 'Make your Fanvue app' card in Jarvis (docs/FANVUE.md)")
    # The same shared sign-in the terminal, Jarvis and the autopilot use (credentials.py).
    sign_in = fanvue.TokenStore(home).store.state()
    add("Fanvue connected", sign_in == "present",
        {"present": "connected", "missing": "not connected",
         "unreadable": "signed in, but this account cannot read the sign-in"}[sign_in],
        "bau fanvue status (it names the exact fix), then bau fanvue login if asked")
    if sign_in == "present":          # chat needs the permissions added 2026-11-20
        granted = set(str((fanvue.TokenStore(home).load() or {}).get("scope", "")).split())
        missing = [x for x in fanvue.CHAT_SCOPES if x not in granted]
        add("fan chat (sign-in allows chat)", not missing,
            "allowed" if not missing else "signed in before fan chat existed",
            "bau fanvue login (once more, so Fanvue lets her answer fans)")
    prices = prof.get("prices") or {}
    add("prices", bool(prices), ", ".join(f"{k} ${v}" for k, v in prices.items()) or "not set",
        "press Accept on the 'Set your Fanvue prices' card in Jarvis")
    timer = bool(probe("autopilot_timer"))
    paused = bool(autopilot.status(home).get("paused"))
    add("autopilot (works every 30 minutes)", timer and not paused,
        "paused by you" if timer and paused else ("on" if timer else "off"),
        "bau autopilot resume" if timer else
        "press Accept on the 'Let Jarvis work on his own' card in Jarvis")
    choice = fanvue.autopost_choice(home) or {}
    add("autopost (Fanvue posts by themselves)", bool(choice.get("on")),
        (f"on, {choice.get('per_day')} a day to {choice.get('audience')}" if choice.get("on")
         else "off"),
        "bau fanvue autopost on --audience subscribers --per-day 1 (or the card in Jarvis)")
    held = hold_reason(home)
    add("no HOLD", held is None, held or "none", "bau governor release (after you check why)")
    return out


def activity(home: Path) -> dict[str, Any]:
    """What has really happened: the queue and the money received, from the records."""
    import datetime as dt

    from . import fanvue
    from .automaton import _rows
    from .economics import received_usd
    q = fanvue.Queue(home)
    items = q.items()
    rows = _rows(home / "economics" / "revenue.jsonl", dt.datetime(1970, 1, 1, tzinfo=dt.UTC))
    from . import fan_chat
    return {"waiting_for_you": len(q.review()), "queued": len(q.pending()),
            "posted": sum(i["status"] == "POSTED" for i in items),
            "money_received_usd": round(sum(received_usd(r) for r in rows), 2),
            "chat": fan_chat.summary(home)}


NOT_BUILT = ("outreach from BAU itself (no sending account: you contact prospects yourself)",)


def _received(home: Path) -> dict[str, float]:
    """Money really received per channel, from the ledger's own rows (``factory``)."""
    import datetime as dt

    from .automaton import _rows
    from .economics import received_usd
    got: dict[str, float] = {}
    for r in _rows(home / "economics" / "revenue.jsonl", dt.datetime(1970, 1, 1, tzinfo=dt.UTC)):
        key = r.get("factory") or "other"
        got[key] = round(got.get(key, 0.0) + received_usd(r), 2)
    return got


def channels(home: Path, probe: Probe | None = None) -> list[dict[str, Any]]:
    """Each channel: its links (as in ``links``), how many are ready, the first fix, what
    really happened and the money received. Only looks."""
    from . import autopilot, clips, gigs, gumroad, paypal, services, youtube
    from .workstation import _approval
    probe = probe or _probe
    got = _received(home)
    timer = bool(probe("autopilot_timer"))
    working = timer and not autopilot.status(home).get("paused")
    auto_fix = ("bau autopilot resume" if timer else
                "press Accept on the 'Let Jarvis work on his own' card in Jarvis")

    def link(name: str, ok: bool, found: str, fix: str) -> dict[str, Any]:
        return {"link": name, "ok": bool(ok), "found": found, "fix": "" if ok else fix}

    def agent(role: str, why: str) -> dict[str, Any]:
        state, _ = _approval(role, home)
        return link(f"{role} agent approved ({why})", state == "approved", state,
                    f"bau agents approve {role} (or Accept on its card in Jarvis)")

    out: list[dict[str, Any]] = []

    def add(name: str, ls: list[dict[str, Any]], happened: str, money_key: str | None,
            note: str = "") -> None:
        missing = [x for x in ls if not x["ok"]]
        out.append({"channel": name, "links": ls, "ready": len(ls) - len(missing),
                    "of": len(ls), "firing": not missing, "next_fix": (
                        missing[0]["fix"] if missing else ""),
                    "happened": happened,
                    "received_usd": None if money_key is None else got.get(money_key, 0.0),
                    "note": note})

    priced = services.prices(home)
    pp = paypal.status(home)
    m = pp["mode"]
    orders = services.orders(home)
    by = {s: sum(o["status"] == s for o in orders) for s in {o["status"] for o in orders}}
    from . import prospects
    pc = prospects.counts(home)
    from . import hunt
    waiting = len(hunt.candidates(home))
    add("Services (lead recovery, receptionist, reputation, QuickStart)", [
        link("your prices", bool(priced),
             ", ".join(f"{k} ${v}" for k, v in priced.items()) or "not set",
             "bau services offer OFFER --price ... (bau services list names the offers)"),
        link(f"PayPal {m} app keys", bool(probe(f"paypal_keys_{m}")),
             "on this computer" if probe(f"paypal_keys_{m}") else "missing",
             "copy them from developer.paypal.com, then sudo bau keys set ... (docs/PAYPAL.md)"),
        link("PayPal answers", bool(pp.get("connected")),
             f"checked {pp.get('checked_at')}" if pp.get("connected") else "not checked",
             "bau paypal check"),
        link("PayPal takes real money", m == "live", m,
             "bau paypal test (in the sandbox), then bau paypal mode live"),
        agent("researcher", "writes the paid reports and finds prospects"),
        agent("producer", "drafts the offer page"),
        link("autopilot (works every 30 minutes)", working,
             "on" if working else ("paused" if timer else "off"), auto_fix),
    ], f"{sum(pc.values())} prospect(s) ({pc['contacted']} contacted, {pc['won']} won), "
       f"{waiting} found by the hunt to review (bau hunt today), "
       f"{len(orders)} order(s)" + (": " + ", ".join(f"{n} {s}" for s, n in sorted(by.items()))
                                    if by else ""), "paypal")

    gr = gumroad.status(home)
    gp = gumroad.products(home)
    listed = sum(r["status"] == "listed" for r in gp)
    add("Digital products (Gumroad)", [
        link("Gumroad access token", bool(probe("gumroad_token")),
             "on this computer" if probe("gumroad_token") else "missing",
             f"make an application on Gumroad, then sudo bau keys set {gumroad.TOKEN_KEY} "
             "(docs/GUMROAD.md)"),
        link("Gumroad answers", bool(gr.get("connected")),
             f"checked {gr.get('checked_at')}" if gr.get("connected") else "not checked",
             "bau gumroad check"),
        link("a product listed", listed > 0, f"{listed} of {len(gp)}",
             "bau gumroad add NAME --file ... --price ... --description ..., then Accept "
             "its card in Jarvis" if not gp else "Accept its card in Jarvis"),
        agent("producer", "drafts the documents you sell"),
    ], f"{len(gp)} product(s), {listed} listed, "
       f"{sum(r['status'] in ('ready', 'draft') for r in gp)} waiting for your Accept",
        "gumroad", gumroad.FEES)

    fv = links(home, probe)
    pictures = next((x for x in fv if x["link"].startswith("pictures")), None)
    add("Fanvue (the creator)", fv, "see the Fanvue lines below", "fanvue",
        "waits on a graphics card for pictures" if pictures and not pictures["ok"] else "")

    yt_keys = bool(probe("youtube_keys"))
    yt = yt_keys and youtube.YouTubeClient(home, creds=("", "")).connected()
    camps = clips.campaigns(home)
    add("Campaign clips (YouTube Shorts)", [
        link("a campaign you joined", bool(camps), ", ".join(camps) or "none",
             "join one on its site, then bau clips campaign NAME --url ... (docs/CLIPS.md)"),
        link("YouTube app keys", yt_keys, "on this computer" if yt_keys else "missing",
             "sudo bau keys set YOUTUBE_CLIENT_ID YOUTUBE_CLIENT_SECRET (docs/CLIPS.md)"),
        link("YouTube connected", yt, "connected" if yt else "not connected",
             "bau youtube login"),
        link("autopilot (works every 30 minutes)", working,
             "on" if working else ("paused" if timer else "off"), auto_fix),
    ], f"{len(clips.review(home))} clip(s) waiting for your Accept", None,
        "the campaign pays on its own site: not in the ledger yet")

    from . import offers, trends
    ol = offers.load(home)
    fc = bool(probe("firecrawl_key"))
    add("Affiliate offers (Impact, TikTok)", [
        link("Firecrawl key for Jarvis", fc, "on this computer" if fc else "missing",
             f"sudo bau keys set {trends.KEY} (docs/TRENDS.md)"),
        link("your credit caps", bool(trends.caps(home)),
             "set" if trends.caps(home) else "not set", "bau trends cap --daily 25 --monthly 1000"),
        link("an offer you joined", bool(ol), ", ".join(ol) or "none",
             "join a program on Impact, then bau offers add ... (docs/TRENDS.md)"),
        agent("producer", "drafts the promo scripts"),
    ], f"{len(trends.signals(home))} trend result(s) saved, {len(ol)} offer(s)", "affiliate",
        "commissions come from Impact's report you download: bau offers import FILE.csv")

    try:
        import json
        scan = json.loads((home / "gigs" / "scan.json").read_text())
    except (OSError, ValueError):
        scan = {}
    add("Paid-task scout (read only)", [
        link("the index read", bool(scan.get("at")), scan.get("at") or "never",
             "bau gigs scan"),
    ], f"{len(gigs.new_gigs(home))} new gig(s) on your card", None,
        "scout only, your choice: claiming waits on your wallet decision (docs/GIGS.md)")

    from . import session_watch, sessions
    yt = youtube.YouTubeClient(home)
    rs = sessions.results_summary(home)
    seen = ", ".join(f"{v['posted']} posted on {k}" + (f" ({v['views']} views on {v['read']} read "
                                              f"{v['last_read'][:16]})" if v["read"] else "")
                     for k, v in sorted(rs["platforms"].items()))
    add("Creator sessions (clips from her live sessions)", [
        link("a recorder folder watched", bool(session_watch.load(home)["folders"]),
             f"{len(session_watch.load(home)['folders'])} folder(s)",
             "bau session watch add FOLDER --creator NAME --consent (docs/SESSIONS.md)"),
        link("YouTube connected", yt.connected(),
             "connected" if yt.connected() else "not connected", "bau youtube login"),
        link("YouTube views readable", yt.can_read(),
             "yes" if yt.can_read() else "upload only",
             "bau youtube login once more (reading views needs it)"),
        agent("session-editor", "drafts titles and captions"),
    ], f"{rs['sessions']} session(s)" + (f"; {seen}" if seen else "; nothing posted yet"),
        None, "views as each platform reported them when last read, never projected")
    return out


def channels_report(home: Path, probe: Probe | None = None) -> list[str]:
    cs = channels(home, probe)
    lines = ["Every money channel (read live, nothing changed):", ""]
    for c in cs:
        mark = "✓" if c["firing"] else "✗"
        got = ("money not tracked here" if c["received_usd"] is None
               else f"${c['received_usd']:.2f} received")
        lines.append(f"{mark} {c['channel']}: {c['ready']} of {c['of']} ready, {got}; "
                     f"{c['happened']}")
        if c["note"]:
            lines.append(f"    {c['note']}")
        if c["next_fix"]:
            lines.append(f"    next: {c['next_fix']}")
    lines.append(f"{sum(c['firing'] for c in cs)} of {len(cs)} channels firing. "
                 "Not built yet: " + "; ".join(NOT_BUILT) + " (docs/REVENUE.md).")
    return lines


STATION_TEXT = ("This laptop is the operations station. The money machine runs on the desktop "
                "(headquarters): open Jarvis HQ, or run bau money on the desktop.")


def summary(home: Path, probe: Probe | None = None) -> dict[str, Any]:
    from .station import is_station
    if is_station():
        return {"station": True, "ready": None, "of": None, "next": None, "next_fix": None}
    ls = links(home, probe)
    missing = [link for link in ls if not link["ok"]]
    return {"ready": len(ls) - len(missing), "of": len(ls),
            "next": missing[0]["link"] if missing else None,
            "next_fix": missing[0]["fix"] if missing else None}


def report(home: Path, probe: Probe | None = None) -> str:
    from .station import is_station
    if is_station():
        return STATION_TEXT
    ls = links(home, probe)
    lines = channels_report(home, probe) + [
        "", "The Fanvue money machine, link by link (read live, nothing changed):", ""]
    for link in ls:
        mark = "✓" if link["ok"] else "✗"
        lines.append(f"{mark} {link['link']}: {link['found']}")
        if not link["ok"]:
            lines.append(f"    fix: {link['fix']}")
    a = activity(home)
    ready = sum(link["ok"] for link in ls)
    lines += ["", f"{ready} of {len(ls)} links ready.",
              f"What happened: {a['waiting_for_you']} picture(s) waiting for your Accept, "
              f"{a['queued']} queued, {a['posted']} posted, ${a['money_received_usd']:.2f} "
              "received.",
              f"Fan chat: {a['chat']['waiting']} repl(ies) waiting for you, "
              f"{a['chat']['sent_today']} sent today, {a['chat']['offers_sent']} paid offer(s) "
              f"sent in all; auto-send {'on' if a['chat']['auto_send'] else 'off'}."]
    if ready == len(ls):
        lines.append("Fanvue: everything is ready: Jarvis draws, captions and posts by himself.")
    else:
        first = next(link for link in ls if not link["ok"])
        lines.append(f"Start here: {first['fix']}")
    return "\n".join(lines)
