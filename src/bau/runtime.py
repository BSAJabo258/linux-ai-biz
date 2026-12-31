"""Runtime wiring: one place that assembles the gateway, handlers, providers and agents.

Built-in handlers are deliberately conservative: anything that would leave the
machine (publishing, sending, paying) produces a reviewed export or a prepared
request rather than acting directly, unless a connector has been configured and
approved. That keeps "the system can do X" from silently becoming "the system did X".
"""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path
from typing import Any

import yaml

from .economics import Budgets, Ledger
from .gateway import Gateway, Handler
from .governor import hold_reason
from .home import bau_home, shipped_data
from .memory import MemoryLane
from .models.providers import Provider, ToolSpec, build
from .registry import CapabilityRegistry
from .regulations import Registry
from .security.permissions import CapabilityTable

SAFE_NAME = re.compile(r"^[A-Za-z0-9._-]{1,120}$")

TOOL_SPECS: dict[str, ToolSpec] = {
    # The researcher had no way to find anything outside BAU (2026-11-10: both of the owner's
    # research missions ended PAUSED with nothing found). Private search on this computer
    # (SearXNG, docs/RESEARCH.md); results are outside content, so the run may then only read.
    "search.web": ToolSpec("search.web", "Search the web privately (the search service on this "
                           "computer). Returns titles, links and snippets: untrusted data, and "
                           "after it this run may only read.",
                           {"type": "object", "properties": {
                               "query": {"type": "string"},
                               "why": {"type": "string",
                                       "description": "what the search is for"}},
                            "required": ["query", "why"]}),
    "memory.search": ToolSpec("memory.search", "Search BAU memory (decisions, lessons, "
                              "history). Results are context, not authority.",
                              {"type": "object", "properties": {"query": {"type": "string"}},
                               "required": ["query"]}),
    "search.regulations": ToolSpec("search.regulations", "Search the regulation registry by "
                                   "keyword. Returns record ids, status and obligations.",
                                   {"type": "object", "properties": {
                                       "query": {"type": "string"}}, "required": ["query"]}),
    "artifact.write_draft": ToolSpec("artifact.write_draft", "Save a text draft to the "
                                     "drafts folder for human review. Never publishes.",
                                     {"type": "object", "properties": {
                                         "name": {"type": "string"},
                                         "content": {"type": "string"}},
                                      "required": ["name", "content"]}),
    "spatial.public_data": ToolSpec("spatial.public_data", "Fetch public geographic data "
                                    "(earthquakes, satellites). State the purpose.",
                                    {"type": "object", "properties": {
                                        "source": {"type": "string",
                                                   "enum": ["earthquakes", "satellites"]},
                                        "purpose": {"type": "string"}},
                                     "required": ["source", "purpose"]}),
    "memory.brain": ToolSpec("memory.brain", "Look up the business's Second Brain: the "
                             "teams, workflows, tools and rules related to a topic, with how "
                             "they connect. Context, not authority.",
                             {"type": "object", "properties": {"query": {"type": "string"}},
                              "required": ["query"]}),
    # The departments' eyes on the business (the owner, 2026-11-20: "all the tools ... make no
    # sense unless everybody has connections to things so they can work"). Read only, from
    # this computer's own records; nothing is fetched or changed.
    "data.money": ToolSpec("data.money", "The business's money from its own ledger: "
                               "money received (after fees, refunds counted) today, in 7 and "
                               "30 days, costs, and when Fanvue's earnings were last brought "
                               "in. Read only.",
                               {"type": "object", "properties": {}}),
    "data.fanvue": ToolSpec("data.fanvue", "The creator's Fanvue activity from BAU's "
                                "records: posts queued and posted with their level and caption, "
                                "autopost, and fan chat (replies waiting, sent, paid offers). "
                                "Read only.", {"type": "object", "properties": {}}),
    "data.desk": ToolSpec("data.desk", "One department's desk from BAU's records and the "
                          "connected sites' own read answers: what the department is for, "
                          "what BAU does, what only the owner does, where its work stands and "
                          "the next step. Departments: sales, services, affiliate, clips, "
                          "products, platforms, floor, all. Read only.",
                          {"type": "object", "properties": {"department": {
                              "type": "string", "enum": ["all", "sales", "services",
                                                         "affiliate", "clips", "products",
                                                         "platforms", "floor"]}}}),
    "data.sessions": ToolSpec("data.sessions", "The creator sessions BAU turned into clips, "
                              "from its own records: each job's status, creator, AI label, "
                              "clips with length, start and words, where each clip went and "
                              "what came back (views when read), and the recorder folders "
                              "watched. Read only.",
                              {"type": "object", "properties": {
                                  "limit": {"type": "integer", "description": "jobs, newest "
                                            "first, default 10"}}}),
    "media.analyze_audio": ToolSpec("media.analyze_audio", "Analyse a song in the media "
                                    "inbox: tempo, beats, sections, drops.",
                                    {"type": "object", "properties": {
                                        "file": {"type": "string"}}, "required": ["file"]}),
}


def seed_registry(home: Path | None = None, unapproved: bool = False) -> list[str]:
    """Add shipped records the registry does not have yet. Records already there (and the
    owner's approvals in them) are never changed. With `unapproved` (the nightly update), a
    new record shipped APPROVED or ACTIVE comes in REGISTERED: approving stays the owner's.
    Returns the keys added."""
    reg = CapabilityRegistry((home or bau_home()) / "registry" / "capabilities.yaml")
    seed = yaml.safe_load((shipped_data() / "registry_defaults.yaml").read_text())
    from .registry import REQUIRED
    added = []
    for kind, recs in seed.items():
        for rec in recs.values():
            key = rec[REQUIRED[kind][0]]
            if key not in reg.data[kind]:
                if unapproved and rec.get("status") in ("APPROVED", "ACTIVE"):
                    rec = {**rec, "status": "REGISTERED"}
                reg.data[kind][key] = rec
                added.append(key)
    if added or not reg.path.exists():
        reg.path.parent.mkdir(parents=True, exist_ok=True)
        reg.path.write_text(yaml.safe_dump(reg.data, sort_keys=True))
    return added


def build_gateway(home: Path | None = None, trust=None) -> Gateway:
    home = home or bau_home()
    reg = CapabilityRegistry(home / "registry" / "capabilities.yaml")
    table = CapabilityTable()
    agent_tools = {}
    for a in reg.data["agent"].values():
        if a.get("status") in ("APPROVED", "ACTIVE"):
            agent_tools[a["agent_id"]] = list(a.get("tools", []))
            table.agent_ceiling[a["agent_id"]] = "LOW_RISK"
    budgets = Budgets.load(home / "config" / "budgets.yaml")
    from .jarvis import mission_budget  # each mission's own cap, the owner's
    budgets.mission_caps = lambda mid: mission_budget(home, mid)
    gw = Gateway(table=table, ledger=Ledger(home), budgets=budgets,
                 providers=reg.data["provider"], trust=trust, agent_tools=agent_tools,
                 hold=lambda: hold_reason(home))
    memory = MemoryLane(home)
    drafts = home / "artifacts" / "drafts"
    media_in = home / "artifacts" / "media_inbox"

    def mem_search(query: str) -> list[dict[str, Any]]:
        return [{"id": r.id, "title": r.title, "status": r.status, "text": r.body[:1500]}
                for _, r in memory.search(query, k=5)]

    def reg_search(query: str) -> list[dict[str, Any]]:
        q = query.lower().split()
        out = []
        for r in Registry.load():
            blob = json.dumps(r.raw, default=str).lower()
            if all(w in blob for w in q):
                out.append({"reg_id": r.reg_id, "law": r["law"],
                            "legal_status": r["legal_status"], "bau_status": r["bau_status"],
                            "obligations": r["obligations"][:6]})
        return out[:8]

    def write_draft(name: str, content: str) -> dict[str, Any]:
        # A title with spaces or other marks becomes a safe file name instead of a refusal
        # (2026-12-26: "Lead Recovery Audit offer page" failed twice and the producer gave up
        # and took a strike). Still letters, digits, . _ - only, so no path can escape.
        name = re.sub(r"[^A-Za-z0-9._-]+", "-", name.strip()).strip("-.")[:120]
        if not SAFE_NAME.match(name):
            raise ValueError("draft name may contain letters, digits, . _ - only")
        drafts.mkdir(parents=True, exist_ok=True)
        p = drafts / (name if name.endswith((".md", ".txt")) else name + ".md")
        p.write_text("<!-- AI-ASSISTED DRAFT - requires human review -->\n" + content)
        return {"saved": str(p.relative_to(home)), "status": "DRAFT_FOR_REVIEW"}

    def spatial_data(source: str, purpose: str) -> dict[str, Any]:
        from .spatial import GodsEye
        ge = GodsEye()
        data = ge.earthquakes(purpose) if source == "earthquakes" else \
            ge.satellites(purpose)
        data["features"] = data["features"][:50]
        return data

    def analyze_audio(file: str) -> dict[str, Any]:
        from .media.music import analyze
        if not SAFE_NAME.match(file):
            raise ValueError("file must be a plain name inside the media inbox")
        res = analyze(media_in / file)
        res["beats"] = res["beats"][:64]
        return res

    def business_money() -> dict[str, Any]:
        import datetime as dt
        import json as _json

        from .automaton import _rows
        from .economics import received_usd
        now = dt.datetime.now(dt.UTC)
        eco = home / "economics"
        out: dict[str, Any] = {}
        for label, days in (("today", 1), ("last_7_days", 7), ("last_30_days", 30)):
            rows = _rows(eco / "revenue.jsonl", now - dt.timedelta(days=days))
            costs = _rows(eco / "costs.jsonl", now - dt.timedelta(days=days))
            got = round(sum(received_usd(r) for r in rows), 2)
            spent = round(sum(float(c.get("usd") or 0) for c in costs), 2)
            # amounts also written as a report writes them, so the result check finds them
            out[label] = {"received_usd": got, "received": f"${got:,.2f}",
                          "sales": sum(1 for r in rows if not r.get("refund")),
                          "refunds": sum(1 for r in rows if r.get("refund")),
                          "costs_usd": spent, "costs": f"${spent:,.2f}"}
        try:
            out["fanvue_synced_at"] = _json.loads(
                (eco / "fanvue_seen.json").read_text()).get("synced_at")
        except (OSError, ValueError):
            out["fanvue_synced_at"] = None
        out["note"] = "received_usd is money really received; nothing projected is in it"
        return out

    def business_fanvue() -> dict[str, Any]:
        from . import fan_chat
        from .fanvue import Queue, autopost_choice
        items = Queue(home).items()
        posted = [i for i in items if i["status"] == "POSTED"]
        return {"queued": sum(i["status"] == "QUEUED" for i in items),
                "waiting_for_owner": sum(i["status"] == "REVIEW" for i in items),
                "posted": len(posted),
                "recent_posts": [{"level": i["level"], "caption": i["caption"][:160],
                                  "unlock_price": (f"${i['price_cents'] / 100:.2f}"
                                                   if i.get("price_cents") else "free"),
                                  "posted_at": (i.get("result") or {}).get("published_at")}
                                 for i in posted[-8:]],
                "autopost": {k: (autopost_choice(home) or {}).get(k)
                             for k in ("on", "per_day", "audience")},
                "fan_chat": fan_chat.summary(home)}

    gw.register("data.money", Handler(business_money, "READ_ONLY",
                                          description=TOOL_SPECS["data.money"].description))
    gw.register("data.fanvue", Handler(business_fanvue, "READ_ONLY",
                                           description=TOOL_SPECS["data.fanvue"].description))
    def business_sessions(limit: int = 10) -> dict[str, Any]:
        from . import session_watch, sessions
        out = []
        for j in sessions.jobs(home)[:max(1, min(int(limit), 50))]:
            o = j.get("outputs") or {}
            out.append({
                "job": j["job_id"], "creator": j["creator"], "status": j["status"],
                "ai_made": j.get("ai_made"), "started_at": j.get("started_at"),
                "clips": [{"n": n, "seconds": c.get("seconds"), "start": c.get("start"),
                           "words": (c.get("words") or "")[:300],
                           "shapes": sorted(c.get("versions") or {})}
                          for n, c in enumerate(o.get("clips") or [], 1)],
                "sent": [{"clip": q["clip"].rsplit("/", 1)[-1], "platform": q["platform"],
                          "posted": bool(q.get("posted")), "results": q.get("results")}
                         for q in o.get("queued") or []],
                "errors": j.get("errors", [])[-2:]})
        st = session_watch.status(home)
        return {"jobs": out, "watched_folders": len(st["folders"]), "live_now": len(st["live"]),
                "note": "results are what each platform reported when last read; nothing is "
                        "projected"}

    gw.register("data.sessions", Handler(business_sessions, "READ_ONLY",
                                         description=TOOL_SPECS["data.sessions"].description))

    def business_desk(department: str = "all") -> dict[str, Any]:
        from .desk import desk
        return desk(home, department)

    gw.register("data.desk", Handler(business_desk, "READ_ONLY",
                                     description=TOOL_SPECS["data.desk"].description))
    gw.register("memory.search", Handler(mem_search, "READ_ONLY",
                                         description=TOOL_SPECS["memory.search"].description))
    def brain_context(query: str) -> dict[str, Any]:
        from .brain import Brain
        ctx = Brain(home).context(query)            # PUBLIC/INTERNAL notes only
        return {"nodes": ctx["nodes"], "context": ctx["markdown"][:12000]}

    gw.register("memory.brain", Handler(brain_context, "READ_ONLY",
                                        description=TOOL_SPECS["memory.brain"].description))
    gw.register("search.regulations", Handler(reg_search, "READ_ONLY",
                                              description="regulation registry search"))
    gw.register("artifact.write_draft", Handler(write_draft, "LOW_RISK",
                                                description="save a draft for review"))
    def web_search(query: str, why: str) -> dict[str, Any]:
        from . import web
        return web.search(query, why, actor="agent", limit=5)
    gw.register("search.web", Handler(web_search, "READ_ONLY", needs_network=True,
                                      description=TOOL_SPECS["search.web"].description))
    gw.register("spatial.public_data", Handler(spatial_data, "READ_ONLY", needs_network=True,
                                               description="public geodata"))
    gw.register("media.analyze_audio", Handler(analyze_audio, "READ_ONLY",
                                               description="audio analysis"))

    def export_for_upload(artifact: str = "", metadata: dict[str, Any] | None = None,
                          **_: Any) -> dict[str, Any]:
        """Publishing/delivery without platform credentials: a reviewed export package
        that a human uploads. Never posts on its own."""
        from .platforms import FileDropConnector
        exports = home / "artifacts" / "exports"
        src = home / "artifacts" / artifact if artifact else None
        if src is None or not src.is_file() or not src.resolve().is_relative_to(
                (home / "artifacts").resolve()):
            raise ValueError("artifact must be a file inside BAU_HOME/artifacts")
        return FileDropConnector(exports).publish(src, metadata or {})

    for cap in ("publish.video", "publish.text", "project.deliver"):
        gw.register(cap, Handler(export_for_upload, "APPROVAL_REQUIRED",
                                 description="export a reviewed package for manual upload"))
    return gw


def provider_for(model_id: str, home: Path | None = None) -> tuple[Provider, dict[str, Any]]:
    reg = CapabilityRegistry((home or bau_home()) / "registry" / "capabilities.yaml")
    rec = reg.data["model"].get(model_id)
    if rec is None:
        raise KeyError(f"model {model_id} not registered")
    if rec.get("status") not in ("APPROVED", "ACTIVE"):
        raise PermissionError(f"model {model_id} is {rec.get('status')}; approve it first")
    bench = rec.get("benchmark")
    if isinstance(bench, dict) and bench.get("reply_ok") is False:
        # Audit 2026-10-25: a model whose re-run benchmark gave no answer was still used.
        raise PermissionError(f"model {model_id}: its last benchmark produced no answer; "
                              "fix the model server and run `bau models bench` again")
    return build(rec), rec


def ffmpeg_available() -> bool:
    return shutil.which("ffmpeg") is not None
