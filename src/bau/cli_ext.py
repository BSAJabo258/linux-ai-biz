"""CLI commands for the orchestration, knowledge, media, business and operations layers."""

from __future__ import annotations

import argparse
import datetime as dt
import errno
import getpass
import json
import os
import subprocess
import sys
import threading
from dataclasses import asdict
from decimal import Decimal
from pathlib import Path
from typing import Any

import yaml

from .audit import AuditLog
from .home import bau_home

EXIT_OK, EXIT_REVIEW, EXIT_BLOCKED, EXIT_ERROR = 0, 2, 3, 4


def _out(obj: Any) -> None:
    print(json.dumps(obj, indent=2, default=str))


def _load(path: str) -> Any:
    text = Path(path).read_text()
    return json.loads(text) if path.endswith(".json") else yaml.safe_load(text)


def _human() -> str:
    if not sys.stdin.isatty():
        raise PermissionError("this action must be taken by a human at a terminal")
    return f"human:{getpass.getuser()}"


def _engine():
    from .policy import PolicyEngine
    from .regulations import Registry
    return PolicyEngine.load(Registry.load())


# ------------------------------------------------------------------ models / agents

def cmd_models(a):
    from .models.router import TaskSpec, route
    from .registry import CapabilityRegistry
    reg = CapabilityRegistry()
    if a.models_cmd == "list":
        _out([{k: m.get(k) for k in ("model_id", "provider", "deployment", "status",
                                      "trust_level", "quality", "cost_out_per_mtok")}
              for m in reg.data["model"].values()])
    elif a.models_cmd == "route":
        r = route(TaskSpec(kind=a.kind, data_classes=a.data or ["INTERNAL"],
                           needs_tools=a.tools, offline=a.offline, prefer=a.prefer,
                           min_quality=a.min_quality),
                  list(reg.data["model"].values()), reg.data["provider"])
        _out({"chosen": r.model["model_id"] if r.model else None, "reason": r.reason,
              "ranked": [m["model_id"] for m in r.candidates], "rejected": r.rejected})
        return EXIT_OK if r.model or a.kind in ("format", "validate") else EXIT_BLOCKED
    elif a.models_cmd == "bench":
        from .models.bench import record
        try:
            res = record(a.model, f"human:{getpass.getuser()}", audit=AuditLog())
        except KeyError:
            print(f"model {a.model} not registered", file=sys.stderr)
            return EXIT_ERROR
        except Exception as e:  # unreachable server, bad reply: nothing is recorded
            print(f"benchmark failed: {type(e).__name__}: {e}"[:300], file=sys.stderr)
            return EXIT_BLOCKED
        _out(res)
        return EXIT_OK if res["reply_ok"] else EXIT_BLOCKED
    elif a.models_cmd == "lab":
        from .models import lab
        from .models.providers import ProviderError
        try:
            res = lab.record(a.model, f"human:{getpass.getuser()}", audit=AuditLog(),
                             run_code=a.run_code, long_context=not a.no_long,
                             repeat=a.repeat, tag=a.tag)
        except KeyError:
            print(f"model {a.model} not registered", file=sys.stderr)
            return EXIT_ERROR
        except (PermissionError, ProviderError, ValueError) as e:
            print(f"lab: {e}", file=sys.stderr)
            return EXIT_BLOCKED
        _out(res if a.full else {k: v for k, v in res.items() if k != "details"})
        return EXIT_OK if res["meets_bar"] else EXIT_BLOCKED
    elif a.models_cmd == "use":
        # Which file the model server runs (to test a candidate). Root: /etc/bau/llm.env
        # is root:bau 0640. It never approves the model and never names it the boss.
        from . import pack as P
        rec = reg.data["model"].get(a.model)
        if rec is None or rec.get("deployment") != "local" or not rec.get("download"):
            print(f"{a.model} is not a registered local model file", file=sys.stderr)
            return EXIT_ERROR
        if os.geteuid() != 0:
            raise SystemExit(f"run with sudo: sudo bau models use {a.model}")
        who = f"human:{os.environ.get('SUDO_USER') or getpass.getuser()}"
        if not sys.stdin.isatty():
            raise PermissionError("this action must be taken by a human at a terminal")
        models = bau_home() / "models"
        if not (models / rec["download"]["file"]).exists():
            print(f"not downloaded yet: bau models fetch {a.model}", file=sys.stderr)
            return EXIT_BLOCKED
        if not P._start(a.model, rec, models, Path("/etc/bau"), P.run_cmd, print):
            print("the model service did not start (systemctl status bau-llm)", file=sys.stderr)
            return EXIT_BLOCKED
        AuditLog().append("model.served", who, {"model": a.model})
        _out({"serving": a.model, "next": f"wait a minute for it to load, then: "
              f"bau models lab {a.model}"})
    elif a.models_cmd == "tune":
        # The owner's speed settings for the model server (docs/GPU.md section 4). Root:
        # /etc/bau is root's. Measure before and after: bau models lab MODEL --tag NAME.
        from . import pack as P
        if os.geteuid() != 0:
            raise SystemExit("run with sudo: sudo bau models tune ...")
        if not sys.stdin.isatty():
            raise PermissionError("this action must be taken by a human at a terminal")
        try:
            now = P.tune(Path("/etc/bau"), P.run_cmd, draft=a.draft, kv=a.kv, reset=a.reset,
                         parallel=a.parallel)
        except ValueError as e:
            print(f"tune: {e}", file=sys.stderr)
            return EXIT_ERROR
        who = f"human:{os.environ.get('SUDO_USER') or getpass.getuser()}"
        AuditLog().append("model.tuned", who, now)
        _out({"settings": now or "llama.cpp's own defaults",
              "next": "wait a minute for the model to load, then measure: "
                      "bau models lab MODEL --tag NAME"})
    elif a.models_cmd == "compare":
        from .models import lab
        a_res, b_res = lab.latest(a.baseline, bau_home()), lab.latest(a.candidate, bau_home())
        # MODEL@TAG names a tagged run (e.g. qwen3.5-9b@cuda)
        missing = [m for m, r in ((a.baseline, a_res), (a.candidate, b_res)) if r is None]
        if missing:
            print(f"no lab result yet for {', '.join(missing)}: bau models lab MODEL",
                  file=sys.stderr)
            return EXIT_BLOCKED
        _out(lab.compare(a_res, b_res))
    elif a.models_cmd == "fetch":
        from .models.fetch import FetchError, fetch
        rec = reg.data["model"].get(a.model)
        if rec is None:
            print(f"model {a.model} not registered", file=sys.stderr)
            return EXIT_ERROR
        # Check before a download of many GB (the owner's evaluation rules, 2026-10-26).
        from . import machine
        size = int((rec.get("download") or {}).get("size") or 0)
        dest = Path(a.dir) if a.dir else bau_home() / "models"
        prof = {**machine.saved(), "disk": machine._disk(dest)}
        fit = machine.fits(size, prof) if size else None
        if fit and not fit["disk_ok"]:
            print(f"not enough free disk space in {dest} for {size >> 20} MB",
                  file=sys.stderr)
            return EXIT_BLOCKED
        if fit and prof.get("memory"):
            print(f"estimate for this computer: {fit['where']} ({fit['why']})",
                  file=sys.stderr)
        last = [-1]

        def progress(done: int, total: int) -> None:
            pct = done * 100 // total if total else 0
            if pct != last[0] and sys.stderr.isatty():
                last[0] = pct
                print(f"\r{done >> 20} MB of {total >> 20} MB ({pct}%)", end="",
                      file=sys.stderr)
        try:
            path = fetch(rec, dest, progress=progress)
        except FetchError as e:
            print(f"\n{e}", file=sys.stderr)
            return EXIT_BLOCKED
        AuditLog().append("model.fetched", f"human:{getpass.getuser()}",
                          {"model": a.model, "sha256": rec["download"]["sha256"]})
        _out({"model": a.model, "file": str(path), "sha256": rec["download"]["sha256"],
              "next": f"start the model server, then: bau models bench {a.model}"})
    elif a.models_cmd == "health":
        from .models.providers import build
        out = {}
        for m in reg.data["model"].values():
            try:
                out[m["model_id"]] = build(m).health() if m.get("adapter") != "anthropic" \
                    else {"ok": None, "note": "cloud model: checked on first call"}
            except Exception as e:
                out[m["model_id"]] = {"ok": False, "error": str(e)[:200]}
        _out(out)
    return EXIT_OK


def cmd_registry_status(a):
    from .registry import CapabilityRegistry, validate
    who = _human()
    reg = CapabilityRegistry()
    rec = reg.data[a.kind].get(a.key)
    if rec is None:
        print(f"{a.kind}/{a.key} not found", file=sys.stderr)
        return EXIT_ERROR
    new = dict(rec, status=a.status, reviewed_by=who,
               reviewed_at=dt.datetime.now(dt.UTC).isoformat())
    errs = validate(a.kind, new)
    if errs:
        print("; ".join(errs), file=sys.stderr)
        return EXIT_BLOCKED
    reg.data[a.kind][a.key] = new
    reg.path.write_text(yaml.safe_dump(reg.data, sort_keys=True))
    AuditLog().append("registry.status", who, {"kind": a.kind, "key": a.key,
                                                "status": a.status})
    _out(new)
    return EXIT_OK


def cmd_agent(a):
    from . import agents
    from .registry import CapabilityRegistry
    from .runtime import TOOL_SPECS, build_gateway, provider_for
    reg = CapabilityRegistry()
    rec = reg.data["agent"].get(a.agent)
    if rec is None or rec.get("status") not in ("APPROVED", "ACTIVE"):
        print(f"agent {a.agent} missing or not approved", file=sys.stderr)
        return EXIT_BLOCKED
    provider, model = provider_for(a.model or rec["model"])
    spec = agents.AgentSpec.from_registry(rec, model, TOOL_SPECS)
    res = agents.run(spec, a.objective, provider, build_gateway(), mission_id=a.mission or "")
    _out(asdict(res))
    return EXIT_OK if res.status == "COMPLETED" else EXIT_REVIEW


# ------------------------------------------------------------------ missions

def cmd_mission(a):
    from . import blast
    from .jarvis import Jarvis
    j = Jarvis(_engine())
    if a.mission_cmd == "types":
        _out(j.types)
    elif a.mission_cmd == "plan":
        facts = _load(a.facts) if a.facts else {}
        bf = blast.Factors(**_load(a.blast)) if a.blast else None
        m = j.plan(a.objective, a.type, facts, bf)
        _out(asdict(m))
        return {"READY": EXIT_OK, "NEEDS_REVIEW": EXIT_REVIEW}.get(m.status, EXIT_BLOCKED)
    elif a.mission_cmd == "list":
        _out([{"mission_id": m.mission_id, "type": m.mission_type, "status": m.status,
               "next_action": m.next_action} for m in j.list()])
    elif a.mission_cmd == "show":
        m = j.get(a.mission_id)
        _out(asdict(m) if m else None)
    elif a.mission_cmd == "run":
        from .assistant import load_env_file
        from .jarvis import agent_executor
        load_env_file()
        _human()
        m = j.get(a.mission_id)
        if m is None:
            print(f"no mission {a.mission_id}", file=sys.stderr)
            return EXIT_BLOCKED
        try:
            m = j.run(m, agent_executor(j.home, j.audit))
        except PermissionError as e:
            print(str(e), file=sys.stderr)
            return EXIT_BLOCKED
        ex = m.steps.get("execute") or {}
        _out({"mission_id": m.mission_id, "status": m.status, "verified": m.steps.get("verify"),
              "why_not_verified": ex.get("why_not_verified"), "report": ex.get("report"),
              "evidence": m.evidence[-1:]})
    elif a.mission_cmd == "cancel":
        from .jarvis import cancel_mission
        _human()
        try:
            _out(cancel_mission(j, a.mission_id, f"human:{getpass.getuser()}"))
        except KeyError as e:
            print(str(e), file=sys.stderr)
            return EXIT_BLOCKED
    elif a.mission_cmd == "set":
        from .jarvis import set_mission
        who = _human()
        if a.goal_profit is not None and a.goal_revenue is not None:
            print("one goal: --goal-profit or --goal-revenue", file=sys.stderr)
            return EXIT_ERROR
        goal = ({"metric": "profit_usd", "at_least": a.goal_profit, "by": a.by}
                if a.goal_profit is not None else
                {"metric": "revenue_usd", "at_least": a.goal_revenue, "by": a.by}
                if a.goal_revenue is not None else None)
        try:
            m = set_mission(j, a.mission_id, who, priority=a.priority, budget_usd=a.budget,
                            goal=goal, factory=a.factory)
        except (KeyError, ValueError) as e:
            print(f"bau: {e.args[0]}", file=sys.stderr)
            return EXIT_ERROR
        _out({k: getattr(m, k) for k in ("mission_id", "priority", "budget_usd", "goal",
                                         "factory")})
    elif a.mission_cmd == "portfolio":
        from .jarvis import portfolio
        _out(portfolio(j.home))
    elif a.mission_cmd == "approve":
        from .security.permissions import SshApprovals, load_approval
        m = j.get(a.mission_id)
        ap = load_approval(Path(a.approval))
        signers = Path(__import__("os").environ.get("BAU_ALLOWED_SIGNERS",
                                                    "/etc/bau/allowed_signers"))
        from .cli import _content_hash
        if (m is None or ap.request_id != a.mission_id
                or ap.scope.get("bound_sha256") != _content_hash(asdict(m))
                or not SshApprovals(signers).verify(ap, "mission.run")):
            print("approval invalid for this mission", file=sys.stderr)
            return EXIT_BLOCKED
        _out(asdict(j.mark_approved(m, f"{ap.approver}@{ap.approved_at}")))
    return EXIT_OK


def cmd_legal(a):
    from .legal_queue import LegalQueue
    q = LegalQueue()
    if a.lq_cmd == "list":
        _out(q.open_items() if not a.all else q.items())
    elif a.lq_cmd == "open":
        _out(q.open(a.trigger, a.subject, a.detail))
    elif a.lq_cmd == "resolve":
        who = _human()
        _out(q.resolve(a.item_id, a.resolution, who.split(":", 1)[1]))
    return EXIT_OK


# ------------------------------------------------------------------ memory / genesis

def cmd_memory(a):
    from .memory import MemoryLane
    m = MemoryLane()
    if a.mem_cmd == "add":
        _out(asdict(m.add(a.kind, a.title, a.body, a.tag or [], a.status, "cli",
                          a.resume_phrase)))
    elif a.mem_cmd == "search":
        _out([{"score": s, "id": r.id, "title": r.title, "status": r.status}
              for s, r in m.search(a.query, a.k)])
    elif a.mem_cmd == "recent":
        _out([{"id": r.id, "ts": r.ts, "title": r.title} for r in m.recent(a.n)])
    elif a.mem_cmd == "resume":
        _out([{"id": r.id, "title": r.title, "body": r.body[:500]} for r in m.resume(a.phrase)])
    elif a.mem_cmd == "answer":
        provider = None
        if a.model:
            from .runtime import provider_for
            provider, _ = provider_for(a.model)
        _out(m.answer(a.question, provider))
    elif a.mem_cmd == "verify":
        ok, msg = m.verify()
        _out({"ok": ok, "detail": msg})
        return EXIT_OK if ok else EXIT_BLOCKED
    elif a.mem_cmd == "export":
        _out({"export": str(m.export(Path(a.out)))})
    return EXIT_OK


def cmd_genesis(a):
    from . import genesis
    from .memory import MemoryLane
    c = genesis.Corpus()
    if a.gen_cmd == "import":
        msgs = genesis.detect_and_import(Path(a.path))
        res = c.ingest(msgs)
        AuditLog().append("genesis.import", "genesis", {"source": Path(a.path).name, **res})
        _out(res)
    elif a.gen_cmd == "extract":
        msgs = c.messages()
        items = genesis.extract(msgs)
        contra = genesis.contradictions(items)
        out_dir = bau_home() / "history" / "canonical"
        sections = _system_sections()
        paths = genesis.write_canonical(items, contra, out_dir, sections)
        n_mem = genesis.to_memory(items, MemoryLane()) if a.to_memory else 0
        _out({"messages": len(msgs), "items": len(items), "contradictions": len(contra),
              "documents": [str(p) for p in paths], "memory_records": n_mem})
    return EXIT_OK


def _system_sections() -> dict[str, str]:
    """System-derived content for canonical documents that the corpus cannot supply."""
    from .registry import CapabilityRegistry
    from .regulations import Registry
    from .status import build_state
    reg = CapabilityRegistry()
    rows = ["| Model | Provider | Status | Trust |", "|---|---|---|---|"] + [
        f"| {m['model_id']} | {m['provider']} | {m['status']} | {m['trust_level']} |"
        for m in reg.data["model"].values()]
    regs = ["| Regulation | Legal status | BAU status | Next review |", "|---|---|---|---|"] + [
        f"| {r.reg_id} | {r['legal_status']} | {r['bau_status']} | {r['next_review']} |"
        for r in Registry.load()]
    build = ["| Item | Status |", "|---|---|"] + [f"| {b['item']} | {b['status']} |"
                                                   for b in build_state()]
    return {"MODEL_REGISTRY": "\n".join(rows) + "\n",
            "REGULATORY_REGISTER": "\n".join(regs) + "\n",
            "BUILD_STATE": "\n".join(build) + "\n",
            "ARCHITECTURE": "See docs/ARCHITECTURE.md in the BAU repository.\n",
            "SECURITY_MODEL": "See docs/ARCHITECTURE.md (identities, gateway, approvals).\n"}


# ------------------------------------------------------------------ media / spatial

def cmd_media(a):
    from .media import music
    if a.media_cmd == "analyze":
        _out(music.analyze(Path(a.file)))
    elif a.media_cmd == "edl":
        _out(music.edit_decision_list(music.analyze(Path(a.file)), a.scene,
                                      a.beats_per_cut))
    return EXIT_OK


def cmd_spatial(a):
    from .spatial import WIDE_REGIONS, GodsEye, create_scene, export_scene
    ge = GodsEye()
    if a.sp_cmd == "earthquakes":
        data = ge.earthquakes(a.purpose, a.window)
    elif a.sp_cmd == "satellites":
        data = ge.satellites(a.purpose, a.group)
    elif a.sp_cmd == "fires":
        data = ge.fires(a.purpose, None if a.region == "world" else WIDE_REGIONS[a.region])
    elif a.sp_cmd == "weather":
        data = ge.weather(a.purpose, WIDE_REGIONS[a.region])
    elif a.sp_cmd == "space-weather":
        data = ge.space_weather(a.purpose)
    elif a.sp_cmd == "traffic":
        data = ge.traffic(a.purpose, WIDE_REGIONS[a.region])
    elif a.sp_cmd == "ships":
        data = ge.ships(a.purpose, WIDE_REGIONS[a.region], seconds=a.seconds)
    else:
        data = ge.aircraft(a.purpose, tuple(a.bbox))
    if a.out:
        export_scene(create_scene([data], a.purpose), Path(a.out))
    _out({"count": data["bau"]["count"], "licence": data["bau"]["licence"],
          "out": a.out})
    return EXIT_OK


# ------------------------------------------------------------------ repo scout

def cmd_scout(a):
    from . import scout as S
    from .assistant import load_env_file
    load_env_file()                           # an optional GITHUB_TOKEN raises the rate limit
    # Searching needs no human; the actor just says who ran it.
    who = ("human:" if sys.stdin.isatty() else "process:") + getpass.getuser()
    sc = S.Scout(audit=AuditLog(), actor=who)
    try:
        if a.scout_cmd == "find":
            run = sc.find(a.request, a.max_queries, a.per_query, a.readmes)
            _out({"run": run["id"], "found": run["found"],
                  "failed_searches": [s for s in run["searches"] if "error" in s],
                  "github_asked_to_wait_until": run["rate_limited_until"],
                  "not_sent": run["skipped_searches"],
                  "top": run["ranked"][:a.top],
                  "next": "bau scout report   |   bau scout inspect OWNER/NAME"})
            if run["found"] == 0 and run["failed_searches"]:
                return EXIT_BLOCKED       # every search failed: say so, never "nothing exists"
        elif a.scout_cmd == "list":
            rows = S.rank(sc.candidates().values())
            _out([{"repo": c["full_name"], "score": c["score"],
                   "coverage": c["evidence_coverage"], "decision": c["decision"],
                   "licence": c["license"]["status"], "security": c["security"]["status"]}
                  for c in rows if not c.get("duplicate_of")][:a.top])
        elif a.scout_cmd == "show":
            c = sc.candidates().get(a.repo.lower())
            if c is None:
                print(f"{a.repo} is not a candidate", file=sys.stderr)
                return EXIT_ERROR
            _out(c)
        elif a.scout_cmd == "inspect":
            c = sc.inspect(a.repo)
            _out({"repo": c["full_name"], "commit": c["inspected"]["commit"],
                  "sentinel": c["inspected"]["verdict"], "reasons": c["inspected"]["reasons"],
                  "licence": c["license"], "decision": c["decision"],
                  "still_needed": c["needs"], "blocked": c["blockers"]})
        elif a.scout_cmd == "watch":
            from .scout import watch as W
            run = W.watch(sc, searches=a.searches, only=a.category)
            _out({**run, "next": "bau scout shortlist"})
            if not run["reached_github"]:
                print("GitHub answered nothing this run (refused, offline or asked to wait):"
                      " see the errors above. This is not 'nothing new'.", file=sys.stderr)
                return EXIT_BLOCKED
        elif a.scout_cmd == "shortlist":
            from .scout import watch as W
            sl = W.shortlist(sc)
            if a.json:
                _out({g: items[:a.top] for g, items in sl.items()})
            else:
                print(W.report(sl, a.top))
        elif a.scout_cmd == "search":
            from .scout.query import QueryError
            try:
                _out(sc.source.search_mode(a.mode, a.query, a.per_page, a.page))
            except QueryError as e:
                print(f"not sent: {e}", file=sys.stderr)
                return EXIT_ERROR
        elif a.scout_cmd == "blueprint":
            from . import blueprint as B
            bp = B.read(sc.home, a.repo, sc.source)
            print(B.summary(bp))
        elif a.scout_cmd == "blueprints":
            from . import blueprint as B
            _out(B.recheck(sc.home, sc.source, a.word) if a.recheck
                 else B.catalog(sc.home, a.word))
        elif a.scout_cmd == "report":
            text = S.report(sc, a.run, a.top)
            if a.out:
                Path(a.out).write_text(text)
                _out({"report": a.out})
            else:
                print(text)
    except (KeyError, ValueError) as e:
        print(str(e).strip("'\""), file=sys.stderr)
        return EXIT_ERROR
    except subprocess.CalledProcessError as e:
        print(f"download failed: {(e.stderr or b'').decode(errors='replace')[-300:]}",
              file=sys.stderr)
        return EXIT_BLOCKED
    except S.SourceError as e:                # GitHub refused, asked to wait, or offline
        print(f"GitHub did not answer: {e}. This is not 'nothing found'.", file=sys.stderr)
        return EXIT_BLOCKED
    return EXIT_OK


# ------------------------------------------------------------------ video studio

def cmd_creator(a):
    from .home import shipped_data
    from .virtual_creator import CreatorError, VirtualCreator, write_markdown

    if a.creator_cmd == "init":
        import shutil

        from .home import bau_home
        starter = shipped_data() / "virtual_creator_profile.example.yaml"
        # Jarvis looks in BAU_HOME/creators: put it there unless the owner names a path.
        dst = Path(a.out) if a.out else bau_home() / "creators" / (
            yaml.safe_load(starter.read_text())["id"] + ".yaml")
        if dst.exists():
            raise ValueError(f"{dst} already exists; choose another path")
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(starter, dst)
        _out({"profile": str(dst), "jarvis": f"Jarvis can draft for {dst.stem} now",
              "next": f"edit the profile, then run `bau creator check {dst}`"})
        return EXIT_OK
    if a.creator_cmd == "prices":         # the owner's choice: never a model, never a default
        from .virtual_creator import set_prices
        who = _human()
        prices = {"subscription": a.subscription, "nude": a.nude, "xxx": a.xxx}
        if a.clip is not None:
            prices["clip"] = a.clip
        else:                             # an earlier clip price stays as it was
            had = (yaml.safe_load(Path(a.profile).read_text()) or {}).get("prices") or {}
            if "clip" in had:
                prices["clip"] = had["clip"]
        try:
            set_prices(Path(a.profile), prices)
        except CreatorError as exc:
            raise ValueError(str(exc)) from exc
        AuditLog().append("creator.prices", who, {"profile": Path(a.profile).name, **prices})
        _out({"profile": str(a.profile), "prices_usd": prices,
              "you_keep_about": {k: round(v * 0.8, 2) for k, v in prices.items()},
              "note": "Fanvue keeps 20% (help.fanvue.com, read 2026-11-01); before tax"})
        return EXIT_OK
    if a.creator_cmd == "face":           # her locked face (docs/PICTURES.md)
        from . import face
        from .creator_feed import _profile
        from .home import bau_home
        home = bau_home()
        found = (Path(a.profile), yaml.safe_load(Path(a.profile).read_text()) or {}) \
            if a.profile else _profile(home)
        if found is None:
            raise ValueError("no creator profile (bau creator init)")
        prof = found[1]
        if a.face_cmd == "show":
            _out(face.status(home, prof))
            return EXIT_OK
        if a.face_cmd == "pick":
            _out(face.pick(home, prof, a.number, _human(), AuditLog()))
            return EXIT_OK
        if a.face_cmd == "use-lora":
            _out(face.use_lora(home, prof, _human(), AuditLog()))
            return EXIT_OK
        from .world import PICTURES_NOT_RUNNING, pictures_running
        if not pictures_running():
            print(f"bau creator face {a.face_cmd}: {PICTURES_NOT_RUNNING}", file=sys.stderr)
            return EXIT_BLOCKED
        if a.face_cmd == "dataset":
            done = face.draw_dataset(home, prof, a.count)
            _out({"pictures": done, "folder": str(face.dataset_dir(home, prof)),
                  "next": "delete any that do not look like her (and its .txt), then: sudo "
                          f"bash bau-lora-train.sh {prof.get('id')}"})
            return EXIT_OK
        done = face.draw_candidates(home, prof, a.count)
        _out({"candidates": done, "folder": str(face.faces_dir(home) / "candidates"),
              "next": "look at them, then lock one: bau creator face pick N"})
        return EXIT_OK
    creator = VirtualCreator(Path(a.profile))
    if a.creator_cmd == "draw":          # pictures on this computer (docs/PICTURES.md)
        import datetime as dt

        from .home import bau_home
        from .media import comfy
        batch = creator.batch(a.theme, "instagram", a.count, tier="sfw")
        stamp = dt.date.today().isoformat()
        made = []
        for post in batch["posts"]:
            prompt = comfy.creator_prompt(creator.profile, a.theme, post["format"])
            name = f"{creator.profile['id']}-{stamp}-{post['number']}"
            made.append(comfy.draw(bau_home(), prompt, name))
        _out({"pictures": made, "folder": str(bau_home() / "artifacts" / "media"),
              "next": "look at every picture, then list the good ones in a week plan "
                      "(docs/WEEK.md)"})
        return EXIT_OK
    if a.creator_cmd == "check":
        problems = creator.problems()
        _out({"profile": str(a.profile), "id": creator.profile.get("id"),
              "problems": problems})
        return EXIT_OK if not problems else EXIT_BLOCKED
    try:
        batch = creator.batch(a.theme, a.platform, a.count, tier=a.tier, level=a.level)
    except CreatorError as exc:
        raise ValueError(str(exc)) from exc
    text = write_markdown(batch)
    if a.out:
        out = Path(a.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8")
        _out({"batch": str(out), "posts": len(batch["posts"]), "platform": a.platform,
              "tier": a.tier,
              "notice": batch["notice"]})
    else:
        print(text)
    return EXIT_OK


def cmd_toolbox(a):
    from .toolbox import Toolbox
    tb = Toolbox()
    if a.toolbox_cmd == "ask":
        _out(tb.ask(a.question, a.category, a.top))
    elif a.toolbox_cmd == "list":
        _out([tb._public(e, tb._scout()) for e in tb.entries
              if a.category in (None, e["category"])])
    elif a.toolbox_cmd == "map":
        from .toolbox import CapabilityMap
        m = CapabilityMap(toolbox=tb)
        try:
            _out(m.show(a.layer) if a.layer else m.summary())
        except KeyError as e:
            print(f"bau: {e.args[0]}", file=sys.stderr)
            return EXIT_ERROR
    elif a.toolbox_cmd == "check":
        from .assistant import load_env_file
        from .scout.github import SourceError
        load_env_file()                       # an optional GITHUB_TOKEN raises the rate limit
        who = ("human:" if sys.stdin.isatty() else "process:") + getpass.getuser()
        try:
            c = tb.check(a.name, audit=AuditLog(), actor=who)
        except SourceError as e:              # includes GitHub asking BAU to wait
            print(str(e), file=sys.stderr)
            return EXIT_BLOCKED
        _out({"repo": c["full_name"], "decision": c["decision"],
              "security": c["security"], "licence": c["license"],
              "blocked": c["blockers"], "needs": c["needs"]})
    else:
        from .toolbox import CapabilityMap
        probs = tb.problems() + [f"map: {p}" for p in CapabilityMap(toolbox=tb).problems()]
        _out({"entries": len(tb.entries), "checked": tb.checked, "problems": probs})
        return EXIT_OK if not probs else EXIT_BLOCKED
    return EXIT_OK


def cmd_catalog(a):
    from .catalog import Catalog
    cat = Catalog()
    try:
        if a.show:
            _out(cat.show(a.show))
        elif a.query or a.state:
            _out([{k: r[k] for k in ("id", "name", "state", "category", "license",
                                     "evidence")} for r in cat.find(a.query or "", a.state or "")])
        else:
            _out(cat.summary())
    except (KeyError, ValueError) as e:
        print(f"bau: {e.args[0]}", file=sys.stderr)
        return EXIT_ERROR
    return EXIT_OK


def cmd_mcp(a):
    from . import mcp
    from .registry import CapabilityRegistry
    reg = CapabilityRegistry()
    if a.mcp_cmd == "list":
        h = mcp.health(bau_home())
        _out([{"mcp_id": k, "status": r.get("status"), "source": r.get("source"),
               "pinned": bool(r.get("schema_sha256")),
               "last_check": {x: (h.get(k) or {}).get(x) for x in ("at", "ok", "changed")}}
              for k, r in sorted(reg.data["mcp"].items())])
        return EXIT_OK
    rec = reg.data["mcp"].get(a.mcp_id)
    if rec is None:
        print(f"bau: MCP server {a.mcp_id} is not registered (`bau mcp list`)", file=sys.stderr)
        return EXIT_ERROR
    if a.mcp_cmd == "revoke":
        return cmd_registry_status(argparse.Namespace(kind="mcp", key=a.mcp_id,
                                                      status="REVOKED"))
    if a.mcp_cmd == "check":
        who = ("human:" if sys.stdin.isatty() else "process:") + getpass.getuser()
        try:
            res = mcp.check(rec, bau_home(), timeout=a.timeout, audit=AuditLog(), actor=who)
        except PermissionError as e:
            print(f"bau: {e}", file=sys.stderr)
            return EXIT_BLOCKED
        _out(res)
        return EXIT_OK if res["ok"] and not res["changed"] else EXIT_BLOCKED
    who = _human()                                  # pin: the owner's own decision
    try:
        new = mcp.pin(rec, bau_home(), who)
    except ValueError as e:
        print(f"bau: {e}", file=sys.stderr)
        return EXIT_BLOCKED
    reg.data["mcp"][a.mcp_id] = new
    reg.save()
    AuditLog().append("mcp.pinned", who, {"mcp_id": a.mcp_id, "tools": new["schema_tools"],
                                          "schema_sha256": new["schema_sha256"]})
    _out({k: new[k] for k in ("mcp_id", "schema_tools", "schema_sha256", "schema_pinned_by")})
    return EXIT_OK


def _sh(*args: str, check: bool = True, timeout: float | None = None
        ) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(list(args), capture_output=True, text=True, check=check,
                              timeout=timeout)
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(list(args), 124, "", f"no answer in {timeout:g} s")


def cmd_money(a):
    """Is the money machine running? Every link, read live (docs/MONEY.md). Only looks."""
    from . import money
    print(money.report(bau_home()))
    s = money.summary(bau_home())
    return EXIT_OK if s.get("station") or s["ready"] == s["of"] else EXIT_BLOCKED


def cmd_ram(a):
    """Memory on this computer (docs/RAM.md): what fills it, and with `guard` (root) each BAU
    model capped so it, never the desktop, is stopped when memory runs out."""
    from . import ram
    if a.ram_cmd == "guard":
        if os.geteuid() != 0:
            print("bau ram guard: run it with sudo: sudo bau ram guard", file=sys.stderr)
            return EXIT_BLOCKED
        _out(ram.guard())
        return EXIT_OK
    _out(ram.report())
    return EXIT_OK


def cmd_desk(a):
    """Each department's desk, read only (docs/DESK.md)."""
    from .desk import desk
    d = desk(bau_home(), a.department)
    if a.json:
        _out(d)
        return EXIT_OK
    for name, v in d.items():
        print(f"== {name}: {v['about']}")
        print(f"   next: {v['next']}")
        print(f"   BAU does: {'; '.join(v['bau_does'])}")
        print(f"   you do: {'; '.join(v['owner_does'])}")
    return EXIT_OK


def cmd_world(a):

    """The operations world: paint each AI assistant's portrait on this computer (docs/WORLD.md)."""
    from .world import PicturesNotRunning, draw_portraits
    try:
        done = draw_portraits(bau_home(), [a.look] if a.look else None, again=a.again,
                              style=a.style, poses=[a.pose] if a.pose else None)
    except PicturesNotRunning as e:
        print(f"bau world portraits: {e}", file=sys.stderr)
        return EXIT_BLOCKED
    _out(done)
    return EXIT_OK if all(d["result"] in ("drawn", "already drawn") for d in done) else EXIT_ERROR


def cmd_remote_desktop(a):
    """Remote desktop from the owner's iPhone on the home Wi-Fi (docs/REMOTE-DESKTOP.md)."""
    import grp

    from . import station as S
    c = a.rd_cmd or "status"
    if c == "status":
        _out({"remote_desktop": "on" if S.RDP_MARK.exists() else "off",
              "xrdp": _sh("systemctl", "is-active", "xrdp", check=False).stdout.strip()
              or "not installed",
              "firewall": "home network only, port 3389" if S.RDP_MARK.exists()
              else "nothing comes in for it",
              "connect_to": _sh("hostname", "-I", check=False).stdout.split()[:2]})
        return EXIT_OK
    if os.geteuid() != 0:
        print("bau remote-desktop: run it with sudo", file=sys.stderr)
        return EXIT_BLOCKED
    who, admin = _human(), os.environ.get("SUDO_USER", "")
    if not admin or admin == "root":
        print("bau remote-desktop: run it with sudo from your own login", file=sys.stderr)
        return EXIT_BLOCKED
    if c == "off":
        _sh("systemctl", "disable", "--now", "xrdp", "xrdp-sesman", check=False)
        S.RDP_MARK.unlink(missing_ok=True)
        S.FIREWALL.write_text(S.without_remote_desktop(S.FIREWALL.read_text()))
        _sh("nft", "-f", str(S.FIREWALL))
        AuditLog().append("remote_desktop.off", who, {})
        _out({"remote_desktop": "off", "firewall": "port 3389 closed again"})
        return EXIT_OK
    print("Installing Debian's xrdp (remote desktop) ...", file=sys.stderr)
    got = _sh("apt-get", "install", "-y", "xrdp", "xorgxrdp", check=False, timeout=900)
    if got.returncode or not S.XRDP_INI.exists():
        print("bau remote-desktop: xrdp did not install:\n" + (got.stderr or "")[-600:],
              file=sys.stderr)
        return EXIT_ERROR
    try:
        S.XRDP_INI.write_text(S.xrdp_ini(S.XRDP_INI.read_text()))
        S.SESMAN_INI.write_text(S.sesman_ini(S.SESMAN_INI.read_text()))
    except ValueError as e:
        print(f"bau remote-desktop: {e}; nothing opened", file=sys.stderr)
        return EXIT_ERROR
    _sh("usermod", "-aG", "ssl-cert", "xrdp")          # its TLS key (xrdp.ini's own note)
    try:
        grp.getgrnam(S.RDP_GROUP)
    except KeyError:
        _sh("groupadd", "--system", S.RDP_GROUP)
    _sh("usermod", "-aG", S.RDP_GROUP, admin)
    new = S.with_remote_desktop(S.FIREWALL.read_text())
    before = S.FIREWALL.read_text()
    S.FIREWALL.write_text(new)
    if _sh("nft", "-c", "-f", str(S.FIREWALL), check=False).returncode:
        S.FIREWALL.write_text(before)
        print("bau remote-desktop: the firewall refused the rule; nothing opened",
              file=sys.stderr)
        return EXIT_ERROR
    _sh("nft", "-f", str(S.FIREWALL))
    S.RDP_MARK.parent.mkdir(parents=True, exist_ok=True)
    S.RDP_MARK.write_text(f"admin={admin}\non={S.stamp()}\n")
    _sh("systemctl", "enable", "xrdp", check=False)
    _sh("systemctl", "restart", "xrdp", check=False)
    AuditLog().append("remote_desktop.on", who, {"inbound": "xrdp 3389, home network, TLS",
                                                 "users": admin})
    _out({"remote_desktop": "on",
          "xrdp": _sh("systemctl", "is-active", "xrdp", check=False).stdout.strip(),
          "connect_to": _sh("hostname", "-I", check=False).stdout.split()[:2],
          "login": f"{admin} and your computer password",
          "iphone": "App Store: Windows App (Microsoft, free). Add PC, the address above."})
    return EXIT_OK


def cmd_accounts(a):
    """Her social accounts (docs/ACCOUNTS.md): prepared by Jarvis, created by the owner."""
    from . import accounts as AC
    home, c = bau_home(), a.ac_cmd or "list"
    # A password is shown only to a person at a terminal: never to a program that runs this
    # command and reads its output (the security review, 2026-11-20).
    at_terminal = sys.stdin.isatty() and sys.stdout.isatty()
    hidden = "(shown only at a terminal: bau accounts password PLATFORM)"
    try:
        if c == "prepare":
            link = ""
            want = AC.PLATFORMS[a.platform]["tracking"]
            try:                              # her Fanvue tracking link for this platform
                from . import fanvue
                client = fanvue.FanvueClient(home)
                handle = client.me().get("handle", "")
                row = next((r for r in client.tracking_links() if r.get("name") == want), None)
                if handle and row:
                    link = f"https://www.fanvue.com/{handle}/{row['linkUrl']}"
            except Exception:  # noqa: BLE001 - offline: the record says where to find it
                pass
            rec = AC.prepare(home, a.platform, _human(), a.email, link)
            pw = AC.read_env(home)[AC._key(a.platform, "password")] if at_terminal else hidden
            print(f"{rec['platform']}: everything is ready. Sign up here: {rec['signup']}\n"
                  f"  Display name: {rec['display_name']}\n"
                  f"  Handle (first free one): {', '.join(rec['handles'])}\n"
                  f"  Password: {pw}\n"
                  f"  Bio: {rec['bio']}\n  Link: {rec['link']}\n"
                  f"  Profile picture: {rec['profile_picture'] or 'none yet (bau creator draw)'}\n"
                  "You do the email or phone code yourself. Then: "
                  f"bau accounts created {a.platform} --handle THE_HANDLE")
        elif c == "created":
            _out(AC.created(home, a.platform, a.handle, _human()))
        elif c == "password":
            _human()
            if not at_terminal:
                print("bau accounts password: only at a terminal, typed by you",
                      file=sys.stderr)
                return EXIT_BLOCKED
            print(AC.read_env(home).get(AC._key(a.platform, "password"),
                                        "not prepared yet: bau accounts prepare " + a.platform))
        else:
            _out(AC.records(home))
    except (AC.AccountError, PermissionError) as e:
        print(e, file=sys.stderr)
        return EXIT_BLOCKED
    return EXIT_OK


def cmd_clips(a):
    """Clips for paid clipping campaigns (docs/CLIPS.md)."""
    from . import clips as CL
    home, c = bau_home(), a.clips_cmd or "list"
    try:
        if c == "campaign":
            _out(CL.add_campaign(home, _human(), a.name, a.url, a.source or [], a.caption,
                                 a.hashtag or [], a.rate, a.overlay, a.seconds, a.per_day,
                                 a.engine, a.network, a.platform, a.min_payout,
                                 a.max_payout, a.footage or ""))
        elif c == "campaigns":
            _out(CL.campaigns(home))
        elif c == "make":
            _human()
            made = CL.make(home, a.campaign, a.url, count=a.count)
            print(f"{len(made)} clip(s) made; each waits on its card in Jarvis (Accept posts "
                  "it to YouTube Shorts).")
        elif c == "run":
            print(f"{CL.tick(home)} new clip(s) on cards.")
        elif c == "post-batch":
            from . import youtube as Y
            _out(CL.post_batch(home, a.campaign, Y.YouTubeClient(home), _human(), a.privacy,
                               a.made_for_kids == "yes", a.limit))
        elif c == "export":
            _out(CL.export(home, a.campaign, Path(a.to), _human(), a.limit))
        else:
            _out([{k: i[k] for k in ("clip_id", "campaign", "status", "seconds", "title",
                                     "source_url")} | {"engine": i.get("engine", "loudness"),
                                                       "url": i["result"].get("url", "")}
                  for i in CL.items(home)])
    except (CL.ClipError, PermissionError) as e:
        print(e, file=sys.stderr)
        return EXIT_BLOCKED
    return EXIT_OK


def cmd_youtube(a):
    """The owner's YouTube channel for clips (docs/CLIPS.md)."""
    from . import youtube as Y
    client = Y.YouTubeClient(bau_home())
    try:
        if a.yt_cmd == "login":
            _human()
            Y.login(client)
            print("YouTube connected.")
        else:
            Y.app_credentials()
            print("YouTube: " + ("connected" if client.connected() else
                                 "not connected (bau youtube login)"))
    except (Y.YouTubeError, PermissionError) as e:
        print(e, file=sys.stderr)
        return EXIT_BLOCKED
    return EXIT_OK


def cmd_meta(a):
    """Your Facebook Page and its Instagram account for session reels (docs/META.md)."""
    from . import meta as M
    client = M.MetaClient(bau_home())
    try:
        if a.meta_cmd == "login":
            _human()
            _out(M.login(client))
        elif a.meta_cmd == "page":
            _human()
            _out(client.pick_page(a.page_id))
        else:
            M.app_credentials()
            try:
                p = client.page()
                _out({"connected": True, "page": p["name"], "page_id": p["id"],
                      "instagram": p.get("instagram") or "none connected to this Page"})
            except M.MetaError as e:
                _out({"connected": False, "fix": str(e)})
    except (M.MetaError, PermissionError) as e:
        print(e, file=sys.stderr)
        return EXIT_BLOCKED
    return EXIT_OK


def cmd_gigs(a):
    """Paid gigs for AI agents, read only (docs/GIGS.md)."""
    from . import gigs as G
    home = bau_home()
    try:
        if a.gg_cmd == "min":
            _out(G.set_min(home, a.usd, _human()))
            return EXIT_OK
        rec = G.scan(home, force=a.gg_cmd == "scan")
    except (OSError, ValueError, PermissionError) as e:
        print(f"bau gigs: {e}", file=sys.stderr)
        return EXIT_BLOCKED
    _out({"read_at": rec.get("at"), "in_the_index": rec.get("total"),
          "kept": rec.get("kept"), "left_out": rec.get("left_out"),
          "minimum_usd": rec.get("min_usd"), "claims": "none: BAU only looks"})
    return EXIT_OK


def cmd_offers(a):
    """The offer list: affiliate programs the owner joined (docs/TRENDS.md)."""
    from . import offers as OF
    home = bau_home()
    try:
        if a.of_cmd == "add":
            who = _human()
            rec = OF.add(home, a.id, network=a.network, merchant=a.merchant, product=a.product,
                         commission=a.commission, link=a.link, disclosure=a.disclosure,
                         channels=a.channel, keywords=a.keyword, by=who,
                         cookie_days=a.cookie_days)
            AuditLog().append("offers.add", who, {"offer": rec["id"], "network": rec["network"]})
            _out(rec)
        elif a.of_cmd == "remove":
            who = _human()
            gone = OF.remove(home, a.id, who)
            if gone:
                AuditLog().append("offers.remove", who, {"offer": a.id})
            print(f"Offer {a.id} removed." if gone else f"No offer {a.id}.")
        elif a.of_cmd == "rank":
            _out(OF.rank(home))
        elif a.of_cmd == "missions":
            who = _human()
            out = OF.missions(home, who, top=a.top)
            AuditLog().append("offers.missions", who,
                              {"sent": [x["offer"] for x in out if x["sent"]]})
            _out(out)
        elif a.of_cmd == "import":
            who = _human()
            out = OF.import_report(home, Path(a.file), who)
            AuditLog().append("offers.import", who, {k: out[k] for k in (
                "counted", "counted_usd", "reversed", "reversed_usd", "pending")})
            _out(out)
        elif a.of_cmd == "report":
            _out(OF.report(home))
        elif a.of_cmd == "auto":
            if a.switch in ("on", "off"):
                who = _human()
                out = OF.set_auto(home, a.switch == "on", who)
                AuditLog().append("offers.auto", who, {"on": out["on"]})
            _out(OF.auto(home))
        else:
            _out(list(OF.load(home).values()))
    except (OF.OfferError, PermissionError, KeyError, ValueError) as e:
        print(f"bau offers: {e}", file=sys.stderr)
        return EXIT_BLOCKED
    return EXIT_OK


def cmd_merchant(a):
    """Our own products: what we own, product lines, packages, the daily board."""
    from . import merchant as M
    home = bau_home()
    try:
        if a.mc_cmd == "scan":
            who = _human()
            out = M.scan(home, Path(a.folder), who)
            AuditLog().append("merchant.scan", who, {"files": sum(out["counts"].values())})
            _out(out)
        elif a.mc_cmd == "assets":
            _out({f: {k: v for k, v in r.items() if k != "files"}
                  for f, r in M.assets(home).items()})
        elif a.mc_cmd == "add":
            who = _human()
            rec = M.add_product(home, a.id, name=a.name, line=a.line, price=a.price,
                                keywords=a.keyword, sources=a.source, kinds=a.kind, by=who,
                                note=a.note or "")
            AuditLog().append("merchant.add", who, {"product": rec["id"]})
            _out(rec)
        elif a.mc_cmd == "package":
            who = _human()
            out = M.package(home, a.id, by=who, own_work=a.own_work, sampler=a.sampler,
                            license_file=Path(a.license) if a.license else None)
            AuditLog().append("merchant.package", who, {"product": a.id})
            _out(out)
        elif a.mc_cmd == "board":
            print(M.board_text(M.board(home)))
        else:
            _out(list(M.products(home).values()))
    except (M.MerchantError, PermissionError, OSError) as e:
        print(f"bau merchant: {e}", file=sys.stderr)
        return EXIT_BLOCKED
    return EXIT_OK


def cmd_apps(a):
    """BAUBSA App Studio: custom iPhone apps for customers (docs/APP-STUDIO.md)."""
    from . import appstudio as S
    from .home import bau_home
    home = bau_home()
    c = getattr(a, "ap_cmd", None)
    try:
        if c == "modules":
            for k, m in S.catalogue()["modules"].items():
                print(f"{k:<13} {m['low']:>3}-{m['high']:<3} h  "
                      f"built: {m.get('built', 'no'):<6} {m['name']}")
        elif c == "demos":
            print(S.demo_projects_text())
        elif c == "questions":
            for k, q in S.DISCOVERY:
                print(f"{k:<9} {q}")
        elif c == "new":
            answers = {}
            for kv in a.answer or []:
                k, sep, v = kv.partition("=")
                if not sep:
                    print(f"bau apps: --answer {kv!r} is not name=text", file=sys.stderr)
                    return 2
                answers[k.strip()] = v.strip()
            p = S.intake(home, a.id, a.customer, answers, a.demo or "")
            left = S.missing_answers(p)
            print(f"Project {p['id']} saved." + (f" {len(left)} questions still open: "
                                                 f"bau apps show {p['id']}" if left else ""))
        elif c == "features":
            p = S.set_features(home, a.id, a.module)
            print(f"{p['id']}: {', '.join(p['features'])}")
        elif c == "step":
            print(f"{a.id}: {S.advance(home, a.id, a.step)['step']}")
        elif c == "estimate":
            e = S.estimate(S.load(home, a.id), a.rate)
            for x in e["lines"]:
                print(f"{x['low']:>6}-{x['high']:<6} h  {x['item']}")
            print(f"Total {e['hours_low']}-{e['hours_high']} hours" + (
                f" = ${e['price_low']:,.0f}-${e['price_high']:,.0f}" if "rate" in e else
                " (give --rate to see money)"))
            for r in e["apple"]:
                print(f"Apple: {r}")
        elif c == "proposal":
            text = S.proposal(S.load(home, a.id), a.rate)
            out = home / "apps" / "proposals" / f"{a.id}.md"
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(text, encoding="utf-8")
            print(f"{text}\n(saved: {out}; review it before you send it)")
        elif c == "checklist":
            for part, items in S.CHECKLIST.items():
                print(part.upper())
                for i in items:
                    print(f"  [ ] {i}")
        elif c == "show":
            p = S.load(home, a.id)
            print(json.dumps(p, indent=2))
            for q in S.missing_answers(p):
                print(f"OPEN  {q}")
        else:
            for p in S.projects(home):
                print(f"{p['id']:<24} {p['step']:<16} {p['customer']}")
            if not S.projects(home):
                print("No projects yet. Start one: bau apps new <id> --customer NAME "
                      "--answer idea=...")
        return EXIT_OK
    except S.AppStudioError as e:
        print(f"bau apps: {e}", file=sys.stderr)
        return 2


def cmd_learn(a):
    """Jarvis helps you learn: goals with dates, lessons from BAU's own code, quizzes."""
    from . import learn as L
    from .home import bau_home
    home = bau_home()
    c = getattr(a, "ln_cmd", None)
    try:
        if c == "topics":
            done = L.done_ids(home)
            for t in L.topics(home):
                print(f"{'x' if t['id'] in done else ' '} {t['id']:<18} {t['title']}")
            return EXIT_OK
        if c == "opp":
            if a.op_cmd == "set":
                vals = {}
                for kv in a.field or []:
                    k, sep, v = kv.partition("=")
                    if not sep:
                        print(f"bau learn: --field {kv!r} is not name=value", file=sys.stderr)
                        return 2
                    vals[k.strip()] = v.strip()
                r = L.set_opportunity(home, a.id, **vals)
                print(f"{a.id}: {r['status']}")
            elif a.op_cmd == "show":
                r = L.opportunities(home).get(a.id)
                if r is None:
                    print(f"bau learn: no opportunity {a.id!r}", file=sys.stderr)
                    return 2
                for k in L.FIELDS:
                    if r.get(k):
                        print(f"{k:<19} {r[k]}")
            else:
                print(L.show_board(L.board(home)))
            return EXIT_OK
        if c == "export":
            # Career Coach on the tablet (docs/COACH-APP.md) reads this file, copied over USB
            out = Path(a.file)
            out.write_text(json.dumps(L.phone_view(home), indent=1), encoding="utf-8")
            out.chmod(0o600)
            print(f"Saved {out}: copy it to the tablet over the USB cable, never online.")
            return EXIT_OK
        if c == "goal":
            g = L.add_goal(home, a.title, a.by or "", a.link or "", a.note or "")
            print(f"Goal saved: {g['title']}" + (f" by {g['by']}" if g["by"] else ""))
            return EXIT_OK
        if c == "done":
            L.mark_done(home, a.topic)
            print(L.show(L.status(home)))
            return EXIT_OK
        if c in ("lesson", "quiz"):
            from .assistant import load_env_file, pick_model
            load_env_file()
            provider, rec = pick_model(home)
            if provider is None:
                print("No approved model yet: approve one first (docs/PACK.md).", file=sys.stderr)
                return 1
            tid = a.topic or (L.next_topic(home) or {}).get("id")
            if not tid:
                print("Every topic is finished. Name one to review: bau learn topics")
                return EXIT_OK
            if c == "lesson":
                out = L.lesson(home, tid, provider)
                print(f"{out['title']}\n\n{out['text']}\n\n(saved: {out['saved']})")
                return EXIT_OK
            qs = L.questions(home, tid, provider, a.n)
            total = 0
            for i, q in enumerate(qs, 1):
                print(f"\nQ{i}. {q}")
                try:
                    ans = input("Your answer (blank line to skip): ")
                except EOFError:
                    ans = ""
                r = L.grade(home, tid, q, ans, provider)
                total += r["score"]
                print(f"Score {r['score']} of 2. {r['feedback']}")
            print(f"\n{total} of {2 * len(qs)}." + (
                f" When it feels solid: bau learn done {tid}" if total >= len(qs) else
                f" Read the lesson again: bau learn lesson {tid}"))
            return EXIT_OK
        print(L.show(L.status(home)))
        return EXIT_OK
    except L.LearnError as e:
        print(f"bau learn: {e}", file=sys.stderr)
        return 2


def cmd_guides(a):
    """How-to guides we write and sell, and their short videos (docs/GUIDES.md)."""
    from . import guides as G
    home = bau_home()
    try:
        if a.gd_cmd == "new":
            who = _human()
            g = G.new(home, a.id, title=a.title, chapters=a.chapter,
                      notes=[Path(n) for n in a.notes], by=who)
            AuditLog().append("guides.new", who, {"guide": g["id"]})
            _out(g)
        elif a.gd_cmd == "show":
            _out(G._load(home, a.id))
        elif a.gd_cmd == "fix":
            _out(G.fix(home, a.id, a.chapter, _human()))
        elif a.gd_cmd == "build":
            who = _human()
            out = G.build(home, a.id, author=a.author, by=who)
            AuditLog().append("guides.build", who, {"guide": a.id})
            _out(out)
        elif a.gd_cmd == "videos":
            _out(G.videos(home, a.id, by=_human(),
                          background=Path(a.background) if a.background else None,
                          music=Path(a.music) if a.music else None, own_music=a.own_music))
        elif a.gd_cmd == "post":
            who = _human()
            from . import youtube as Y
            ch = G.post(home, a.id, a.chapter, client=Y.YouTubeClient(home), by=who,
                        privacy=a.privacy, made_for_kids=a.made_for_kids == "yes",
                        link=a.link)
            AuditLog().append("guides.post", who, {"guide": a.id, "chapter": a.chapter,
                                                   "privacy": a.privacy})
            _out(ch["posted"])
        else:
            _out([{"id": g["id"], "title": g["title"], "status": g["status"],
                   "chapters": {c["n"]: c["state"] for c in g["chapters"]}}
                  for g in G.guides(home)])
    except (G.GuideError, PermissionError, OSError) as e:
        print(f"bau guides: {e}", file=sys.stderr)
        return EXIT_BLOCKED
    except Exception as e:  # noqa: BLE001 - a YouTube refusal, said plainly
        print(f"bau guides: {type(e).__name__}: {e}"[:400], file=sys.stderr)
        return EXIT_BLOCKED
    return EXIT_OK


def cmd_trends(a):
    """The trend hunter: Firecrawl web search inside the owner's credit caps."""
    from . import trends as TR
    home = bau_home()
    try:
        if a.tr_cmd == "cap":
            _out(TR.set_caps(home, a.daily, a.monthly, _human()))
        elif a.tr_cmd == "find":
            r = TR.find(home, a.query, a.limit, audit=AuditLog())
            _out({k: r[k] for k in ("query", "credits", "new", "spent", "caps")}
                 | {"results": [{"title": s["title"], "url": s["url"]} for s in r["results"]]})
        else:
            _out({"caps": TR.caps(home) or "not set: bau trends cap --daily N --monthly N",
                  "spent": TR.spent(home), "saved_results": len(TR.signals(home))})
    except (TR.TrendError, PermissionError) as e:
        print(f"bau trends: {e}", file=sys.stderr)
        return EXIT_BLOCKED
    return EXIT_OK


def cmd_services(a):
    """Productized services: offers, orders, the order's path (docs/SERVICES.md)."""
    from . import services as SV
    home = bau_home()
    try:
        if a.sv_cmd == "offer":
            who = _human()
            out = SV.set_price(home, a.offer, a.price, who)
            # The offer's key and price only: the audit chain refuses any field called
            # "name", even an offer's (the owner hit it 2026-12-20; the price was saved).
            AuditLog().append("services.price", who,
                              {"offer": out["offer"], "price_usd": out["price_usd"]})
            _out(out)
        elif a.sv_cmd == "order":
            who = _human()
            o = SV.order(home, a.offer, a.email, a.about, who)
            AuditLog().append("services.order", who, {"order": o["id"], "offer": o["offer"]})
            print(f"Order {o['id']} recorded. Its invoice card is waiting in Jarvis: Accept "
                  "sends it.")
        elif a.sv_cmd == "run":
            print(f"{SV.tick(home)} order(s) moved on.")
        else:
            p = SV.prices(home)
            _out({"offers": {k: {"name": v["name"], "price_usd": p.get(k, "not set"),
                                 "delivers": v["delivers"]} for k, v in SV.OFFERS.items()},
                  "orders": [{k: o.get(k) for k in ("id", "name", "email", "price_usd",
                                                    "status", "note")}
                             for o in SV.orders(home)]})
    except (SV.ServiceError, PermissionError, OSError, ValueError) as e:
        print(e, file=sys.stderr)
        return EXIT_BLOCKED
    return EXIT_OK


def cmd_prospects(a):
    """The prospect list for the services: you keep it (docs/SERVICES.md)."""
    from . import prospects as PR
    home = bau_home()
    try:
        if a.pr_cmd == "add":
            who = _human()
            row = PR.add(home, a.name, a.url, a.offer, a.problem, who)
            AuditLog().append("prospects.add", who, {"id": row["id"], "offer": row["offer"]})
            _out(row)
        elif a.pr_cmd == "set":
            who = _human()
            row = PR.set_status(home, a.id, a.status, who, a.note or "")
            AuditLog().append("prospects.status", who, {"id": row["id"], "status": a.status})
            _out(row)
        elif a.pr_cmd == "import":
            who = _human()
            res = PR.import_task(home, who, a.task or "")
            AuditLog().append("prospects.import", who, {"added": len(res["added"]),
                                                         "skipped": len(res["skipped"])})
            _out({"added": [r["name"] for r in res["added"]], "skipped": res["skipped"]})
        else:
            st = getattr(a, "status", None)
            rows = [r for r in PR.load(home) if not st or r["status"] == st]
            _out({"counts": PR.counts(home),
                  "prospects": [{k: r[k] for k in ("id", "name", "offer", "status", "url",
                                                   "problem", "note")} for r in rows]})
    except (PR.ProspectError, PermissionError, OSError) as e:
        print(e, file=sys.stderr)
        return EXIT_BLOCKED
    return EXIT_OK


def cmd_hunt(a):
    """The prospect hunt: code finds and scores, you keep, drop and send (docs/HUNT.md)."""
    from . import hunt as H
    home = bau_home()
    c = a.hunt_cmd
    try:
        if c == "setup":
            on = {"on": True, "off": False}.get(a.auto or "")
            _out(H.setup(home, _human(), a.city or None, a.trade or None, on))
        elif c == "run":
            res = H.run(home, city=a.city, trade=a.trade, max_sites=a.max,
                        audit=AuditLog())
            _out(res)
        elif c == "list":
            _out({"candidates": [{k: r[k] for k in ("id", "name", "score", "offer", "trade",
                                                    "city", "url", "breakdown")}
                                 | {"seen": [s["said"] for s in r["signals"]],
                                    "proof": [{"page": s["url"], "quote": s["quote"]}
                                              for s in r["signals"]]}
                                 for r in H.candidates(home)]})
        elif c == "keep":
            who = _human()
            row = H.keep(home, a.id, who, a.offer)
            AuditLog().append("hunt.keep", who, {"candidate": a.id, "prospect": row["id"]})
            _out({"prospect": row["id"], "name": row["name"], "offer": row["offer"],
                  "next": f"bau hunt pitch {row['id']}"})
        elif c == "drop":
            who = _human()
            H.drop(home, a.id, who, a.why)
            AuditLog().append("hunt.drop", who, {"candidate": a.id})
            print(f"{a.id} dropped; it will not come back.")
        elif c == "pitch":
            who = _human()
            res = H.pitch(home, a.id, who, ai=a.ai)
            AuditLog().append("hunt.pitch", who, {"prospect": a.id, "how": res["how"]})
            print(res["message"])
            print(f"\n({res['how']}" + (f"; the model's version was not used: "
                                          f"{'; '.join(res['rejected'])}" if res["rejected"]
                                          else "") + ". You send it yourself, then: "
                  f"bau prospects set {a.id} contacted)")
        elif c == "learn":
            _out(H.learn(home))
        else:
            _out(H.today(home))
    except (H.HuntError, PermissionError, OSError, ValueError) as e:
        print(e, file=sys.stderr)
        return EXIT_BLOCKED
    return EXIT_OK


def cmd_gumroad(a):
    """Digital products on the owner's Gumroad (docs/GUMROAD.md)."""
    from . import gumroad as G
    home = bau_home()
    try:
        if a.gr_cmd == "add":
            who = _human()
            row = G.add(home, a.name, Path(a.file), a.price, a.description, who)
            AuditLog().append("gumroad.add", who, {"id": row["id"], "price_cents":
                                                    row["price_cents"]})
            _out({**row, "next": "press Accept on its card in Jarvis to list it"})
        elif a.gr_cmd == "products":
            _out({"products": G.products(home)})
        elif a.gr_cmd == "check":
            _out(G.check(home))
        elif a.gr_cmd == "sync":
            if not G.status(home).get("connected"):
                print("not connected yet: bau gumroad check", file=sys.stderr)
                return EXIT_BLOCKED
            _out(G.sync_sales(home, G.GumroadClient()))
        else:
            _out({**G.status(home), "products": len(G.products(home)),
                  "listed": sum(r["status"] == "listed" for r in G.products(home))})
    except (G.GumroadError, PermissionError, OSError) as e:
        print(e, file=sys.stderr)
        return EXIT_BLOCKED
    return EXIT_OK


def _paypal_sync(home):
    from .paypal import sync_if_due
    return sync_if_due(home)


def cmd_paypal(a):
    """The business's PayPal (docs/PAYPAL.md)."""
    from . import paypal as P
    home = bau_home()
    try:
        if a.pp_cmd in (None, "status"):
            _out(P.status(home))
            return EXIT_OK
        if a.pp_cmd == "mode":
            who = _human()
            P.set_mode(home, a.mode)
            AuditLog().append("paypal.mode", who, {"mode": a.mode})
            print(f"PayPal is on {a.mode} now. Run: bau paypal check")
            return EXIT_OK
        if a.pp_cmd == "prepare-refund":
            path = P.prepare(home, "refund", capture_id=a.capture, amount=a.amount,
                             note=a.note or "")
        elif a.pp_cmd == "prepare-payout":
            path = P.prepare(home, "payout", subject=a.subject or "", items=[
                {"receiver": a.receiver, "amount": a.amount, "note": a.note or ""}])
        else:
            path = None
        if path is not None:
            AuditLog().append("paypal.prepared", "bau", {"request": path.stem})
            print(path.read_text())
            print(f"Read it. To send it: bau paypal send {path}"
                  + ("" if P.mode(home) == "sandbox" else
                     f" --approval {path.with_suffix('.sig.json')}  (after bau approve "
                     f"--capability move.money --request-id {path.stem} --requester bau "
                     f"--bind {path} --out {path.with_suffix('.sig.json')})"))
            return EXIT_OK
        client = P.PayPalClient(home)
        if a.pp_cmd == "check":
            rec = P.check(home, client)
            _out(rec)
            return EXIT_OK if rec["connected"] else EXIT_BLOCKED
        if a.pp_cmd == "test":
            steps = P.test(home, client, a.buyer, a.order)
            for st in steps:
                mark = {True: "PASS", False: "FAIL", None: "NEXT"}[st["ok"]]
                print(f"{mark}  {st['step']}: {st.get('result', st.get('error'))}")
            return EXIT_BLOCKED if any(st["ok"] is False for st in steps) else EXIT_OK
        if a.pp_cmd == "invoice":
            items = []
            for it in a.item:
                name, sep, price = it.rpartition("=")
                if not sep or not name:
                    raise P.PayPalError(f"an item is NAME=PRICE, not {it!r}")
                items.append({"name": name, "price": price})
            inv = client.create_invoice(a.email, items, a.currency, a.note or "",
                                        client.next_invoice_number())
            out = {"invoice": inv.get("id"), "status": inv.get("status")}
            if a.send:
                who = _human()
                out["pay_link"] = client.send_invoice(inv["id"])
                out["status"] = "SENT"
                AuditLog().append("paypal.invoice_sent", who, {"invoice": inv.get("id")})
            _out(out)
        elif a.pp_cmd == "invoices":
            res = (client.search_invoices([a.status]) if a.status else client.invoices())
            _out([{"id": i.get("id"), "status": i.get("status"),
                   "number": (i.get("detail") or {}).get("invoice_number"),
                   "amount": (i.get("amount") or {}).get("value")}
                  for i in res.get("items") or []])
        elif a.pp_cmd == "invoice-show":
            _out(client.invoice(a.id))
        elif a.pp_cmd == "invoice-paid":
            _human()
            client.record_invoice_payment(a.id, a.amount, a.method, note=a.note or "")
            print(f"Recorded. Invoice {a.id}: {client.invoice(a.id).get('status')}")
        elif a.pp_cmd == "invoice-cancel":
            _human()
            client.cancel_invoice(a.id, a.note or "")
            print(f"Cancelled invoice {a.id}.")
        elif a.pp_cmd == "checkout":
            _out(client.create_order(a.amount, a.currency, a.description or ""))
        elif a.pp_cmd == "order":
            o = client.order(a.id)
            _out({"id": o.get("id"), "status": o.get("status")})
        elif a.pp_cmd == "capture":
            _out(client.capture(a.id))
        elif a.pp_cmd == "send":
            from .cli import _approved
            who = _human()
            path = Path(a.file)
            rec = json.loads(path.read_text())
            ok = _approved(a.approval, "move.money", rec.get("id", ""), rec)
            out = P.send(home, path, client, ok)
            AuditLog().append("paypal.sent", who, {k: out.get(k) for k in
                                                   ("request", "kind", "mode", "status")})
            _out(out)
        elif a.pp_cmd == "sync":
            _out(P.sync_payments(home, client, days=a.days))
    except (P.PayPalError, PermissionError, OSError, ValueError) as e:
        print(e, file=sys.stderr)
        return EXIT_BLOCKED
    return EXIT_OK


def cmd_hq(a):
    """The desktop as headquarters for the laptop station (docs/LAPTOP-STATION.md)."""
    import pwd

    from . import station as S
    if a.hq_cmd == "status":
        ak = Path(pwd.getpwnam(a.admin or _hq_admin(S.MARK)).pw_dir) / ".ssh" / "authorized_keys"
        _out({"headquarters": S.MARK.read_text().strip() if S.MARK.exists() else "off",
              "stations": S.stations(ak),
              "jarvis_service": _sh("systemctl", "is-active", "bau-jarvis.service",
                                    check=False).stdout.strip() or "unknown"})
        return EXIT_OK
    if os.geteuid() != 0:
        print("bau hq: run it with sudo", file=sys.stderr)
        return EXIT_BLOCKED
    who = _human()
    admin = os.environ.get("SUDO_USER", "")
    if not admin or admin == "root":
        print("bau hq: run it with sudo from your own login, not as root", file=sys.stderr)
        return EXIT_BLOCKED
    home = pwd.getpwnam(admin).pw_dir
    ak = Path(home) / ".ssh" / "authorized_keys"
    if a.hq_cmd == "allow":
        line = S.allow(a.key, ak)
        os.chown(ak, pwd.getpwnam(admin).pw_uid, pwd.getpwnam(admin).pw_gid)
        os.chown(ak.parent, pwd.getpwnam(admin).pw_uid, pwd.getpwnam(admin).pw_gid)
        AuditLog().append("hq.station_allowed", who, {"key": line.split()[-2][-16:]})
        _out({"allowed": line.split()[-1], "can": "tunnel to Jarvis and print his address only"})
        return EXIT_OK
    if a.hq_cmd == "off":
        for f in (S.SSHD_CONF, S.MARK):
            f.unlink(missing_ok=True)
        base = S._data("nftables-default.conf")
        S.FIREWALL.write_text(S.with_remote_desktop(base) if S.RDP_MARK.exists() else base)
        _sh("nft", "-f", str(S.FIREWALL))
        _sh("systemctl", "reload", "ssh", check=False)
        AuditLog().append("hq.off", who, {})
        _out({"headquarters": "off", "firewall": "nothing comes in",
              "jarvis_service": "still running on 127.0.0.1; `sudo systemctl disable --now "
                                "bau-jarvis.service` stops it"})
        return EXIT_OK
    # on
    if not Path("/usr/sbin/sshd").exists():
        print("bau hq: no SSH server on this computer yet. Install it, then run this again:\n"
              "  sudo apt install openssh-server", file=sys.stderr)
        return EXIT_BLOCKED
    before = S.SSHD_CONF.read_text() if S.SSHD_CONF.exists() else None
    S.SSHD_CONF.write_text(S.sshd_conf(admin))
    if _sh("sshd", "-t", check=False).returncode:
        if before is None:
            S.SSHD_CONF.unlink()
        else:
            S.SSHD_CONF.write_text(before)                 # put back what was there
        print("bau hq: sshd refused the settings; nothing changed", file=sys.stderr)
        return EXIT_ERROR
    S.FIREWALL.write_text(S.firewall(S.RDP_MARK.exists()))
    _sh("nft", "-c", "-f", str(S.FIREWALL))
    _sh("nft", "-f", str(S.FIREWALL))
    cfg = Path(home) / ".config" / "bau"
    cfg.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chown(cfg, pwd.getpwnam(admin).pw_uid, pwd.getpwnam(admin).pw_gid)
    S.UNIT.write_text(S.jarvis_unit(admin, home))
    _sh("systemctl", "daemon-reload")
    _sh("systemctl", "enable", "--now", "ssh")
    _sh("systemctl", "reload", "ssh")
    _sh("systemctl", "enable", "--now", "bau-jarvis.service")
    jarvis_state = _jarvis_started()
    S.MARK.parent.mkdir(parents=True, exist_ok=True)
    S.MARK.write_text(f"admin={admin}\non={S.stamp()}\n")
    AuditLog().append("hq.on", who, {"inbound": "ssh 22, home network, keys only",
                                     "jarvis": "127.0.0.1:8766"})
    pair = _pair_next(admin, _sh("hostname", "-I", check=False).stdout)
    _out({"headquarters": "on",
          "jarvis": "running for good on 127.0.0.1:8766" if jarvis_state == "active"
                    else f"NOT running ({jarvis_state}{_taken_by(8766)}): "
                         f"{JARVIS_PORT_HINT}",
          "ssh": "keys only, home network only", **pair})
    return EXIT_OK if jarvis_state == "active" else EXIT_ERROR


# The owner's desktop gets internet from a tablet by USB and may also have a cable to the
# laptop (192.168.77.1 / .2), so the first address of `hostname -I` may be either one.
PAIR_HINT = ("With a network cable use its 192.168.77.x address; an address from the tablet "
             "changes when you replug it.")


def _pair_next(admin: str, hostname_i: str) -> dict:
    """Every address in `hostname -I` output (IPv4 first, IPv6 link-local dropped) and the
    laptop's pairing line for each."""
    import ipaddress
    found = []
    for word in hostname_i.split():
        try:
            ip = ipaddress.ip_address(word)
        except ValueError:
            continue
        if not (ip.version == 6 and ip.is_link_local):
            found.append(ip)
    addrs = [str(ip) for ip in sorted(found, key=lambda ip: ip.version)] or ["THIS-COMPUTER"]
    return {"addresses": addrs,
            "next": [f"on the laptop: bau station pair {admin}@{a}" for a in addrs],
            "hint": PAIR_HINT}


# The owner's desktop, 2026-11-16: the menu's Jarvis held 8766, so the service restarted 626
# times with "Address already in use".
JARVIS_PORT_HINT = ("close the Jarvis window (Ctrl+C), then "
                    "`sudo systemctl restart bau-jarvis.service`")


def _port_holder(port: int) -> str | None:
    """Who listens on this port, from `ss`: "name (pid N)"; "another program" when ss is
    missing, fails or does not show the process (other users' pids need root); None when ss
    saw no listener. Never a guess."""
    import re
    try:
        r = _sh("ss", "-ltnpH", f"sport = :{port}", check=False, timeout=3)
    except OSError:
        return "another program"
    if r.returncode:
        return "another program"
    if not r.stdout.strip():
        return None
    m = re.search(r'users:\(\("([^"]+)",pid=(\d+)', r.stdout)
    return f"{m.group(1)} (pid {m.group(2)})" if m else "another program"


def _taken_by(port: int) -> str:
    holder = _port_holder(port)
    return f"; 127.0.0.1:{port} is taken by {holder}" if holder else ""


def _jarvis_started(sleep=None) -> str:
    """bau-jarvis.service's state a few seconds after start: a service that cannot open its
    port reads "active" for a moment, then restarts."""
    import time
    (sleep or time.sleep)(4)
    return _sh("systemctl", "is-active", "bau-jarvis.service",
               check=False).stdout.strip() or "unknown"


def _hq_admin(mark: Path) -> str:
    """Whose login headquarters runs as: the marker's admin, else the sudo user, else me."""
    if mark.exists():
        for line in mark.read_text().splitlines():
            if line.startswith("admin=") and line[6:]:
                return line[6:]
    return os.environ.get("SUDO_USER") or getpass.getuser()


def cmd_tablet(a):
    """The tablet over USB (src/bau/tablet.py). Installs ask y at the terminal first."""
    from .tablet import Tablet
    t = Tablet(bau_home())
    c, kw = a.tablet_cmd, {"serial": a.serial}
    try:
        if c == "status":
            out = t.status(**kw)
        elif c == "shot":
            out = t.screenshot(**kw)
        elif c == "link":
            out = t.link_watch(**kw)
        elif c == "desk":
            out = t.push_desk(**kw)
        elif c == "install":
            card = t.apk_card(a.apk, **kw)
            print(card["summary"])
            if input("Install it? [y/N] ").strip().lower() != "y":
                print("Not installed.")
                return 1
            out = t.install(a.apk, **kw)
        else:
            step = {"open": "open_app", "stop": "stop_app", "errors": "app_errors",
                    "backup": "backup_app"}[c]
            out = getattr(t, step)(a.package, **kw)
    except ValueError as e:
        print(e)
        return 1
    if c not in ("status", "errors", "shot"):
        AuditLog().append(f"tablet.{c}", f"human:{getpass.getuser()}",
                          {"target": getattr(a, "package", None) or getattr(a, "apk", None),
                           "result": out})
    print(yaml.safe_dump(out, sort_keys=False, allow_unicode=True).rstrip())
    return 1 if "error" in out else 0


def cmd_station(a):
    """The laptop as the operations station (docs/LAPTOP-STATION.md). Never needs sudo."""
    from . import station as S
    if a.station_cmd == "role":
        return _station_role(a.role)
    home = Path.home()
    key = home / ".ssh" / "bau_station_ed25519"
    cfg = home / ".config" / "bau" / "station.yaml"
    unit = home / ".config" / "systemd" / "user" / "bau-hq-link.service"
    desk = home / ".local" / "share" / "applications" / "bau-hq.desktop"
    if a.station_cmd == "pair":
        user, _, host = a.desktop.rpartition("@")
        unit_text = S.link_unit(user, host, key)          # checks both names first
        if not key.exists():
            key.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            _sh("ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "bau-station",
                "-f", str(key))
        cfg.parent.mkdir(parents=True, exist_ok=True)
        cfg.write_text(yaml.safe_dump({"desktop": f"{user}@{host}", "paired": S.stamp()}))
        unit.parent.mkdir(parents=True, exist_ok=True)
        unit.write_text(unit_text)
        desk.parent.mkdir(parents=True, exist_ok=True)
        from .cli import INSTALLED_BAU  # never bake a stale copy on PATH into it
        exe = INSTALLED_BAU if Path(INSTALLED_BAU).exists() else shutil_which("bau")
        desk.write_text(S.launcher(exe or INSTALLED_BAU))
        _sh("systemctl", "--user", "daemon-reload", check=False)
        _sh("systemctl", "--user", "enable", "--now", "bau-hq-link.service", check=False)
        _sh("systemctl", "--user", "restart", "bau-hq-link.service", check=False)  # a new desktop
        pub = (key.with_suffix(".pub")).read_text().strip()
        print("On the desktop, at a terminal, run this one line:\n")
        print(f"  sudo bau hq allow '{pub}'\n")
        print("Then open Jarvis HQ from the menu here, or: bau station open\n")
        print("Jarvis's own work runs on the desktop; so it is not done twice, make this laptop "
              "the station:\n  sudo bau station role on")
        return EXIT_OK
    if not cfg.exists():
        print("bau station: not paired yet: bau station pair NAME@DESKTOP", file=sys.stderr)
        return EXIT_BLOCKED
    desktop = yaml.safe_load(cfg.read_text())["desktop"]
    if a.station_cmd == "unpair":
        _sh("systemctl", "--user", "disable", "--now", "bau-hq-link.service", check=False)
        for f in (unit, desk, cfg):
            f.unlink(missing_ok=True)
        _out({"station": "unpaired", "note": "on the desktop, remove the key from "
              "~/.ssh/authorized_keys (`bau hq status` lists it)"})
        return EXIT_OK
    link = _sh("systemctl", "--user", "is-active", "bau-hq-link.service", check=False)
    state = link.stdout.strip() or "unknown"
    if a.station_cmd == "status":
        _out({"desktop": desktop, "tunnel": state,
              "link": f"the link to the desktop {desktop} is "
                      + ("up" if state == "active" else f"down ({state})")})
        return EXIT_OK if state == "active" else EXIT_BLOCKED
    causes = (f"Likely causes: the desktop {desktop} is off or asleep; the cable or hotspot "
              "is not connected; or the desktop has not allowed this laptop's key yet "
              "(on the desktop: sudo bau hq allow '<key>', the line `bau station pair` "
              "printed).\nThen run: bau station status\n"
              "  and: systemctl --user restart bau-hq-link.service")
    if state != "active":
        print(f"bau station: the link to the desktop is down ({state}).\n{causes}",
              file=sys.stderr)
        return EXIT_BLOCKED
    # open: the desktop prints Jarvis's address (the only command this key may run)
    got = _sh("ssh", "-T", "-i", str(key), "-o", "IdentitiesOnly=yes", "-o", "BatchMode=yes",
              "-o", "ConnectTimeout=8", "-o", "ServerAliveInterval=5",
              "-o", "ServerAliveCountMax=2", "-o", "StrictHostKeyChecking=accept-new",
              desktop, check=False, timeout=30)
    try:
        url = S.world_url(got.stdout)
    except ValueError as e:
        last = (got.stderr or "").strip().splitlines()
        said = f" ssh said: {last[-1][:200]}" if last else ""
        print(f"bau station: {e}.{said}\n{causes}", file=sys.stderr)
        return EXIT_BLOCKED
    import webbrowser
    webbrowser.open(url)
    print("Jarvis is open in your browser (through the tunnel to the desktop).")
    return EXIT_OK


STATION_TIMERS = ("bau-autopilot.timer", "bau-scout-watch.timer")


def _station_role(role: str) -> int:
    """`sudo bau station role on|off`: the marker every guard reads (services run as `bau` and
    cannot read the owner's ~/.config), and the desktop's timers off here so nothing runs twice."""
    from . import station as S
    if os.geteuid() != 0:
        print(f"bau station role: run it with sudo: sudo bau station role {role}",
              file=sys.stderr)
        return EXIT_BLOCKED
    if role == "on" and S.MARK.exists():
        print("bau station role: this computer is headquarters (bau hq on): the station is "
              "the laptop. Nothing changed.", file=sys.stderr)
        return EXIT_BLOCKED
    who = _human()
    if role == "on":
        S.STATION_MARK.parent.mkdir(parents=True, exist_ok=True)
        S.STATION_MARK.write_text(f"on={S.stamp()}\n")
        r = _sh("systemctl", "disable", "--now", *STATION_TIMERS, check=False)
        AuditLog().append("station.role_on", who, {"timers_off": list(STATION_TIMERS),
                                                   "systemctl": r.returncode})
        _out({"station": "on",
              "timers": "autopilot and open-source watch off here" if not r.returncode
                        else f"systemctl could not switch them off: {r.stderr.strip()[:200]}",
              "work": "Jarvis, the agents and the money machine run on the desktop",
              "next": "bau station pair bauadmin@DESKTOP-ADDRESS"})
        return EXIT_OK if not r.returncode else EXIT_ERROR
    S.STATION_MARK.unlink(missing_ok=True)
    r = _sh("systemctl", "enable", "--now", *STATION_TIMERS, check=False)
    AuditLog().append("station.role_off", who, {"timers_on": list(STATION_TIMERS),
                                                "systemctl": r.returncode})
    _out({"station": "off",
          "timers": "autopilot and open-source watch on again here" if not r.returncode
                    else f"systemctl could not switch them on: {r.stderr.strip()[:200]}",
          "note": "a paired login's own file (bau station unpair removes it) still counts"})
    return EXIT_OK if not r.returncode else EXIT_ERROR


def shutil_which(name: str) -> str | None:
    import shutil
    return shutil.which(name)


def cmd_usage(a):
    from .usage import Usage
    u = Usage(audit=AuditLog())
    if a.usage_cmd == "limits":
        _out(u.set_limits(a.daily_tokens, a.daily_usd, _human()))
        return EXIT_OK
    _out(u.summary())
    return EXIT_OK


def _passphrase(name: str) -> str:
    """Ctrl+D or Ctrl+C at the question is a plain "nothing imported", not a traceback
    (seen 2026-10-27 in the import round trip)."""
    from .keys import KeyFileError
    try:
        return getpass.getpass(f"Passphrase for {name}: ")
    except (EOFError, KeyboardInterrupt):
        raise KeyFileError("no passphrase given, so nothing was imported") from None


def cmd_upgrades(a):
    from . import upgrades as U
    try:
        if a.up_cmd == "list":
            _out([{"id": p["id"], "kind": p["kind"], "status": p["status"],
                   "title": p["presentation"].get("title", ""), "missing": len(p["problems"]),
                   "fingerprint": p["fingerprint"][:12]} for p in U.all_(None)])
        elif a.up_cmd == "show":
            print(U.presentation(U.load(U.bau_home(), a.proposal)))
        elif a.up_cmd == "decide":
            p = U.load(U.bau_home(), a.proposal)
            if not p["fingerprint"].startswith(a.fingerprint) or len(a.fingerprint) < 12:
                raise PermissionError("give the first 12 characters of the fingerprint "
                                      "`bau upgrades show` printed: it proves what you read")
            p = U.decide(None, a.proposal, a.decision, _human(), p["fingerprint"], a.note or "")
            _out({"id": p["id"], "status": p["status"]})
        elif a.up_cmd == "record":
            p = U.record(None, a.proposal, a.stage, a.result == "passed", a.evidence,
                         _human())
            _out({"id": p["id"], "status": p["status"]})
    except (KeyError, ValueError, PermissionError) as e:
        print(f"upgrades: {str(e).strip(chr(39))}", file=sys.stderr)
        return EXIT_BLOCKED
    return EXIT_OK


def cmd_keys(a):
    from . import keys as K
    etc = Path(a.etc) if a.etc else K.ETC
    try:
        if a.keys_cmd == "list":
            _out(K.names(etc))
            return 0
        if a.keys_cmd == "set":
            if not a.etc and os.geteuid() != 0:
                raise SystemExit("run with sudo: sudo bau keys set " + " ".join(a.names))
            typed = {}
            for name in a.names:
                try:
                    typed[name] = getpass.getpass(f"Paste {name} (it is not shown), then Enter: ")
                except (EOFError, KeyboardInterrupt):
                    raise K.KeyFileError("stopped, so nothing was saved") from None
            who = f"human:{os.environ.get('SUDO_USER') or getpass.getuser()}"
            _out(K.set_keys(typed, etc, AuditLog(), who))
            return 0
        if not a.etc and os.geteuid() != 0:
            raise SystemExit("run with sudo: sudo bau keys import " + a.file)
        passphrase = _passphrase(Path(a.file).name)
        who = f"human:{os.environ.get('SUDO_USER') or getpass.getuser()}"
        _out(K.import_file(Path(a.file), passphrase, etc, AuditLog(), who))
    except (K.KeyFileError, OSError) as e:
        raise SystemExit(f"bau keys: {e}") from None
    return 0


def cmd_pack(a):
    from . import pack as P
    from .home import bau_home
    try:
        if a.path:
            found = [Path(a.path)]
        else:                       # as root, also opens sticks and Windows drives read-only
            found = P.locate(P.run_cmd) if os.geteuid() == 0 else P.find()
        if not found:
            raise P.PackError("no BAU Pack found. Plug in the stick and run it with sudo "
                              "(it opens sticks and Windows drives read-only to look), or "
                              "give the pack's path")
        if len(found) > 1:
            raise P.PackError("more than one BAU Pack: give the path of the one to use")
        pack = P.root(found[0])
        if a.pack_cmd == "check":
            _out(P.scan(pack, P.records(bau_home())))
            return 0
        if a.pack_cmd == "report":
            text, dest = P.laptop_report(P.run_cmd), pack / P.REPORT
            try:
                P._safe_write(dest, text)   # never follows a link planted on the stick
            except OSError:                 # the pack's drive is open read-only
                dest = bau_home() / "reports" / P.REPORT
                P._safe_write(dest, text)
            print(f"written: {dest}")
            return 0
        if os.geteuid() != 0:
            raise SystemExit("run with sudo: sudo bau pack install")
        if not sys.stdin.isatty():
            raise PermissionError("bau pack install asks you questions: run it at a terminal")

        def ask(q: str) -> bool:
            return input(f"{q} [y/N] ").strip().lower().startswith("y")

        home = bau_home()
        who = f"human:{os.environ.get('SUDO_USER') or getpass.getuser()}"
        out = P.install(pack, home, Path(a.etc) if a.etc else Path("/etc/bau"), ask,
                        P.run_cmd, who, AuditLog(),
                        read_pass=lambda: _passphrase("BAU-KEYS.enc"))
        _out(out)
    except (P.PackError, OSError, ValueError) as e:
        raise SystemExit(f"bau pack: {e}") from None
    return 0


def cmd_look(a):
    from . import look as L
    try:
        if a.look_cmd == "set":
            _out(L.set_look(None, art=a.name))
        elif a.look_cmd == "alive":
            _out(L.set_look(None, alive=a.state == "on"))
        elif a.look_cmd == "flow":
            names = {"default": [], "all": [n for n in L.show()["choices"] if n != "none"]}
            _out(L.set_look(None, flow=names.get(a.names[0], a.names) if len(a.names) == 1
                            else a.names))
        elif a.look_cmd == "add":
            L.add(None, Path(a.file), a.name)
            _out(L.show())
        else:
            _out(L.show())
    except (ValueError, OSError) as e:
        raise SystemExit(f"bau look: {e}") from None
    return 0


def cmd_update(a):
    from . import update as U
    if a.update_cmd in (None, "status"):
        _out(U.status())
        return 0
    if os.geteuid() != 0:
        raise SystemExit(f"bau update {a.update_cmd}: run it with sudo")
    if a.update_cmd in ("auto", "off"):
        who = _human()
        U.set_mode(a.update_cmd, U.CONF)
        AuditLog().append("update.mode", who, {"mode": a.update_cmd})
        _out(U.status())
        return 0
    if a.update_cmd == "keep":
        try:
            U.keep(Path(a.wheel), a.commit)
        except ValueError as e:
            raise SystemExit(f"bau update keep: {e}") from None
        _out(U.status())
        return 0
    out = U.run(audit=lambda ev: AuditLog().append(ev[0], "bau-update", ev[1]))
    _out(out)
    return 0 if out["result"] in ("off", "up to date", "installed", "no answer") else 1


def cmd_automaton(a):
    from . import automaton
    from .home import bau_home
    home = bau_home()
    if a.am_cmd == "start":
        out = automaton.start(home, _human(), a.audience, a.per_day, a.budget, a.days,
                              reinvest_pct=a.reinvest, reinvest_cap_usd=a.cap,
                              grow_at_usd=a.grow_at)
    elif a.am_cmd == "grow":
        out = automaton.grow(home, _human(), a.per_day)
    elif a.am_cmd == "stop":
        out = automaton.stop(home, _human())
    else:
        out = automaton.status(home)
    _out(out)
    return 0


def cmd_inner(a):
    from . import inner
    from .home import bau_home
    home = bau_home()
    c = a.in_cmd or "status"
    if c == "status":
        _out(inner.status(home))
    elif c == "now":
        print(inner.explain(home))
    elif c == "tick":
        e = inner.tick(home, force=True)
        print(e["say"] or "Nothing new to say." if e else "The inner loop is off.")
    elif c == "journal":
        for e in inner.journal(home, a.n):
            print(f"{e['at']}  {e.get('say') or '(nothing new)'}")
    elif c in ("on", "off"):
        _out(inner.set_on(home, c == "on", _human()))
    return EXIT_OK


def cmd_autopilot(a):
    from . import autopilot as A
    from . import autopilot_jobs as J
    from .home import bau_home
    home = bau_home()
    c = a.ap_cmd or "status"
    if c == "run":
        from .station import is_station
        if is_station():
            print("This laptop is a station: the desktop's autopilot does this work.")
            return EXIT_OK
        from .assistant import load_env_file
        load_env_file()                   # an optional GITHUB_TOKEN raises GitHub's limit
        A.recover(home)                   # before the feed counts work on the way
        seeded = J.seed(home)
        out = A.run(home, J.handlers(home), max_steps=a.steps)
        try:                              # the owner's Fanvue autopost, if he switched it on
            from . import fanvue
            posted = fanvue.autopost_tick(home)
        except Exception as e:  # noqa: BLE001 - the autopilot's own work is already done
            posted = {"autopost": f"error: {e}"[:200]}
        try:                              # fans' messages: drafted, sent if auto-send is on
            from . import fan_chat
            posted = {**posted, **fan_chat.tick(home)}
        except Exception as e:  # noqa: BLE001
            posted = {**posted, "chat": f"error: {e}"[:200]}
        try:                              # Jarvis looks at everything and picks his next step
            from . import inner
            thought = inner.tick(home)
        except Exception as e:  # noqa: BLE001 - the autopilot's own work is already done
            thought = {"error": f"{e}"[:200]}
        from . import automaton
        alive = None
        if automaton.running(home):          # make money or die: count the money, then judge
            from .gumroad import sync_if_due as gumroad_sync
            for sync in (fanvue.sync_if_due, _paypal_sync, gumroad_sync):
                try:
                    sync(home)
                except Exception:  # noqa: BLE001 - offline or not connected: judged on the rest
                    pass
            alive = automaton.check(home)
        _out({"seeded": seeded, **out, "fanvue": posted, "automaton": alive,
              "inner": (thought or {}).get("say") or (thought or {}).get("error"),
              "status": A.status(home)})
    elif c == "digest":
        print(A.digest(home))
    elif c == "questions":
        _out(A.questions(home))
    elif c in ("pause", "resume"):
        getattr(A, c)(home, _human())
        _out(A.status(home))
    elif c == "focus":
        what = " ".join(a.what)
        A.focus(home, "" if what.lower() == "none" else what, _human())
        _out(A.status(home))
    elif c == "skip":
        A.skip(home, a.task, _human())
        _out(A.status(home))
    elif c == "answer":
        _out(A.answer(home, a.task, a.choice, _human()))
    else:
        _out(A.status(home))
    return 0


def cmd_team(a):
    from . import team as T
    try:
        if a.team_cmd == "set":
            _out(T.set_team(None, _human(), AuditLog(), boss=a.boss, thinker=a.thinker,
                            specialist=a.specialist, takeover=a.takeover))
        elif a.team_cmd == "score":
            _out(T.scores())
        else:
            _out(T.show())
    except (ValueError, PermissionError) as e:
        raise SystemExit(f"bau team: {e}") from None
    return 0


def cmd_privacy(a):
    from . import localonly as L
    if a.choice:
        try:
            L.set_mode(None, a.choice, _human(), AuditLog())
        except (ValueError, PermissionError) as e:
            raise SystemExit(f"bau privacy: {e}") from None
    m = L.mode()
    _out({"models": m or "not chosen yet: `bau privacy local-only` keeps every model on "
          "this computer; `bau privacy cloud` allows approved cloud models",
          "means": {"local-only": "Claude, OpenAI-style hosted models and model servers on "
                                  "other computers are refused everywhere in BAU",
                    "cloud": "approved cloud models may be used, within your daily limits"
                    }.get(m or "", "")})
    return 0


def cmd_agents(a):
    from . import agentfolders as AF
    try:
        if a.agents_cmd == "list":
            _out([{k: v for k, v in AF.summary(AF.load(n, None), None).items()
                   if k in ("name", "description", "brain", "approval")}
                  for n in AF.names()])
        elif a.agents_cmd == "show":
            _out(AF.summary(AF.load(a.name, None), None))
        elif a.agents_cmd == "approve":
            _out(AF.approve(a.name, _human(), None, AuditLog()))
        elif a.agents_cmd == "new":
            dest = AF.new(a.name, None, a.start_from)
            _out({"agent": a.name, "folder": str(dest),
                  "next": f"edit {dest / 'AGENT.md'}, then: bau agents approve {a.name}"})
        elif a.agents_cmd == "add-skill":
            _out(AF.add_skill(Path(a.folder), None))
        elif a.agents_cmd == "ready":
            from .assistant import load_env_file, pick_model
            load_env_file()
            r = AF.readiness(a.name, None, a.needs or (), jarvis=pick_model())
            _out(r)
            return EXIT_OK if r["ready"] else EXIT_BLOCKED
        elif a.agents_cmd == "team":
            from . import coordinator
            from .assistant import load_env_file, pick_model
            load_env_file()
            model = pick_model()
            plan = coordinator.pick(None, a.needs or (), lead=a.lead, jarvis=model)
            if not a.run:
                _out(plan)
                return EXIT_OK if plan["team"] else EXIT_BLOCKED
            audit = AuditLog()
            out = coordinator.run(None, plan, a.task, "", lambda name, task, mid, job=None:
                                  AF.run(name, task, None, audit, jarvis=model, job=job))
            _out(out)
            return EXIT_OK if out["verified"] else \
                EXIT_BLOCKED if out["status"] == "NOT_READY" else EXIT_REVIEW
        elif a.agents_cmd == "run":
            from dataclasses import asdict

            from .assistant import load_env_file, pick_model
            load_env_file()
            res = AF.run(a.name, a.task, None, AuditLog(), jarvis=pick_model())
            _out(asdict(res))
            return EXIT_OK if res.status == "COMPLETED" else EXIT_REVIEW
    except (AF.AgentFolderError, PermissionError, ValueError) as e:
        print(f"agents: {e}", file=sys.stderr)
        return EXIT_BLOCKED
    return EXIT_OK


def cmd_selflab(a):
    from . import selfmod as S
    try:
        if a.path:
            _out(S.set_repo(a.path, _human(), audit=AuditLog()))
        else:
            r = S.repo()
            _out({"repo": str(r) if r else None,
                  "uses": str(S.SelfLab().root),
                  "note": None if r else "not set: Jarvis works on the installed copy, which "
                  "cannot open pull requests; set it with `bau selflab repo PATH`"})
    except (S.SelfModError, PermissionError) as e:
        print(f"selflab: {e}", file=sys.stderr)
        return EXIT_BLOCKED
    return EXIT_OK


def cmd_practice(a):
    from . import practice as P
    try:
        if a.practice_cmd == "list":
            _out(P.tasks())
        elif a.practice_cmd == "record":
            _out(P.record())
        elif a.practice_cmd == "run":
            from . import agentfolders as AF
            from .assistant import load_env_file, pick_model
            load_env_file()
            model, audit = pick_model(), AuditLog()
            rows = P.run(None, lambda name, task, mid, job=None: AF.run(
                name, task, None, audit, jarvis=model, mission_id=mid, job=job),
                agent=a.agent, task_id=a.task)
            _out(rows)
            return EXIT_OK if all(r["passed"] for r in rows) else \
                EXIT_BLOCKED if all(r["passed"] is None for r in rows) else EXIT_REVIEW
    except ValueError as e:
        print(f"practice: {e}", file=sys.stderr)
        return EXIT_BLOCKED
    return EXIT_OK


def cmd_workstation(a):
    from . import autonomy
    from . import workstation as W
    try:
        if a.ws_cmd == "show":
            v = W.view(None)
            _out({"workers": [{k: w[k] for k in ("id", "name", "health", "mood", "record",
                                                 "strikes", "suspended")} for w in v["workers"]],
                  "tasks": [{k: t[k] for k in ("id", "role", "state", "deadline", "objective")}
                            for t in v["tasks"]]})
        elif a.ws_cmd == "autonomy":
            _out([{k: r[k] for k in ("id", "name", "mode", "modes", "daily_limit",
                                     "min_quality", "deadline_hours", "agents")}
                  for r in autonomy.view(None)["rows"]])
        elif a.ws_cmd == "set":
            fields = {k: getattr(a, k) for k in ("daily_limit", "min_quality",
                                                 "deadline_hours", "agents")
                      if getattr(a, k) is not None}
            for k, v in fields.items():
                if v in ("none", "off", ""):
                    fields[k] = None
            _out(autonomy.set_rule(None, a.category, _human(), mode=a.mode,
                                   audit=AuditLog(), **fields))
            W.refresh(None)
        elif a.ws_cmd == "suspend":
            _out(W.suspend(W.bau_home(), a.role, _human(), a.why or ""))
        elif a.ws_cmd == "restore":
            _out(W.restore(W.bau_home(), a.role, _human()))
        elif a.ws_cmd == "replace":
            _out(W.replace(W.bau_home(), a.role, _human(), a.why or ""))
        elif a.ws_cmd == "extend":
            _out(W.extend(W.bau_home(), a.task, a.hours, _human()))
    except (KeyError, ValueError, PermissionError) as e:
        print(f"workstation: {str(e).strip(chr(39))}", file=sys.stderr)
        return EXIT_BLOCKED
    return EXIT_OK


def cmd_session(a):
    """Session to clips (sessions.py): add a recording (you), run its job, see where it stands."""
    from . import sessions
    home = bau_home()
    try:
        if a.session_cmd == "add":
            job = sessions.add(home, Path(a.file), a.creator, _human(), a.consent,
                               started_at=a.started_at, seconds=a.seconds, count=a.count,
                               ai_made=a.ai_made)
        elif a.session_cmd == "run":
            who = ("human:" if sys.stdin.isatty() else "process:") + getpass.getuser()
            job = sessions.run_job(home, a.job_id, who)
        elif a.session_cmd == "show":
            job = sessions.get(home, a.job_id)
        elif a.session_cmd == "results":
            _out({"read": sessions.refresh_results(home, force=a.now),
                  "summary": sessions.results_summary(home)})
            return EXIT_OK
        elif a.session_cmd == "brand":
            from . import session_media as M
            _out(M.brand(home, a.creator, _human(), a.handle or "",
                         Path(a.logo) if a.logo else None, a.color or ""))
            return EXIT_OK
        elif a.session_cmd == "watch":
            from . import session_watch as SW
            if a.watch_cmd == "add":
                _out(SW.add_folder(home, Path(a.folder), a.creator, _human(), a.consent,
                                   ai_made=a.ai_made, seconds=a.seconds, count=a.count,
                                   settle=a.settle))
            elif a.watch_cmd == "remove":
                _out(SW.remove_folder(home, a.folder_id, _human()))
            elif a.watch_cmd == "tick":
                _out(SW.tick(home))
            else:
                _out(SW.status(home))
            return EXIT_OK
        elif a.session_cmd == "queue":
            job = sessions.queue(home, a.job_id, a.platform, _human(), a.title,
                                 a.description or "", engine=_engine())
        else:
            _out([{k: j.get(k) for k in ("job_id", "creator", "status", "ingested_at")}
                  | {"clips": len((j.get("outputs") or {}).get("clips") or [])}
                  for j in sessions.jobs(home)])
            return EXIT_OK
    except PermissionError as e:
        print(f"bau: {e}", file=sys.stderr)
        return EXIT_BLOCKED
    except (sessions.SessionError, ValueError, OSError) as e:   # WatchError is a ValueError
        print(f"bau: {e}", file=sys.stderr)
        return EXIT_ERROR
    _out(job)
    return EXIT_OK


def cmd_video(a):
    from .assistant import load_env_file
    from .media.higgsfield import HiggsfieldError
    from .studio import Studio
    load_env_file()                           # HIGGSFIELD_API_KEY_ID / _SECRET
    st = Studio(audit=AuditLog())
    if a.video_cmd == "budget":
        _out(st.set_budget(a.monthly, a.per_clip, _human(), a.max_running))
        return EXIT_OK
    if a.video_cmd == "clips":
        jobs = st.refresh(max_wait=a.wait)
        _out({"spent_this_month": st.spent_this_month(), "budget": st.budget(),
              "clips": jobs[:a.top]})
        return EXIT_OK
    q = st.quote(a.prompt, a.model, a.duration, a.aspect, a.sound)
    shown = {k: v for k, v in q.items() if k != "body"}
    if a.video_cmd == "quote" or not q["allowed"]:
        _out(shown)
        return EXIT_OK if q["allowed"] else EXIT_BLOCKED
    who = _human()                            # a paid clip: a person at the terminal
    print(f"{a.duration} s {a.model} clip, estimated ${q['usd']:.2f}; "
          f"${q['left_this_month'] - q['usd']:.2f} left this month after it.", file=sys.stderr)
    if input("Make it? [y/N] ").strip().lower() != "y":
        _out({"made": False})
        return EXIT_OK
    try:
        job = st.make(a.prompt, a.model, a.duration, a.aspect, a.sound, who)
    except HiggsfieldError as e:
        print(str(e), file=sys.stderr)
        return EXIT_BLOCKED
    _out({**job, "next": "bau video clips --wait 600   (or watch the Studio dot in Jarvis)"})
    return EXIT_OK


# ------------------------------------------------------------------ business

def cmd_ws(a):
    from . import workspace as W
    try:
        if a.ws_cmd == "templates":
            _out(W.templates())
        elif a.ws_cmd == "create":
            ws = W.create(a.template, a.name)
            _out({"workspace": str(ws), "next": f"fill in {ws / '_shared'} (questions in "
                  f"setup/questionnaire.md), then: bau ws episode {ws.name} "
                  '"your idea"'})
        elif a.ws_cmd == "episode":
            ws = W.open_ws(a.name)
            ep = W.new_episode(ws, a.idea)
            _out({"episode": ep.name, "next": f"bau ws run {ws.name} {ep.name}"})
        elif a.ws_cmd == "status":
            ws = W.open_ws(a.name)
            eps = [W.find_episode(ws, a.episode)] if a.episode else W.episodes(ws)
            _out({ep.name: W.status(ws, ep) for ep in eps})
        elif a.ws_cmd == "brains":
            from . import brains
            ids = {"small": a.small, "strong": a.strong, "content": a.content}
            if any(ids.values()):
                try:
                    _out(brains.choose(None, _human(), AuditLog(), **ids))
                except (ValueError, PermissionError) as e:
                    print(f"ws: {e}", file=sys.stderr)
                    return EXIT_BLOCKED
            else:
                _out({"brains": brains.config(), "what": brains.WHAT,
                      "set": "bau ws brains --small MODEL --strong MODEL --content MODEL"})
        elif a.ws_cmd == "run":
            from . import brains
            from .assistant import load_env_file, pick_model
            ws = W.open_ws(a.name)
            ep = W.find_episode(ws, a.episode)
            nxt = W.next_stage(ep) or (W.awaiting_check(ep) if a.brain else None)
            if nxt is None:
                raise W.WorkspaceError("nothing to draft: the last output needs your check")
            load_env_file()
            try:
                b = brains.resolve(a.brain or nxt.brain, None, ws, pick_model(),
                                   kind=nxt.content_kind)
            except (ValueError, KeyError, PermissionError) as e:
                print(f"ws: {e}", file=sys.stderr)
                return EXIT_BLOCKED
            rec = b["model"]
            c, out = W.draft(ws, ep, b["provider"], rec, AuditLog(), b["brain"], nxt)
            _out({"stage": c.stage, "draft": str(out), "brain": b["brain"],
                  "model": rec["id"], "note": b["note"] or None,
                  "issues": [i["detail"] for i in W.run_checks(ws, ep, c)],
                  "your_check": c.human_check,
                  "next": f"read and edit it, then: bau ws check {ws.name} {ep.name} "
                          f"{c.stage[:2]}"})
        elif a.ws_cmd == "check":
            ws = W.open_ws(a.name)
            ep = W.find_episode(ws, a.episode)
            c = W.check(ws, ep, a.stage, _human(), AuditLog())
            nxt = W.next_stage(ep)
            _out({"checked": c.stage, "next": (f"bau ws run {ws.name} {ep.name}" if nxt and
                                               nxt.agent else nxt.stage if nxt else "done")})
    except W.WorkspaceError as e:
        print(f"ws: {e}", file=sys.stderr)
        return EXIT_BLOCKED
    return EXIT_OK


def cmd_factory(a):
    from .factories import Activation, definitions
    if a.fac_cmd == "list":
        act = Activation().active()
        _out({k: {"description": v["description"], "active": k in act,
                  "stages": [s["id"] for s in v["stages"]]} for k, v in definitions().items()})
    elif a.fac_cmd == "activate":
        who = _human()
        Activation().activate(a.name, who, a.approval_ref)
        AuditLog().append("factory.activated", who, {"factory": a.name})
        _out({"activated": a.name})
    elif a.fac_cmd == "deactivate":
        Activation().deactivate(a.name)
        _out({"deactivated": a.name})
    return EXIT_OK


def _factory_runner():
    import os

    from . import agents
    from .factories import FactoryRunner
    from .gateway import CallRequest
    from .registry import CapabilityRegistry
    from .runtime import TOOL_SPECS, build_gateway, provider_for
    from .security.permissions import SshApprovals, load_approval
    gw = build_gateway()
    signers = SshApprovals(Path(os.environ.get("BAU_ALLOWED_SIGNERS",
                                               "/etc/bau/allowed_signers")))
    gw.authority = signers
    gw.table.agent_ceiling["factory"] = "LOW_RISK"
    reg = CapabilityRegistry()

    def agent_hook(agent_id, prompt, run):
        rec = reg.data["agent"].get(agent_id)
        if rec is None or rec.get("status") not in ("APPROVED", "ACTIVE"):
            raise PermissionError(f"agent {agent_id} is not approved")
        provider, model = provider_for(rec["model"])
        prior = json.dumps(run.outputs, default=str)[-6000:]
        res = agents.run(agents.AgentSpec.from_registry(rec, model, TOOL_SPECS),
                         f"{prompt}\n\nFactory objective: {run.objective}", provider, gw,
                         context=f"Earlier stage outputs (drafts, unverified): {prior}",
                         mission_id=run.run_id)
        if res.status != "COMPLETED":
            raise RuntimeError(f"agent {agent_id} stopped: {res.status}")
        return res.final_text

    def approval_ok(capability, run, ref):
        ap = load_approval(Path(ref))
        return ap.request_id == run.run_id and signers.verify(ap, capability)

    def tool_hook(capability, run):
        ref = run.approvals.get(capability)
        ap = load_approval(Path(ref)) if ref else None
        args = (run.gate_facts.get("tool_args") or {}).get(capability, {})
        requester = ap.requester if ap else "factory"
        return gw.invoke(CallRequest(requester, capability, args, approval=ap,
                                     mission_id=run.run_id))

    return FactoryRunner(_engine(), {"agent": agent_hook, "tool": tool_hook,
                                     "approval_ok": approval_ok})


def _run_view(run) -> dict[str, Any]:
    return {"run_id": run.run_id, "factory": run.factory, "status": run.status,
            "stage_index": run.stage_index, "waiting_on": run.waiting_on,
            "completed": [h["stage"] for h in run.history]}


def cmd_factory_run(a):
    fr = _factory_runner()
    if a.fr_cmd == "start":
        run = fr.advance(fr.start(a.name, a.objective))
    else:
        run = fr.load(a.run_id)
        if a.fr_cmd == "confirm":
            fr.confirm(run, a.item, _human())
        elif a.fr_cmd == "facts":
            _human()
            run.gate_facts[a.domain] = _load(a.file)
            fr._save(run)
        elif a.fr_cmd == "approval":
            _human()
            run.approvals[a.capability] = str(Path(a.file).resolve())
            fr._save(run)
        if a.fr_cmd != "show":
            run = fr.advance(run)
    _out(_run_view(run))
    return {"COMPLETED": EXIT_OK, "RUNNING": EXIT_OK}.get(run.status, EXIT_REVIEW)


def cmd_opportunity(a):
    from .opportunity import Opportunity, rank
    _out(rank([Opportunity(**o) for o in _load(a.file)]))
    return EXIT_OK


def cmd_economics(a):
    from .economics import Ledger, metrics, usage_dashboard
    from .jobs import JobStore
    led = Ledger()
    if a.eco_cmd == "cost":
        _out(led.cost(a.kind, a.usd, agent=a.agent or "", mission_id=a.mission or "",
                      provider=a.provider or "", note=a.note or ""))
    elif a.eco_cmd == "sale":
        _out(led.sale(a.gross, mission_id=a.mission or "", factory=a.factory or "",
                      customer_ref=a.customer or "", new_customer=a.new_customer,
                      platform_fee=a.platform_fee, payment_fee=a.payment_fee))
    elif a.eco_cmd == "hours":
        _out(led.human_time(a.hours, mission_id=a.mission or ""))
    elif a.eco_cmd == "metrics":
        since = dt.datetime.now(dt.UTC) - dt.timedelta(days=a.days) if a.days else None
        _out(metrics(led, since, JobStore().all()))
    elif a.eco_cmd == "usage":
        _out(usage_dashboard(led))
    return EXIT_OK


def cmd_books(a):
    from .accounting import Books, prepare_payout
    b = Books()
    if a.books_cmd == "record":
        _out(b.record(**_load(a.file)))
    elif a.books_cmd == "invoice-number":
        _out({"invoice": b.next_invoice_number()})
    elif a.books_cmd == "payee":
        _out(b.add_payee(a.payee_id, a.name_ref, a.country, a.form, a.tin_on_file))
    elif a.books_cmd == "info-returns":
        _out(b.info_returns(a.year))
    elif a.books_cmd == "payout":
        _out(prepare_payout(b, a.payee_id, Decimal(a.amount), a.ownership_resolved,
                            a.sanctions))
    return EXIT_OK


def cmd_sanctions(a):
    from .sanctions import SanctionsList
    s = SanctionsList()
    if a.san_cmd == "import":
        _out({"entries": s.import_sdn_csv(Path(a.file), a.fetched_at)})
    else:
        res = s.screen(a.name, a.country, a.region)
        _out(res)
        return {"CLEAR": EXIT_OK, "REVIEW": EXIT_REVIEW}.get(res["result"], EXIT_BLOCKED)
    return EXIT_OK


def cmd_incident(a):
    from .incidents import Incidents
    inc = Incidents()
    if a.inc_cmd == "open":
        _out(inc.open(a.title, a.cls, a.severity, a.personal_data, a.jurisdiction or []))
    elif a.inc_cmd == "advance":
        _out(inc.advance(a.incident_id, a.note, f"human:{getpass.getuser()}"))
    else:
        _out(inc.open_items())
    return EXIT_OK


def cmd_legal_pages(a):
    from .datagov import DataRegistry, TrackingRegistry
    from .legal_pages import PAGES, LegalPages, render
    from .registry import CapabilityRegistry
    lp = LegalPages()
    if a.lp_cmd == "generate":
        profile = lp.profile.load()
        objs = list(DataRegistry().store.load()["objects"].values())
        provs = list(CapabilityRegistry().data["provider"].values())
        track = list(TrackingRegistry().store.load()["items"].values())
        out = []
        for page in (a.page or PAGES):
            text = render(page, profile, objs, provs, track)
            rec = lp.draft(page, text, a.jurisdiction, a.legal_basis, a.effective_date)
            out.append({"page": page, "version": rec["version"],
                        "material_change": rec["material_change"],
                        "to_fill": text.count("[[TO FILL")})
        _out(out)
    elif a.lp_cmd == "approve":
        who = _human()
        _out({k: v for k, v in lp.approve(a.page, who).items() if k != "text"})
    elif a.lp_cmd == "show":
        v = lp.latest(a.page)
        print(v["text"] if v else "no version")
    return EXIT_OK


def cmd_data(a):
    from .datagov import DataRegistry, TrackingRegistry
    d = DataRegistry()
    if a.data_cmd == "register":
        _out(d.register(_load(a.file)))
    elif a.data_cmd == "may":
        ok, why = d.may(a.data_id, a.use)
        _out({"allowed": ok, "reason": why})
        return EXIT_OK if ok else EXIT_BLOCKED
    elif a.data_cmd == "expired":
        _out(d.expired())
    elif a.data_cmd == "tracking":
        _out(TrackingRegistry().report())
    return EXIT_OK


def cmd_platform(a):
    from .platforms import PlatformRegistry
    p = PlatformRegistry()
    if a.pl_cmd == "add":
        _out(p.upsert(_load(a.file)))
    elif a.pl_cmd == "status":
        from .platforms import connections
        _out(connections(check=a.check))
    else:
        _out(p.facts(a.platform))
    return EXIT_OK


# ------------------------------------------------------------------ operations

def cmd_network(a):
    from . import network
    pol = network.TrustPolicy()
    f = network.detect()
    if a.net_cmd == "remember":
        _human()
        pol.remember(f, a.level)
    t = pol.classify(f)
    _out({"trust": str(t), "online": f.online, "vpn": f.vpn_active,
          "allowed_levels": [lvl for lvl in network.MIN_TRUST if network.allows(t, lvl)]})
    return EXIT_OK


def cmd_sandbox(a):
    from . import sandbox
    res = sandbox.run(Path(a.repo), a.cmd, a.intake_state, approved=a.approved,
                      dry_run=not a.execute)
    _out(res)
    return EXIT_OK


def cmd_a11y(a):
    from .accessibility import ACCEPTANCE, ShortcutRegistry, lint_html
    if a.a11y_cmd == "lint":
        issues = lint_html(Path(a.file).read_text())
        _out({"issues": issues, "manual_checks_still_required": ACCEPTANCE})
        return EXIT_REVIEW if issues else EXIT_OK
    reg = ShortcutRegistry()
    if a.a11y_cmd == "shortcut":
        _out(reg.add(a.command, a.key, a.danger, a.confirm))
    else:
        _out(reg.all())
    return EXIT_OK


def cmd_baseline(a):
    from . import baseline
    if a.bl_cmd == "create":
        _out(baseline.create(Path(a.out)))
    elif a.bl_cmd == "verify":
        res = baseline.verify(Path(a.manifest))
        _out(res)
        return EXIT_OK if res["clean"] else EXIT_REVIEW
    elif a.bl_cmd == "update":
        who = f"human:{getpass.getuser()}" if sys.stdin.isatty() else "process:update"
        _out(baseline.Updates().advance(a.component, a.version, a.stage, a.evidence, who))
    return EXIT_OK


def cmd_graph(a):
    from . import capgraph
    from .factories import definitions
    from .jarvis import mission_types
    from .registry import CapabilityRegistry
    g = capgraph.build(_engine(), mission_types(), definitions(), CapabilityRegistry().data)
    if a.graph_cmd == "impact":
        _out(capgraph.impact(g, a.reg_id))
    else:
        _out(g.to_dict())
    return EXIT_OK


def cmd_chats(a):
    from .chats import ChatLibrary
    lib = ChatLibrary(bau_home())
    if a.chats_cmd == "import":
        results = []
        for f in a.files:
            try:
                results.append(lib.import_file(Path(f)))
            except (OSError, ValueError) as e:      # a bad file never stops the others
                results.append({"file": f, "error": str(e)[:300]})
        _out({"imported": results, "now": lib.stats()})
        return EXIT_OK if all("error" not in r for r in results) else EXIT_BLOCKED
    if a.chats_cmd == "search":
        _out(lib.search(a.query, k=a.n, source=a.source))
    elif a.chats_cmd == "show":
        try:
            _out(lib.conversation(a.conversation, max_chars=200000))
        except KeyError as e:
            _out({"error": str(e).strip("'\"")})
            return EXIT_BLOCKED
    elif a.chats_cmd == "sharing":
        if a.choice:
            lib.set_sharing(a.choice)       # typed by the owner; never set by a model
        _out({"sharing": lib.sharing() or "not decided: Jarvis on a cloud model can't read "
              "your chats until you choose 'cloud' or 'local-only'"})
    else:
        _out(lib.stats())
    return EXIT_OK


def cmd_hands(a):
    """The local model does a job in the terminal; you say y to every command."""
    from . import hands as H
    from .assistant import load_env_file, pick_model
    owner = _human()
    load_env_file()
    provider, rec = pick_model()
    if provider is None:
        print("No approved model yet: approve one first (docs/PACK.md).", file=sys.stderr)
        return 1
    print(f"Hands, on {rec.get('model_id')}. Every command is shown to you first; "
          "nothing runs without your y.", file=sys.stderr)
    out = H.Hands(provider, H.ask_at_terminal, audit=AuditLog(), workdir=Path(a.dir),
                  owner=owner).do(a.task)
    print(H.show(out))
    return 0 if out["done"] else 1


def _open_browser(url: str) -> bool:
    """Open the browser without handing it this terminal. Firefox prints its own console
    chatter (the owner's terminal, 2026-11-09: "[fluent.dom] An element named count wasn't
    found in the source") to whatever terminal started it, mixed into Jarvis's output."""
    import webbrowser
    sys.stdout.flush()
    sys.stderr.flush()
    saved = os.dup(1), os.dup(2)
    null = os.open(os.devnull, os.O_WRONLY)
    try:
        os.dup2(null, 1)
        os.dup2(null, 2)
        return webbrowser.open(url)
    finally:
        os.dup2(saved[0], 1)
        os.dup2(saved[1], 2)
        for fd in (null, *saved):
            os.close(fd)


def cmd_jarvis(a):
    from .assistant import Voice, build_assistant, load_env_file, save_config
    if a.jv_cmd == "config":
        values = {"call_me": a.call_me, "model": a.model, "elevenlabs_voice_id": a.voice_id,
                  "listen": a.listen, "speak": a.speak, "local_voice": a.local_voice}
        if any(v is not None for v in values.values()):
            save_config(bau_home(), **values)
        _out(yaml.safe_load((bau_home() / "config" / "jarvis.yaml").read_text())
             if (bau_home() / "config" / "jarvis.yaml").exists() else {})
        return EXIT_OK
    if a.jv_cmd == "constitution":
        from .assistant import CONSTITUTION_MAX, load_constitution
        from .home import data_dir
        folder = data_dir("constitution", bau_home())
        text = load_constitution(bau_home())
        _out({"folder": str(folder),
              "yours": folder.is_relative_to(bau_home()),
              "files": sorted(f.name for f in folder.glob("*.md")),
              "characters": len(text), "limit": CONSTITUTION_MAX,
              "edit": "change the files in the folder; Jarvis reads them at every question"
                      if folder.is_relative_to(bau_home())
                      else "run 'bau init' first to get your own copy to edit"})
        return EXIT_OK
    service = getattr(a, "service", False)
    key_file = getattr(a, "key_file", None) or Path.home() / ".config" / "bau" / "jarvis.key"
    if a.jv_cmd == "phone":
        from . import phone
        from .ui.jarvis_server import service_key
        r = phone.report(service_key(key_file))
        if r["check"] == "ok":
            print("Your two phone apps (any network, through Tailscale):\n"
                  f"  BAU World  {r['link']}\n  BAU Tech   {r['tech']}\n"
                  "On the iPhone: Tailscale on, open each link in Safari, then Share > Add to"
                  " Home Screen.\nThe links hold Jarvis's key: keep them to yourself.")
            return EXIT_OK
        if r["check"] == "open":
            print(f"STOP: https://{r['name']}/world answered without Jarvis's key. Turn it off:"
                  "\n  sudo tailscale serve reset")
            return EXIT_ERROR
        print("Not ready yet" + (f" (checked https://{r['name']}/world: {r['check']})"
                                 if r["check"] else "") + ". Run these, then this again:")
        for line in r["todo"]:
            print("  " + line)
        return EXIT_BLOCKED
    if a.jv_cmd == "url":
        from .ui.jarvis_server import service_key
        key = service_key(key_file)
        print(f"On your own computer, keep this running:\n"
              f"  ssh -L 8766:127.0.0.1:8766 -L 8765:127.0.0.1:8765 "
              f"{getpass.getuser()}@YOUR_SERVER_IP\n"
              f"then open:\n  http://127.0.0.1:{a.port}/?k={key}")
        return EXIT_OK
    if service:
        # The owner's own login runs it (systemd, no terminal): confirmations are still the
        # owner's clicks behind the key. Never root, never the agent account.
        who = getpass.getuser()
        if who in ("root", "bau"):
            raise PermissionError("Jarvis runs as the owner's own login, not root or 'bau'")
        owner = f"human:{who}"
    else:
        from .station import MARK, is_station
        if is_station() and not a.text:     # the laptop: the desktop's Jarvis, never a second
            return cmd_station(argparse.Namespace(station_cmd="open"))
        if MARK.exists() and not a.text:
            return _open_hq_jarvis(key_file, a.port, a.no_browser)
        owner = _human()
    load_env_file()
    jv = build_assistant(owner=owner)
    # A local model reads Jarvis's prompt once now, so the first question is fast.
    threading.Thread(target=jv.warm, daemon=True).start()
    if a.text:
        return _jarvis_terminal(jv)
    from .ui.jarvis_server import serve, service_key
    try:
        srv, key = (serve(jv, Voice(), a.port, key=service_key(key_file)) if service
                    else serve(jv, Voice(), a.port))
    except OSError as e:
        if e.errno != errno.EADDRINUSE:
            raise
        print(f"Jarvis's address 127.0.0.1:{a.port} is already taken by "
              f"{_port_holder(a.port) or 'another program'}. Fix: {JARVIS_PORT_HINT}",
              file=sys.stderr)
        return EXIT_BLOCKED
    url = f"http://127.0.0.1:{a.port}/?k={key}"
    if os.environ.get("CODESPACE_NAME"):      # GitHub Codespaces: the private forwarded port
        url = (f"https://{os.environ['CODESPACE_NAME']}-{a.port}."
               f"{os.environ.get('GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN', 'app.github.dev')}"
               f"/?k={key}")
    mode = f"model {jv.model_summary()}" if jv.provider else "plain mode (no model connected)"
    if service:                                # never write the key into the system log
        print(f"Jarvis is up ({mode}) on 127.0.0.1:{a.port}; `bau jarvis url` shows the "
              "address.", file=sys.stderr)
    else:
        print(f"Jarvis is up ({mode}). Open: {url}\nCtrl+C to stop.", file=sys.stderr)
    if not a.no_browser and not service:
        _open_browser(url)
    from . import fan_chat  # fans' messages answered every few minutes
    threading.Thread(target=fan_chat.watch, args=(jv.home,), daemon=True).start()
    from . import session_watch  # the recorder's folder: sessions noticed as they start/end
    threading.Thread(target=session_watch.watch, args=(jv.home,), daemon=True).start()
    from . import tablet  # BAU Watch through the USB cable when the tablet is plugged in
    threading.Thread(target=tablet.watch, args=(jv.home,), daemon=True).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return EXIT_OK


def _open_hq_jarvis(key_file: Path, port: int, no_browser: bool) -> int:
    """Headquarters on: Jarvis already runs for good (bau-jarvis.service) on this port, so
    open him instead of starting a second one that would take his port."""
    from .ui.jarvis_server import service_key
    state = _sh("systemctl", "is-active", "bau-jarvis.service", check=False).stdout.strip()
    if state != "active":
        print(f"Jarvis runs for good on this computer (headquarters on), but he is {state or 'off'}"
              ".\nStart him: sudo systemctl restart bau-jarvis.service", file=sys.stderr)
        return EXIT_ERROR
    url = f"http://127.0.0.1:{port}/?k={service_key(key_file)}"
    print(f"Jarvis runs for good on this computer. Open: {url}", file=sys.stderr)
    if not no_browser:
        _open_browser(url)
    return EXIT_OK


def _jarvis_terminal(jv) -> int:
    def show(r) -> None:
        print(f"\nJarvis: {r.text}\n")
        for p in r.pending:
            print("-" * 60 + f"\n{p['summary']}\n" + "-" * 60)
            choices = {}
            for f in (p.get("form") or {}).get("fields", []):
                for i, (_, label) in enumerate(f["options"], 1):
                    print(f"  {i}. {label}")
                while (n := input(f"{f['label']} (number, no default): ").strip()) not in [
                        str(i) for i in range(1, len(f["options"]) + 1)]:
                    pass
                choices[f["name"]] = f["options"][int(n) - 1][0]
            notes = (p.get("form") or {}).get("notes")
            if notes:
                print(notes.get(choices.get("promotes"), notes["default"]))
            if p.get("preview"):
                print(f"Preview the video first: {jv.pending[p['id']].preview}")
            yes = input("Confirm? [y/N] ").strip().lower() == "y"
            out = jv.confirm(p["id"], yes, jv.owner, choices)
            print("Done." if out.get("done") else
                  "Not done." if not yes else f"That didn't go through: {out.get('result')}")
    show(jv.briefing())
    while True:
        try:
            text = input("you> ")
        except (EOFError, KeyboardInterrupt):
            print()
            return EXIT_OK
        if text.strip().lower() in ("exit", "quit", "bye"):
            return EXIT_OK
        show(jv.ask(text))


def cmd_ui(a):
    from .ui.server import serve
    srv = serve(a.port)
    print(f"Mission Control on http://127.0.0.1:{a.port}/ (read-only; Ctrl+C to stop)",
          file=sys.stderr)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return EXIT_OK


def cmd_gateway(a):
    from .runtime import build_gateway
    _out(build_gateway().catalog())
    return EXIT_OK


def _resume_agent_job(job) -> bool | None:
    """Governor executor: re-run an interrupted agent job through the gateway."""
    from . import agents
    from .jobs import JobStore
    from .registry import CapabilityRegistry
    from .runtime import TOOL_SPECS, build_gateway, provider_for
    rec = CapabilityRegistry().data["agent"].get(job.agent)
    if rec is None or rec.get("status") not in ("APPROVED", "ACTIVE"):
        return None
    provider, model = provider_for(job.model or rec["model"])
    spec = agents.AgentSpec.from_registry(rec, model, TOOL_SPECS)
    res = agents.run(spec, job.objective, provider, build_gateway(), JobStore(),
                     mission_id=job.mission_id, job=job)
    return res.status == "COMPLETED"


def cmd_governor(a):
    from .governor import Governor, hold_reason
    if a.gov_cmd == "tick":
        reviewer = None
        g = Governor()
        if g.cfg.get("reviewer_model"):
            from .runtime import provider_for
            try:
                reviewer, rec = provider_for(g.cfg["reviewer_model"])
                if rec.get("lane") == "content_only" or rec.get("trust_level") == "ABLITERATED":
                    reviewer = None
                    raise PermissionError("a content-lane / abliterated model cannot be "
                                          "the Governor's validator")
            except (KeyError, PermissionError) as e:
                print(f"validator model unavailable: {e}", file=sys.stderr)
        g.reviewer = reviewer
        rep = g.tick(executor=None if a.no_resume else _resume_agent_job)
        _out(rep)
        return EXIT_BLOCKED if rep["hold"] else EXIT_OK
    g = Governor()
    if a.gov_cmd == "status":
        _out({"hold": hold_reason(),
              "open_findings": g.open_findings(), "config": g.cfg})
    elif a.gov_cmd == "digest":
        _out(g.digest(a.hours))
    elif a.gov_cmd == "hold":
        g.hold(a.reason, by=f"human:{getpass.getuser()}")
        _out({"hold": a.reason})
    elif a.gov_cmd == "release":
        g.release(_human())
        _out({"hold": None})
    elif a.gov_cmd == "close":
        g.close(a.finding_id, _human(), a.note or "")
        _out({"closed": a.finding_id})
    return EXIT_OK


def cmd_brain(a):
    from .brain import Brain
    b = Brain()
    if a.brain_cmd == "say":
        edges = b.say(a.sentence)
        AuditLog().append("brain.edges_added", f"human:{getpass.getuser()}",
                          {"count": len(edges)})
        _out([{"source": s_, "verb": v, "target": t} for s_, v, t in edges])
    elif a.brain_cmd == "note":
        n = b.upsert(a.title, a.type, data_class=a.data_class, body=a.body)
        _out({"note": str(b.path(n.id)), "type": n.type, "data_class": n.data_class})
    elif a.brain_cmd == "import":
        _out(b.import_system())
    elif a.brain_cmd == "lint":
        issues = b.lint()
        _out(issues)
        return EXIT_REVIEW if issues else EXIT_OK
    elif a.brain_cmd == "workflows":
        _out(b.workflows())
    elif a.brain_cmd == "context":
        ctx = b.context(a.query, hops=a.hops)
        print(ctx["markdown"] or "(nothing related yet)")
        if ctx["withheld_by_data_class"]:
            print(f"\n[{ctx['withheld_by_data_class']} note(s) withheld: data class not "
                  "safe to send to a model]", file=sys.stderr)
    elif a.brain_cmd == "graph":
        if a.out:
            _out({"written": str(b.export(Path(a.out)))})
        else:
            _out(b.graph())
    return EXIT_OK


def _previewer():
    import shutil
    import subprocess
    opener = shutil.which("xdg-open")
    return (lambda v: subprocess.Popen([opener, str(v)])) if opener and \
        os.environ.get("DISPLAY") else None


def cmd_publish(a):
    from .publishing import ADAPTERS, Hub
    hub = Hub()
    if a.pub_cmd == "platforms":
        _out([{"platform": k, "label": v.label} for k, v in ADAPTERS.items()])
    elif a.pub_cmd == "queue":
        _out(hub.pending())
    elif a.pub_cmd == "add":
        desc = Path(a.description_file).read_text() if a.description_file else a.description
        out = hub.queue(Path(a.video), [p.strip() for p in a.to.split(",") if p.strip()],
                        f"human:{getpass.getuser()}", title=a.title, description=desc or "",
                        is_aigc=False if a.not_ai else None, engine=_engine())
        _out(out)
        return EXIT_OK if all(r.get("ok", True) for r in out) else EXIT_BLOCKED
    return EXIT_OK


def cmd_tiktok(a):
    from . import tiktok
    q = tiktok.TikTokQueue()
    if a.tt_cmd == "login":
        _human()
        client = tiktok.TikTokClient()
        tiktok.login(client, port=a.port)
        info = client.creator_info()
        AuditLog().append("tiktok.connected", _human(), {})
        _out({"connected": info.get("creator_nickname"),
              "privacy_options": info.get("privacy_level_options")})
    elif a.tt_cmd == "logout":
        tiktok.TokenStore().clear()
        _out({"connected": None})
    elif a.tt_cmd == "add":
        item = q.add(Path(a.video), a.caption, f"human:{getpass.getuser()}",
                     is_aigc=False if a.not_ai else None, engine=_engine())
        _out(asdict(item))
        return EXIT_OK if item.checks["ok"] else EXIT_BLOCKED
    elif a.tt_cmd == "queue":
        _out([{"item_id": i.item_id, "video": i.video, "status": i.status,
               "ok": i.checks.get("ok"), "problems": i.checks.get("problems")}
              for i in (q.items() if a.all else q.pending())])
    elif a.tt_cmd == "review":
        done = tiktok.review(q, tiktok.TikTokClient(), _human(), draft=a.draft,
                             preview=_previewer())
        _out([{"item_id": i.item_id, "status": i.status, "result": i.result} for i in done])
    elif a.tt_cmd == "status":
        client = tiktok.TikTokClient()
        out = []
        for i in q.items():
            if i.publish_id and i.result.get("status") not in ("PUBLISH_COMPLETE", "FAILED"):
                st = client.status(i.publish_id)
                i.result = {k: st.get(k) for k in ("status", "fail_reason",
                                                   "publicaly_available_post_id")}
                if st.get("status") == "FAILED":
                    i.status = "FAILED"
                q.save(i)
            out.append({"item_id": i.item_id, "status": i.status, "tiktok": i.result})
        _out(out)
    return EXIT_OK


def cmd_fanvue(a):
    from . import fanvue
    if a.fv_cmd == "login":
        from . import integrations as ig
        who = _human()
        rec = ig.Recorder("fanvue", via="terminal")
        if not a.no_check:            # everything checkable before the browser opens
            pre = ig.preflight("fanvue", port=a.port)
            rec.stage("preflight", pre["ready"], checks=pre["checks"], next=pre["next"])
            if not pre["ready"]:
                print(ig.report("fanvue", pre=pre), file=sys.stderr)
                print(f"\nNot opening Fanvue yet. Do this first: {pre['next']}",
                      file=sys.stderr)
                return EXIT_BLOCKED
        client = fanvue.FanvueClient()
        try:
            fanvue.login(client, port=a.port, rec=rec, open_browser=lambda u: (
                print(f"Opening Fanvue to connect. If nothing opens, open this link:\n{u}"),
                _open_browser(u)))
        except (fanvue.FanvueError, OSError) as e:
            print(f"Fanvue is NOT connected: {e}\nFull report: bau connect report fanvue",
                  file=sys.stderr)
            return EXIT_BLOCKED
        try:
            me = client.me()          # proves the saved login really works
        except (fanvue.FanvueError, OSError) as e:
            ig.record_api_check("fanvue", None, False, error=str(e),
                                http_status=ig.http_status_of(e), rec=rec)
            print(f"Signed in, but Fanvue's API refused it: {e}\n"
                  "Full report: bau connect report fanvue", file=sys.stderr)
            return EXIT_BLOCKED
        tok = client.tokens.load() or {}
        ig.save_known_good("fanvue", None, ig.redirect_for("fanvue", a.port), a.port,
                           tok.get("scope", ""), me.get("handle"), "terminal")
        ig.record_api_check("fanvue", None, True, account=me.get("handle"), rec=rec)
        AuditLog().append("fanvue.connected", who, {})
        _out({"connected": me.get("handle"), "creator": me.get("isCreator"),
              "ai_creator": me.get("isAiCreator"), "saved_in": str(client.tokens.path)})
    elif a.fv_cmd == "logout":
        fanvue.TokenStore().clear()
        _out({"connected": None})
    elif a.fv_cmd == "status":
        st = fanvue.status(check=a.check)
        if a.check and st.get("sign_in") == "present":
            from . import integrations as ig
            ig.record_api_check("fanvue", None, "account" in st, account=st.get("account"),
                                error=st.get("check_failed", ""),
                                http_status=ig.http_status_of(
                                    Exception(st.get("check_failed", ""))))
        _out(st)
        return EXIT_OK if st["connected"] else EXIT_BLOCKED
    elif a.fv_cmd == "add":
        try:
            item = fanvue.Queue().add(a.picture, a.caption, a.level, _human())
        except ValueError as e:
            print(e, file=sys.stderr)
            return EXIT_BLOCKED
        _out(item)
    elif a.fv_cmd == "queue":
        q = fanvue.Queue()
        _out(q.items() if a.all else q.pending())
    elif a.fv_cmd == "autopost":
        try:
            _out(fanvue.set_autopost(bau_home(), a.state == "on", _human(), a.audience or "",
                                     a.per_day or 0))
        except (ValueError, PermissionError) as e:
            print(e, file=sys.stderr)
            return EXIT_BLOCKED
    elif a.fv_cmd == "sync":
        _out(fanvue.sync_earnings(bau_home(), fanvue.FanvueClient(), days=a.days))
    elif a.fv_cmd == "chat":
        return _fanvue_chat(a)
    elif a.fv_cmd == "links":
        return _fanvue_links(a)
    elif a.fv_cmd == "welcome":
        return _fanvue_welcome(a)
    return EXIT_OK


def _fanvue_chat(a):
    from . import fan_chat, fanvue
    home, c = bau_home(), a.ch_cmd or "list"
    try:
        if c == "run":
            _out(fan_chat.tick(home))
        elif c == "auto":
            _out(fan_chat.set_auto(home, a.state == "on", _human()))
        elif c == "list":
            rows = fan_chat.drafts(home, None if a.all else "DRAFT")
            _out(rows if a.all else rows + fan_chat.drafts(home, "HELD"))
        elif c == "send":
            _out(fan_chat.send(home, a.draft, fanvue.FanvueClient(home), _human()))
        elif c == "drop":
            _out(fan_chat.drop(home, a.draft, _human()))
    except (fan_chat.ChatError, fanvue.FanvueError, PermissionError, ValueError) as e:
        print(e, file=sys.stderr)
        return EXIT_BLOCKED
    return EXIT_OK


def _fanvue_links(a):
    """Tracking links: which platform brings fans and money (Fanvue counts it)."""
    from . import fanvue
    client = fanvue.FanvueClient()
    try:
        if a.add:
            handle = client.me().get("handle", "")
            row = client.add_tracking_link(a.add, a.platform)
            row["share"] = f"https://www.fanvue.com/{handle}/{row.get('linkUrl', '')}"
            AuditLog().append("fanvue.tracking_link", _human(), {"name": a.add,
                                                                 "platform": a.platform})
            _out(row)
        else:
            _out([{"name": r.get("name"), "platform": r.get("externalSocialPlatform"),
                   "link": r.get("linkUrl"), "clicks": r.get("clicks"),
                   "new_subscribers": (r.get("engagement") or {}).get("acquiredSubscribers"),
                   "earned_gross_cents": (r.get("earnings") or {}).get("totalGross")}
                  for r in client.tracking_links()])
    except fanvue.FanvueError as e:
        print(e, file=sys.stderr)
        return EXIT_BLOCKED
    return EXIT_OK


def _fanvue_welcome(a):
    """The welcome message new followers and subscribers get: shown, and set only on your y."""
    from . import fan_chat, fanvue
    client = fanvue.FanvueClient()
    try:
        if not a.text:
            _out(client.automated_messages())
            return EXIT_OK
        text = a.text.strip()
        if bad := fan_chat.problems("", text):
            print("; ".join(bad), file=sys.stderr)
            return EXIT_BLOCKED
        print(f"New {a.trigger.replace('_', ' ')}s will get:\n\n{text}\n")
        if input("Set it on Fanvue? [y/N] ").strip().lower() != "y":
            print("Nothing changed.")
            return EXIT_OK
        _out(client.set_automated_message(a.trigger, text))
        AuditLog().append("fanvue.welcome", _human(), {"trigger": a.trigger})
    except fanvue.FanvueError as e:
        print(e, file=sys.stderr)
        return EXIT_BLOCKED
    return EXIT_OK


def cmd_connect(a):
    from . import integrations as ig
    if a.cn_cmd == "status":
        _out([ig.state(p) for p in ig.REGISTRY])
        return EXIT_OK
    if a.provider not in ig.REGISTRY:
        print(f"no connection doctor for {a.provider!r}; known: {', '.join(ig.REGISTRY)}",
              file=sys.stderr)
        return EXIT_BLOCKED
    if a.cn_cmd == "doctor":
        pre = ig.preflight(a.provider, port=a.port, probe=not a.no_probe)
        print(ig.report(a.provider, pre=pre))
        return EXIT_OK if pre["ready"] else EXIT_BLOCKED
    print(ig.report(a.provider))
    return EXIT_OK


# ------------------------------------------------------------------ parser

def register(sub: argparse._SubParsersAction) -> None:
    s = sub.add_parser("models", help="model registry, routing, health")
    ms = s.add_subparsers(dest="models_cmd", required=True)
    ms.add_parser("list")
    ms.add_parser("health")
    x = ms.add_parser("bench", help="measure a model on this machine (required before a "
                      "local model can be approved)")
    x.add_argument("model")
    x = ms.add_parser("lab", help="the full test on this machine: known-answer questions, "
                      "tool calls, JSON, long prompts, speed and memory (docs/MODEL-LAB.md)")
    x.add_argument("model")
    x.add_argument("--run-code", action="store_true",
                   help="also run the model's two small code fixes, in a locked-down Python")
    x.add_argument("--no-long", action="store_true", help="skip the long-prompt part")
    x.add_argument("--repeat", type=int, default=1,
                   help="run it this many times: middle value, range and failed runs")
    x.add_argument("--tag", help="name this setup (e.g. cuda): stored as MODEL@TAG for "
                   "bau models compare")
    x.add_argument("--full", action="store_true", help="show every answer")
    x = ms.add_parser("use", help="sudo: the model server runs this downloaded model "
                      "(to test it); never approves it or makes it the boss")
    x.add_argument("model")
    x = ms.add_parser("tune", help="sudo: speed settings for the model server: how far an "
                      "MTP model guesses ahead, the KV cache's format (docs/GPU.md)")
    x.add_argument("--draft", help="words an MTP model guesses ahead (1-16), or off")
    x.add_argument("--kv", help="KV cache format: f16 (llama.cpp's default), q8_0 (half the "
                   "memory)")
    x.add_argument("--parallel", help="conversations sharing the server's window (1-4); 1 "
                   "gives one conversation all of it (docs/GPU.md)")
    x.add_argument("--reset", action="store_true", help="forget earlier settings first")
    x = ms.add_parser("compare", help="two models' latest lab results side by side "
                      "(e.g. a compressed file against a bigger one)")
    x.add_argument("baseline")
    x.add_argument("candidate")
    x = ms.add_parser("fetch", help="download a registered model file, verified against "
                      "its pinned SHA-256 (resumes if interrupted)")
    x.add_argument("model")
    x.add_argument("--dir", help="where to save it (default BAU_HOME/models)")
    x = ms.add_parser("route")
    x.add_argument("kind")
    x.add_argument("--data", action="append")
    x.add_argument("--tools", action="store_true")
    x.add_argument("--offline", action="store_true")
    x.add_argument("--prefer", default="balanced",
                   choices=["balanced", "quality", "cost", "private"])
    x.add_argument("--min-quality", type=float, default=0.0)
    s.set_defaults(fn=cmd_models)

    s = sub.add_parser("set-status", help="human: change a registry record's status")
    s.add_argument("kind", choices=["model", "agent", "mcp", "repository", "provider"])
    s.add_argument("key")
    s.add_argument("status")
    s.set_defaults(fn=cmd_registry_status)

    s = sub.add_parser("agent", help="run an approved agent through the gateway")
    s.add_argument("agent")
    s.add_argument("objective")
    s.add_argument("--model")
    s.add_argument("--mission")
    s.set_defaults(fn=cmd_agent)

    s = sub.add_parser("mission", help="Jarvis missions")
    js = s.add_subparsers(dest="mission_cmd", required=True)
    js.add_parser("types")
    js.add_parser("list")
    x = js.add_parser("plan")
    x.add_argument("type")
    x.add_argument("objective")
    x.add_argument("--facts", help="JSON/YAML: {gate_domain: facts}")
    x.add_argument("--blast", help="JSON/YAML blast-radius factors")
    x = js.add_parser("show")
    x.add_argument("mission_id")
    x = js.add_parser("run", help="you: run a READY mission (its agent does it; checked "
                                  "against what its tools found)")
    x.add_argument("mission_id")
    x = js.add_parser("cancel", help="you: stop a mission; a running agent stops at its next "
                                     "step")
    x.add_argument("mission_id")
    x = js.add_parser("approve")
    x.add_argument("mission_id")
    x.add_argument("--approval", required=True)
    js.add_parser("portfolio", help="every mission at once: priority, budget left, its real "
                                    "money from the ledger, goal met or not")
    x = js.add_parser("set", help="you: a mission's priority, budget and goal")
    x.add_argument("mission_id")
    x.add_argument("--priority", type=int, help="higher comes first")
    x.add_argument("--budget", type=float, help="dollars it may spend in all (0: free only)")
    x.add_argument("--goal-profit", type=float, help="success: at least this profit, in USD")
    x.add_argument("--goal-revenue", type=float,
                   help="success: at least this money received, in USD")
    x.add_argument("--by", help="the goal's date, YYYY-MM-DD")
    x.add_argument("--factory", help="the factory this mission belongs to")
    s.set_defaults(fn=cmd_mission)

    s = sub.add_parser("legal-queue", help="legal review queue (spec §120)")
    ls = s.add_subparsers(dest="lq_cmd", required=True)
    x = ls.add_parser("list")
    x.add_argument("--all", action="store_true")
    x = ls.add_parser("open")
    x.add_argument("trigger")
    x.add_argument("subject")
    x.add_argument("detail")
    x = ls.add_parser("resolve")
    x.add_argument("item_id")
    x.add_argument("resolution")
    s.set_defaults(fn=cmd_legal)

    s = sub.add_parser("memory", help="MAYA Memory Lane")
    mm = s.add_subparsers(dest="mem_cmd", required=True)
    x = mm.add_parser("add")
    x.add_argument("kind")
    x.add_argument("title")
    x.add_argument("body")
    x.add_argument("--tag", action="append")
    x.add_argument("--status", default="CURRENT")
    x.add_argument("--resume-phrase")
    x = mm.add_parser("search")
    x.add_argument("query")
    x.add_argument("-k", type=int, default=5)
    x = mm.add_parser("recent")
    x.add_argument("-n", type=int, default=10)
    x = mm.add_parser("resume")
    x.add_argument("phrase")
    x = mm.add_parser("answer")
    x.add_argument("question")
    x.add_argument("--model")
    mm.add_parser("verify")
    x = mm.add_parser("export")
    x.add_argument("out")
    s.set_defaults(fn=cmd_memory)

    s = sub.add_parser("genesis", help="Project Genesis: import and analyse AI history")
    gs = s.add_subparsers(dest="gen_cmd", required=True)
    x = gs.add_parser("import")
    x.add_argument("path", help="ChatGPT/Claude conversations.json or a folder of .md")
    x = gs.add_parser("extract")
    x.add_argument("--to-memory", action="store_true")
    s.set_defaults(fn=cmd_genesis)

    s = sub.add_parser("media", help="music analysis and beat-synced edit lists")
    md = s.add_subparsers(dest="media_cmd", required=True)
    x = md.add_parser("analyze")
    x.add_argument("file")
    x = md.add_parser("edl")
    x.add_argument("file")
    x.add_argument("--scene", action="append", required=True)
    x.add_argument("--beats-per-cut", type=int, default=4)
    s.set_defaults(fn=cmd_media)

    s = sub.add_parser("spatial", help="God's Eye public geodata")
    sp = s.add_subparsers(dest="sp_cmd", required=True)
    x = sp.add_parser("earthquakes")
    x.add_argument("--purpose", required=True)
    x.add_argument("--window", default="all_day")
    x.add_argument("--out")
    x = sp.add_parser("satellites")
    x.add_argument("--purpose", required=True)
    x.add_argument("--group", default="stations")
    x.add_argument("--out")
    x = sp.add_parser("aircraft")
    x.add_argument("--purpose", required=True)
    x.add_argument("--bbox", type=float, nargs=4, required=True,
                   metavar=("LAMIN", "LOMIN", "LAMAX", "LOMAX"))
    x.add_argument("--out")
    from .spatial import WIDE_REGIONS
    regions = list(WIDE_REGIONS)
    x = sp.add_parser("fires", help="NASA FIRMS active fire detections (no key for world)")
    x.add_argument("--purpose", required=True)
    x.add_argument("--region", choices=["world", *regions], default="world")
    x.add_argument("--out")
    x = sp.add_parser("weather", help="current conditions over a wide region")
    x.add_argument("--purpose", required=True)
    x.add_argument("--region", choices=regions, default="europe")
    x.add_argument("--out")
    x = sp.add_parser("space-weather", help="NOAA planetary K-index")
    x.add_argument("--purpose", required=True)
    x.add_argument("--out")
    x = sp.add_parser("traffic", help="TomTom traffic incidents (needs TOMTOM_API_KEY)")
    x.add_argument("--purpose", required=True)
    x.add_argument("--region", choices=regions, default="europe")
    x.add_argument("--out")
    x = sp.add_parser("ships", help="AISStream live vessels (needs AISSTREAM_API_KEY)")
    x.add_argument("--purpose", required=True)
    x.add_argument("--region", choices=regions, default="europe")
    x.add_argument("--seconds", type=float, default=8.0)
    x.add_argument("--out")
    s.set_defaults(fn=cmd_spatial)

    s = sub.add_parser("ws", help="ICM workspaces: folder pipelines one agent walks, "
                       "the owner checks each stage")
    w = s.add_subparsers(dest="ws_cmd", required=True)
    w.add_parser("templates", help="workspaces BAU ships")
    x = w.add_parser("create", help="make a workspace from a template (once)")
    x.add_argument("template")
    x.add_argument("--name", help="folder name (default: the template's)")
    x = w.add_parser("episode", help="start a new run (an episode) from the template")
    x.add_argument("name")
    x.add_argument("idea")
    x = w.add_parser("status", help="every stage: checked, drafted, ready, waiting")
    x.add_argument("name")
    x.add_argument("episode", nargs="?")
    x = w.add_parser("brains", help="which model is each brain (small, strong, content)")
    x.add_argument("--small", help="you: the free local model for routine steps")
    x.add_argument("--strong", help="you: the model for steps that need judgement")
    x.add_argument("--content", help="you: a content-lane model (text only, never minors)")
    x = w.add_parser("run", help="draft the next stage with the brain its folder names")
    x.add_argument("name")
    x.add_argument("episode")
    x.add_argument("--brain", choices=["small", "strong"],
                   help="redo with another brain (content comes only from the stage folder)")
    x = w.add_parser("check", help="owner: I read (and edited) this stage's output")
    x.add_argument("name")
    x.add_argument("episode")
    x.add_argument("stage", help="stage number or name, e.g. 02")
    s.set_defaults(fn=cmd_ws)

    s = sub.add_parser("scout", help="Repo Scout: find, evaluate and rank open-source "
                       "projects for a capability (never installs or runs them)")
    w = s.add_subparsers(dest="scout_cmd", required=True)
    x = w.add_parser("find", help="search for a capability, record and rank candidates")
    x.add_argument("request", help='e.g. "simulate customers to test a business idea"')
    x.add_argument("--max-queries", type=int, default=6)
    x.add_argument("--per-query", type=int, default=10)
    x.add_argument("--readmes", type=int, default=5, help="READMEs read for the leaders")
    x.add_argument("--top", type=int, default=8)
    x = w.add_parser("list", help="every candidate so far, best first")
    x.add_argument("--top", type=int, default=20)
    x = w.add_parser("show", help="everything recorded about one candidate")
    x.add_argument("repo", help="OWNER/NAME")
    x = w.add_parser("inspect", help="download one into quarantine and scan it statically")
    x.add_argument("repo", help="OWNER/NAME")
    x = w.add_parser("watch", help="the weekly open-source watch across the tracked "
                     "categories (searches and records; installs nothing)")
    x.add_argument("--category", help="only this category (see data/scout_watch.yaml)")
    x.add_argument("--searches", type=int, help="searches per category (default in the file)")
    x = w.add_parser("shortlist", help="what the watch found: test next, watch, already "
                     "have, ignore - with the reasons")
    x.add_argument("--top", type=int, default=10)
    x.add_argument("--json", action="store_true")
    from .scout.query import MODES
    x = w.add_parser("search", help="one GitHub search in one mode (repositories, code, "
                     "issues, pulls, commits, topics, workflows); the query is checked first")
    x.add_argument("mode", choices=list(MODES))
    x.add_argument("query", help='words and qualifiers, e.g. "retry backoff language:python"')
    x.add_argument("--per-page", type=int, default=10)
    x.add_argument("--page", type=int, default=1)
    x = w.add_parser("blueprint", help="read one project from GitHub at its current commit: "
                     "layout, dependencies, CI, verification class (downloads nothing)")
    x.add_argument("repo", help="OWNER/NAME")
    x = w.add_parser("blueprints", help="the saved blueprints (research memory)")
    x.add_argument("--word", help="only those whose name, topics, kind or dependencies "
                   "contain this")
    x.add_argument("--recheck", action="store_true",
                   help="ask GitHub whether each project moved since it was read")
    x = w.add_parser("report", help="a plain-words report of a run (latest by default)")
    x.add_argument("--run")
    x.add_argument("--top", type=int, default=10)
    x.add_argument("--out", help="write the Markdown to this file")
    s.set_defaults(fn=cmd_scout)

    s = sub.add_parser("session", help="a recorded creator session into vertical clips and "
                       "a highlight reel (docs/SESSIONS.md)")
    w = s.add_subparsers(dest="session_cmd", required=True)
    x = w.add_parser("add", help="you: copy one recording into a new job")
    x.add_argument("file")
    x.add_argument("--creator", required=True, help="whose session it is")
    x.add_argument("--consent", action="store_true",
                   help="everyone in the recording agreed to it being clipped")
    x.add_argument("--ai-made", action="store_true",
                   help="the creator or footage is AI-generated: every clip gets the AI label")
    x.add_argument("--started-at", help="when the session started (ISO time), if known")
    x.add_argument("--seconds", type=int, default=30, help="length of each clip (5-180)")
    x.add_argument("--count", type=int, default=3, help="how many clips (1-20)")
    x = w.add_parser("run", help="do the job's remaining steps (carries on after a failure)")
    x.add_argument("job_id")
    x = w.add_parser("show", help="one job's whole record")
    x.add_argument("job_id")
    x = w.add_parser("queue", help="you: send a reviewed job's clips to the publishing queues "
                     "(each platform's card posts, on your Accept)")
    x.add_argument("job_id")
    x.add_argument("--platform", action="append", required=True,
                   choices=["youtube", "tiktok"], help="repeat for several")
    x.add_argument("--title", required=True)
    x.add_argument("--description", help="default: what is said in each clip")
    w.add_parser("list", help="every job, newest first")
    x = w.add_parser("results", help="views of posted session clips (YouTube), read now if "
                     "due; the autopilot reads them every 6 hours")
    x.add_argument("--now", action="store_true", help="read again even if read recently")
    x = w.add_parser("brand", help="you: a creator's branding on her clips (handle, logo, "
                     "caption colour)")
    x.add_argument("creator")
    x.add_argument("--handle", help="shown in the corner, e.g. @liv")
    x.add_argument("--logo", help="a .png or .webp picture, bottom right")
    x.add_argument("--color", help="caption outline colour, #RRGGBB")
    x = w.add_parser("watch", help="notice sessions on their own: watch your recorder's folder "
                     "(a new file = live, stops growing = ended, then a job)")
    ww = x.add_subparsers(dest="watch_cmd", required=True)
    y = ww.add_parser("add", help="you: watch one folder for one creator")
    y.add_argument("folder")
    y.add_argument("--creator", required=True)
    y.add_argument("--consent", action="store_true",
                   help="everyone recorded into this folder for this creator agreed to being "
                        "clipped")
    y.add_argument("--ai-made", action="store_true",
                   help="the creator is AI-generated: every clip gets the AI label")
    y.add_argument("--seconds", type=int, default=30)
    y.add_argument("--count", type=int, default=3)
    y.add_argument("--settle", type=int, default=90,
                   help="seconds without growing before a recording counts as ended")
    y = ww.add_parser("remove", help="you: stop watching a folder")
    y.add_argument("folder_id")
    ww.add_parser("list", help="watched folders, sessions live now, recent ones")
    ww.add_parser("tick", help="one look now (Jarvis looks every 30 seconds while he runs)")
    s.set_defaults(fn=cmd_session)

    s = sub.add_parser("video", help="paid AI video clips (Higgsfield) under your budget")
    w = s.add_subparsers(dest="video_cmd", required=True)
    x = w.add_parser("budget", help="you: set the monthly and per-clip video budget")
    x.add_argument("--monthly", type=float, required=True)
    x.add_argument("--per-clip", type=float, required=True)
    x.add_argument("--max-running", type=int, default=2)
    for name, text in (("quote", "price a clip (nothing is made)"),
                       ("make", "make a clip after showing its price (asks y/N)")):
        x = w.add_parser(name, help=text)
        x.add_argument("prompt")
        x.add_argument("--model", default="kling-3-std",
                       choices=["kling-3-turbo", "kling-3-std", "kling-3-pro"])
        x.add_argument("--duration", type=int, default=5)
        x.add_argument("--aspect", default="16:9", choices=["16:9", "9:16", "1:1"])
        x.add_argument("--sound", default="off", choices=["on", "off"])
    x = w.add_parser("clips", help="check clips in progress, save finished ones")
    x.add_argument("--wait", type=float, default=0, help="seconds to wait per clip")
    x.add_argument("--top", type=int, default=20)
    s.set_defaults(fn=cmd_video)


    s = sub.add_parser("creator", help="fictional adult virtual-model content drafts")
    w = s.add_subparsers(dest="creator_cmd", required=True)
    x = w.add_parser("init", help="copy a starter fictional adult creator profile")
    x.add_argument("--out", help="new YAML profile path (default: where Jarvis looks)")
    x = w.add_parser("check", help="validate age, identity, disclosure, and platform rules")
    x.add_argument("profile")
    x = w.add_parser("draw", help="draw sfw pictures for a batch on this computer")
    x.add_argument("profile")
    x.add_argument("theme")
    x.add_argument("--count", type=int, default=7)
    x = w.add_parser("batch", help="draft a consistent multi-post content batch")
    x.add_argument("profile")
    x.add_argument("theme")
    x.add_argument("--platform", required=True,
                   choices=["instagram", "tiktok", "fanvue"])
    x.add_argument("--count", type=int, default=7)
    x.add_argument("--tier", choices=["sfw", "explicit"], default="sfw",
                   help="explicit: adult platforms only (fanvue), needs explicit_boundaries")
    x.add_argument("--level", type=int, choices=[0, 1, 2, 3],
                   help="paid level: 0 teaser, 1 subscriber, 2 nude, 3 xxx (sets the tier)")
    x.add_argument("--out", help="write Markdown to a file instead of stdout")
    x = w.add_parser("face", help="her locked face: the same woman in every sfw picture")
    f = x.add_subparsers(dest="face_cmd", required=True)
    y = f.add_parser("draw", help="draw candidate faces on this computer")
    y.add_argument("--count", type=int, default=4)
    y.add_argument("--profile", help="profile path (default: the one in BAU_HOME/creators)")
    y = f.add_parser("pick", help="you: lock candidate N as her face")
    y.add_argument("number", type=int)
    y.add_argument("--profile", help="profile path (default: the one in BAU_HOME/creators)")
    y = f.add_parser("dataset", help="draw her in clothed scenes from her face, for her LoRA")
    y.add_argument("--count", type=int, default=20)
    y.add_argument("--profile", help="profile path (default: the one in BAU_HOME/creators)")
    y = f.add_parser("use-lora", help="you: lock her trained LoRA for levels 2 and 3")
    y.add_argument("--profile", help="profile path (default: the one in BAU_HOME/creators)")
    y = f.add_parser("show", help="is her face locked, and what is next")
    y.add_argument("--profile", help="profile path (default: the one in BAU_HOME/creators)")
    x = w.add_parser("prices", help="you: your Fanvue prices in US dollars")
    x.add_argument("profile")
    x.add_argument("--subscription", type=float, required=True, help="a month")
    x.add_argument("--nude", type=float, required=True, help="level 2, each unlock")
    x.add_argument("--xxx", type=float, required=True, help="level 3, each unlock")
    x.add_argument("--clip", type=float, help="a clip (levels 2-3), each unlock")
    s.set_defaults(fn=cmd_creator)

    s = sub.add_parser("toolbox", help="researched open-source tools; ask before guessing")
    w = s.add_subparsers(dest="toolbox_cmd", required=True)
    x = w.add_parser("ask", help="tools for a problem, in plain words")
    x.add_argument("question")
    x.add_argument("--category")
    x.add_argument("--top", type=int, default=5)
    x = w.add_parser("list", help="every tool (optionally one category)")
    x.add_argument("--category")
    x = w.add_parser("check", help="have Repo Scout fetch and safely inspect one tool")
    x.add_argument("name")
    w.add_parser("validate", help="check the catalogue: sources, dates, no claims")
    x = w.add_parser("map", help="Jarvis's abilities by layer: what BAU has, gaps, order")
    x.add_argument("--layer", help="one layer, e.g. web, computer-use, memory")
    s.set_defaults(fn=cmd_toolbox)

    s = sub.add_parser("money", help="is the money machine running: every link from the "
                       "creator to Fanvue earnings, read live, with the fix (docs/MONEY.md)")
    s.set_defaults(fn=cmd_money)

    s = sub.add_parser("ram", help="memory on this computer: what fills it and what to do "
                                   "(docs/RAM.md)")
    w = s.add_subparsers(dest="ram_cmd")
    w.add_parser("guard", help="root: cap each BAU model service so a full memory stops the "
                               "model, never the desktop")
    s.set_defaults(fn=cmd_ram)

    s = sub.add_parser("desk", help="each department's desk: what it does, what you do, where "
                       "its work stands, the next step; read only (docs/DESK.md)")
    s.add_argument("department", nargs="?", default="all",
                   choices=["all", "sales", "services", "affiliate", "clips", "products",
                            "platforms", "floor"])
    s.add_argument("--json", action="store_true", help="the whole answer as JSON")
    s.set_defaults(fn=cmd_desk)

    s = sub.add_parser("world", help="the operations world (docs/WORLD.md)")
    w = s.add_subparsers(dest="world_cmd", required=True)
    x = w.add_parser("portraits", help="paint each AI assistant's portrait with this computer's "
                     "ComfyUI (the desktop)")
    x.add_argument("--look", help="only this one (jarvis, researcher, producer, engineer, "
                   "coordinator, analyst, architect; avatar = Jarvis's photo face on her "
                   "screen, drawn only when asked)")
    x.add_argument("--again", action="store_true", help="paint it again even if it exists")
    x.add_argument("--style", choices=("classic", "neon"), default="classic",
                   help="neon: the neon headquarters, one picture per pose (idle, working, "
                   "waiting, done)")
    x.add_argument("--pose", choices=("idle", "working", "waiting", "done"),
                   help="with --style neon: only this pose")
    s.set_defaults(fn=cmd_world)

    s = sub.add_parser("hq", help="the desktop as headquarters for the laptop station "
                       "(docs/LAPTOP-STATION.md)")
    w = s.add_subparsers(dest="hq_cmd", required=True)
    w.add_parser("on", help="sudo: Jarvis for good, SSH by key from the home network only")
    x = w.add_parser("allow", help="sudo: let a station's key reach Jarvis (and nothing else)")
    x.add_argument("key", help="the line `bau station pair` printed on the laptop")
    w.add_parser("off", help="sudo: close SSH again; nothing comes in")
    x = w.add_parser("status", help="on or off, which stations are allowed")
    x.add_argument("--admin", help="whose login (default: you)")
    s.set_defaults(fn=cmd_hq)

    s = sub.add_parser("remote-desktop", help="your iPhone on the home Wi-Fi sees and uses this "
                       "desktop (docs/REMOTE-DESKTOP.md)")
    w = s.add_subparsers(dest="rd_cmd")
    w.add_parser("on", help="sudo: install xrdp, home network only, TLS, your login only")
    w.add_parser("off", help="sudo: stop it and close its port again")
    w.add_parser("status", help="on or off, and the address to type on the iPhone")
    s.set_defaults(fn=cmd_remote_desktop)

    s = sub.add_parser("accounts", help="her social accounts: Jarvis prepares each, you sign "
                       "up, the passwords live in the secrets env file (docs/ACCOUNTS.md)")
    w = s.add_subparsers(dest="ac_cmd")
    x = w.add_parser("prepare", help="name, handles, bio, link, picture and password for one")
    x.add_argument("platform", choices=["reddit", "x", "instagram", "tiktok"])
    x.add_argument("--email", default="", help="the email you sign up with")
    x = w.add_parser("created", help="you made it: record the handle it got")
    x.add_argument("platform", choices=["reddit", "x", "instagram", "tiktok"])
    x.add_argument("--handle", required=True)
    w.add_parser("list", help="every account and its state (no passwords)")
    x = w.add_parser("password", help="show one password, at this terminal only")
    x.add_argument("platform", choices=["reddit", "x", "instagram", "tiktok"])
    s.set_defaults(fn=cmd_accounts)

    s = sub.add_parser("clips", help="clips for paid clipping campaigns: found, cut and put "
                       "on cards by Jarvis, posted on your Accept (docs/CLIPS.md)")
    w = s.add_subparsers(dest="clips_cmd")
    x = w.add_parser("campaign", help="add a campaign you joined, with its brief's rules")
    x.add_argument("name")
    x.add_argument("--url", required=True, help="the campaign's own link")
    x.add_argument("--source", action="append",
                   help="a channel the brief allows clips from (repeat for more)")
    x.add_argument("--footage", help="or: a folder of the footage the campaign shared, which "
                   "you downloaded")
    x.add_argument("--network", choices=["whop", "contentrewards", "other"], default="other")
    x.add_argument("--platform", action="append",
                   choices=["youtube", "tiktok", "instagram", "x"],
                   help="a platform the campaign accepts (repeat; default youtube)")
    x.add_argument("--min-payout", type=float, default=0.0, help="the campaign's minimum payout")
    x.add_argument("--max-payout", type=float, default=0.0, help="the campaign's cap per video")
    x.add_argument("--caption", required=True, help="the text every clip must carry")
    x.add_argument("--hashtag", action="append", help="a hashtag the brief asks for (repeat)")
    x.add_argument("--rate", type=float, default=0.0, help="dollars per 1,000 views")
    x.add_argument("--overlay", default="", help="the brief's overlay picture, placed in "
                   "BAU_HOME/clips/overlays")
    x.add_argument("--seconds", type=int, default=40, help="clip length (5 to 180)")
    x.add_argument("--per-day", type=int, default=3, help="clips a day for this campaign "
                   "(1 to 100)")
    x.add_argument("--engine", choices=["loudness", "chopify"], default="loudness",
                   help="what cuts the clips: the loudest seconds as they are, or chopify "
                   "(sentence-bounded, face-following, captioned; docs/CLIPS.md)")
    w.add_parser("campaigns", help="the campaigns you added")
    x = w.add_parser("make", help="clip one stream now")
    x.add_argument("campaign")
    x.add_argument("url")
    x.add_argument("--count", type=int, default=1)
    w.add_parser("run", help="what the autopilot does: new streams, cut, on cards")
    w.add_parser("list", help="every clip and its state")
    x = w.add_parser("post-batch", help="you: a campaign's waiting clips to YouTube Shorts at "
                     "once, with the links to submit")
    x.add_argument("campaign")
    x.add_argument("--privacy", required=True, choices=["public", "unlisted", "private"])
    x.add_argument("--made-for-kids", required=True, choices=["yes", "no"])
    x.add_argument("--limit", type=int, default=20)
    x = w.add_parser("export", help="you: a campaign's waiting clips and captions to a folder, "
                     "to post on TikTok, Reels or X yourself")
    x.add_argument("campaign")
    x.add_argument("--to", required=True, help="your folder, e.g. ~/Videos/clips")
    x.add_argument("--limit", type=int, default=50)
    s.set_defaults(fn=cmd_clips)

    s = sub.add_parser("youtube", help="your YouTube channel for clips (docs/CLIPS.md)")
    w = s.add_subparsers(dest="yt_cmd")
    w.add_parser("login", help="sign in once in this computer's browser")
    w.add_parser("status", help="app keys here, connected or not")
    s.set_defaults(fn=cmd_youtube)

    s = sub.add_parser("meta", help="your Facebook Page and its Instagram for reels "
                       "(docs/META.md)")
    w = s.add_subparsers(dest="meta_cmd")
    w.add_parser("login", help="sign in once in this computer's browser")
    x = w.add_parser("page", help="pick the Page reels go to, when the login manages several")
    x.add_argument("page_id")
    w.add_parser("status", help="app keys here, the Page and its Instagram account")
    s.set_defaults(fn=cmd_meta)

    s = sub.add_parser("paypal", help="the business's PayPal: invoices, checkout, refunds, "
                       "payouts, payments into the ledger (docs/PAYPAL.md)")
    w = s.add_subparsers(dest="pp_cmd")
    w.add_parser("status", help="sandbox or live, connected or not (the last check)")
    x = w.add_parser("mode", help="you: sandbox (play money) or live")
    x.add_argument("mode", choices=["sandbox", "live"])
    w.add_parser("check", help="real requests to PayPal: connected only if they answer")
    x = w.add_parser("test", help="sandbox: every method, step by step")
    x.add_argument("--buyer", required=True, help="the sandbox personal account's email")
    x.add_argument("--order", help="the order you approved as the sandbox buyer")
    x = w.add_parser("invoice", help="a draft invoice (--send: email it, you only)")
    x.add_argument("email")
    x.add_argument("--item", action="append", required=True, help="NAME=PRICE, repeatable")
    x.add_argument("--currency", default="USD")
    x.add_argument("--note")
    x.add_argument("--send", action="store_true")
    x = w.add_parser("invoices", help="your invoices")
    x.add_argument("--status", help="e.g. SENT, PAID, UNPAID")
    x = w.add_parser("invoice-show")
    x.add_argument("id")
    x = w.add_parser("invoice-paid", help="you: a payment made outside PayPal")
    x.add_argument("id")
    x.add_argument("amount")
    x.add_argument("--method", default="CASH")
    x.add_argument("--note")
    x = w.add_parser("invoice-cancel", help="you: cancel a sent invoice")
    x.add_argument("id")
    x.add_argument("--note")
    x = w.add_parser("checkout", help="a payment link for one amount")
    x.add_argument("amount")
    x.add_argument("--currency", default="USD")
    x.add_argument("--description")
    x = w.add_parser("order", help="a checkout's status")
    x.add_argument("id")
    x = w.add_parser("capture", help="take an approved checkout's money")
    x.add_argument("id")
    x = w.add_parser("prepare-refund", help="a refund request for you to sign")
    x.add_argument("capture")
    x.add_argument("--amount", help="leave out for a full refund")
    x.add_argument("--note")
    x = w.add_parser("prepare-payout", help="a payout request for you to sign")
    x.add_argument("receiver", help="their PayPal email")
    x.add_argument("amount")
    x.add_argument("--note")
    x.add_argument("--subject")
    x = w.add_parser("send", help="you: send a prepared refund or payout (live: signed)")
    x.add_argument("file")
    x.add_argument("--approval")
    x = w.add_parser("sync", help="settled PayPal payments into the ledger, once each")
    x.add_argument("--days", type=int, default=30)
    s.set_defaults(fn=cmd_paypal)

    s = sub.add_parser("services", help="productized services: your offers' prices, customer "
                       "orders, invoice, research, report (docs/SERVICES.md)")
    w = s.add_subparsers(dest="sv_cmd")
    w.add_parser("list", help="offers, prices and every order's state")
    x = w.add_parser("offer", help="you: set an offer's price")
    x.add_argument("offer")
    x.add_argument("--price", required=True, help="in US dollars, e.g. 149")
    x = w.add_parser("order", help="you: record a customer's order (its invoice waits for "
                     "your Accept)")
    x.add_argument("offer")
    x.add_argument("email", help="the customer's email (PayPal sends the invoice there)")
    x.add_argument("--about", required=True, help="their business and what they want")
    w.add_parser("run", help="what the autopilot does: paid orders to the researcher, "
                 "finished reports to your card")
    s.set_defaults(fn=cmd_services)

    s = sub.add_parser("prospects", help="businesses that could buy a service: you keep "
                       "the list, found -> contacted -> replied -> won or lost "
                       "(docs/SERVICES.md)")
    w = s.add_subparsers(dest="pr_cmd")
    x = w.add_parser("list", help="every prospect and the count by status")
    x.add_argument("--status", choices=("found", "contacted", "replied", "won", "lost"))
    x = w.add_parser("add", help="you: one business, its public page, the offer and why")
    x.add_argument("name")
    x.add_argument("--url", required=True, help="the public https page that shows the problem")
    x.add_argument("--offer", required=True, help="an offer from bau services list")
    x.add_argument("--problem", required=True, help="what the page shows the offer would fix")
    x = w.add_parser("set", help="you: move a prospect on (contacted, replied, won, lost)")
    x.add_argument("id")
    x.add_argument("status", choices=("found", "contacted", "replied", "won", "lost"))
    x.add_argument("--note", help="what happened, in a few words (no addresses)")
    x = w.add_parser("import", help="you: bring in the PROSPECT lines of the researcher's "
                     "newest finished report (or one task's) after you read it")
    x.add_argument("task", nargs="?", help="a workstation task id (default: the newest)")
    s.set_defaults(fn=cmd_prospects)

    s = sub.add_parser("hunt", help="the prospect hunt: code searches, reads each business's "
                       "own site, scores it; you keep, drop and send (docs/HUNT.md)")
    w = s.add_subparsers(dest="hunt_cmd")
    w.add_parser("today", help="what to judge, send and follow up today")
    x = w.add_parser("setup", help="you: the cities and trades to hunt, autopilot on or off")
    x.add_argument("--city", action="append", help="a city, like \"Austin, TX\" (repeat)")
    x.add_argument("--trade", action="append", help="a trade from the list (repeat)")
    x.add_argument("--auto", choices=("on", "off"), help="hunt every 6 hours by itself")
    x = w.add_parser("run", help="one hunt now: one trade in one city")
    x.add_argument("--city")
    x.add_argument("--trade")
    x.add_argument("--max", type=int, default=8, help="business sites to read (default 8)")
    w.add_parser("list", help="new candidates, best first, with the proof and the score")
    x = w.add_parser("keep", help="you: put a candidate on the prospect list")
    x.add_argument("id")
    x.add_argument("--offer", help="another offer than the one the signs point at")
    x = w.add_parser("drop", help="you: not this one, and why")
    x.add_argument("id")
    x.add_argument("--why", required=True)
    x = w.add_parser("pitch", help="you: the first message for a kept prospect")
    x.add_argument("id", help="a prospect id (pr_...)")
    x.add_argument("--ai", action="store_true",
                   help="let the boss model write it; used only if it passes every check")
    w.add_parser("learn", help="what wins so far: by trade, offer and sign")
    s.set_defaults(fn=cmd_hunt)

    s = sub.add_parser("gumroad", help="digital products on your Gumroad: you add a finished "
                       "file and its price, Accept in Jarvis lists it, sales go into the ledger "
                       "(docs/GUMROAD.md)")
    w = s.add_subparsers(dest="gr_cmd")
    w.add_parser("status", help="connected or not, and how many products are listed")
    w.add_parser("products", help="every product you added and where it is")
    x = w.add_parser("add", help="you: a finished document, its name, price and description")
    x.add_argument("name")
    x.add_argument("--file", required=True, help="the document buyers download (pdf, docx, "
                   "xlsx, pptx, csv, txt, md, epub, zip)")
    x.add_argument("--price", required=True, help="your price in US dollars, e.g. 19")
    x.add_argument("--description", required=True, help="what the buyer gets, plainly")
    w.add_parser("check", help="ask Gumroad for real: your account and your sales")
    w.add_parser("sync", help="put new sales and refunds into the ledger now")
    s.set_defaults(fn=cmd_gumroad)

    s = sub.add_parser("gigs", help="paid gigs for AI agents, read only: what BAU's agents "
                       "could do (docs/GIGS.md)")
    w = s.add_subparsers(dest="gg_cmd")
    w.add_parser("list", help="the last read (at most an hour old)")
    w.add_parser("scan", help="read the index now")
    x = w.add_parser("min", help="you: leave out gigs paying less than this")
    x.add_argument("usd", type=float)
    s.set_defaults(fn=cmd_gigs)

    s = sub.add_parser("offers", help="affiliate offers you joined, ranked on trend evidence "
                       "(docs/TRENDS.md)")
    w = s.add_subparsers(dest="of_cmd")
    w.add_parser("list", help="every offer")
    w.add_parser("rank", help="each offer through the Opportunity Miner")
    x = w.add_parser("add", help="you, at a terminal: an affiliate program you joined")
    x.add_argument("id", help="short name, e.g. mic-shure-mv7")
    x.add_argument("--network", required=True, help="e.g. Impact")
    x.add_argument("--merchant", required=True)
    x.add_argument("--product", required=True)
    x.add_argument("--commission", required=True, help="as the program states it, e.g. 8%%")
    x.add_argument("--cookie-days", type=int)
    x.add_argument("--link", required=True, help="your https affiliate link from the network")
    x.add_argument("--disclosure", required=True,
                   help="the line every post shows, e.g. '#ad - I earn a commission'")
    x.add_argument("--channel", action="append", required=True,
                   help="tiktok, youtube or instagram (repeat for more)")
    x.add_argument("--keyword", action="append", required=True,
                   help="words that match trend results (repeat for more)")
    x = w.add_parser("remove", help="you, at a terminal: take an offer off")
    x.add_argument("id")
    x = w.add_parser("missions", help="you: the best-ranked offers become draft tasks for "
                     "the producer")
    x.add_argument("--top", type=int, default=3)
    x = w.add_parser("import", help="you: Impact's action report (CSV you downloaded) into "
                     "the ledger")
    x.add_argument("file")
    w.add_parser("report", help="each offer by real commissions, with what to do next")
    x = w.add_parser("auto", help="the daily run (trend search in your caps, then drafts): "
                     "on or off is yours, at a terminal; alone it shows the last run")
    x.add_argument("switch", nargs="?", choices=("on", "off"))
    s.set_defaults(fn=cmd_offers)

    s = sub.add_parser("merchant", help="our own products: what we own, product lines, "
                       "packages, the daily opportunity board (docs/MERCHANT.md)")
    w = s.add_subparsers(dest="mc_cmd")
    w.add_parser("products", help="every product line")
    w.add_parser("assets", help="each folder scanned, by kind")
    w.add_parser("board", help="today's commercial opportunity board")
    x = w.add_parser("scan", help="you, at a terminal: list a folder of your work (read only)")
    x.add_argument("folder")
    x = w.add_parser("add", help="you, at a terminal: a product line made from your work")
    x.add_argument("id", help="short name, e.g. producer-vault")
    x.add_argument("--name", required=True)
    x.add_argument("--line", required=True, choices=("music", "workflow", "design", "apparel",
                                                     "software", "research", "other"))
    x.add_argument("--price", type=float, help="US dollars; leave out while undecided")
    x.add_argument("--keyword", action="append", required=True,
                   help="what buyers search for (repeat for more)")
    x.add_argument("--source", action="append", required=True,
                   help="a scanned folder (repeat for more)")
    x.add_argument("--kind", action="append", required=True,
                   help="audio, midi, project, image or document (repeat for more)")
    x.add_argument("--note")
    x = w.add_parser("package", help="you, at a terminal: the product's zip and a free "
                     "sampler zip, for bau gumroad add")
    x.add_argument("id")
    x.add_argument("--own-work", action="store_true",
                   help="your word that every file is your own original work")
    x.add_argument("--sampler", type=int, default=5, help="files per kind in the free sampler")
    x.add_argument("--license", help="a text file with your licence terms, put in the zip")
    s.set_defaults(fn=cmd_merchant)

    s = sub.add_parser("apps", help="BAUBSA App Studio: custom iPhone apps for customers "
                       "(docs/APP-STUDIO.md)")
    w = s.add_subparsers(dest="ap_cmd")
    w.add_parser("list", help="every project and its step")
    w.add_parser("modules", help="reusable modules, their hours and what is built")
    w.add_parser("demos", help="the demonstration apps in ios/Studio")
    w.add_parser("questions", help="the discovery questions to ask a customer")
    w.add_parser("checklist", help="testing, privacy, security and release")
    x = w.add_parser("new", help="a customer's idea becomes a project")
    x.add_argument("id")
    x.add_argument("--customer", required=True)
    x.add_argument("--answer", action="append", help="question=answer (repeat); see questions")
    x.add_argument("--demo", help="start from a demo's modules, e.g. booking")
    x = w.add_parser("show", help="one project, with the questions still open")
    x.add_argument("id")
    x = w.add_parser("features", help="set the project's modules")
    x.add_argument("id")
    x.add_argument("module", nargs="+")
    x = w.add_parser("step", help="move the project to a workflow step")
    x.add_argument("id")
    x.add_argument("step")
    for name, hlp in (("estimate", "hours, and money only with your own --rate"),
                      ("proposal", "a proposal to review and send yourself")):
        x = w.add_parser(name, help=hlp)
        x.add_argument("id")
        x.add_argument("--rate", type=float, help="your hourly rate in dollars")
    s.set_defaults(fn=cmd_apps)

    s = sub.add_parser("learn", help="Jarvis helps you learn: your goals and dates, lessons "
                       "from BAU's own code, quizzes (docs/LEARN.md)")
    w = s.add_subparsers(dest="ln_cmd")
    w.add_parser("topics", help="the study path; x = finished")
    x = w.add_parser("lesson", help="a short lesson (the next topic if none named)")
    x.add_argument("topic", nargs="?")
    x = w.add_parser("quiz", help="you answer, Jarvis grades each 0-2 and explains")
    x.add_argument("topic", nargs="?")
    x.add_argument("--n", type=int, default=3, help="questions (default 3)")
    x = w.add_parser("done", help="mark a topic finished")
    x.add_argument("topic")
    x = w.add_parser("opp", help="the opportunity tracker: jobs, paid pathways, training")
    o = x.add_subparsers(dest="op_cmd")
    o.add_parser("list", help="open ones, nearest deadline first")
    y = o.add_parser("show", help="one record in full")
    y.add_argument("id")
    y = o.add_parser("set", help="add or change a record")
    y.add_argument("id")
    y.add_argument("--field", action="append", help="name=value (repeat), e.g. status=PREPARING")
    x = w.add_parser("export", help="the tracker and topics as one file for Career Coach "
                     "on the tablet (docs/COACH-APP.md)")
    x.add_argument("file", help="where to write it, e.g. ~/Career-Coach-Tracker.json")
    x = w.add_parser("goal", help="add a goal with a date, e.g. an application deadline")
    x.add_argument("title")
    x.add_argument("--by", help="YYYY-MM-DD")
    x.add_argument("--link", help="https:// page for it")
    x.add_argument("--note")
    s.set_defaults(fn=cmd_learn)

    s = sub.add_parser("guides", help="how-to guides we write and sell, and their short "
                       "videos (docs/GUIDES.md)")
    w = s.add_subparsers(dest="gd_cmd")
    w.add_parser("list", help="every guide and its chapters")
    x = w.add_parser("show", help="one guide in full")
    x.add_argument("id")
    x = w.add_parser("new", help="you, at a terminal: a guide from your own notes")
    x.add_argument("id", help="short name, e.g. idea-to-income")
    x.add_argument("--title", required=True)
    x.add_argument("--chapter", action="append", required=True,
                   help="a chapter title, in order (3 to 15)")
    x.add_argument("--notes", action="append", required=True,
                   help="a .md or .txt file of your own notes (repeat for more)")
    x = w.add_parser("fix", help="you: check a kept-back chapter again after editing it")
    x.add_argument("id")
    x.add_argument("chapter", type=int)
    x = w.add_parser("build", help="you: the chapters into a PDF and an EPUB for Gumroad")
    x.add_argument("id")
    x.add_argument("--author", required=True)
    x = w.add_parser("videos", help="you: each chapter's short vertical video")
    x.add_argument("id")
    x.add_argument("--background", help="your own picture behind the words")
    x.add_argument("--music", help="your own beat under the words")
    x.add_argument("--own-music", action="store_true", help="your word the beat is yours")
    x = w.add_parser("post", help="you: one chapter's video to YouTube Shorts")
    x.add_argument("id")
    x.add_argument("chapter", type=int)
    x.add_argument("--privacy", required=True, choices=("public", "unlisted", "private"))
    x.add_argument("--made-for-kids", required=True, choices=("yes", "no"))
    x.add_argument("--link", required=True, help="the guide's https Gumroad page")
    s.set_defaults(fn=cmd_guides)

    s = sub.add_parser("trends", help="trend hunter: Firecrawl search inside your credit caps "
                       "(docs/TRENDS.md)")
    w = s.add_subparsers(dest="tr_cmd")
    w.add_parser("status", help="caps, credits spent, saved results")
    x = w.add_parser("cap", help="you, at a terminal: Firecrawl credits a day and a month")
    x.add_argument("--daily", type=int, required=True)
    x.add_argument("--monthly", type=int, required=True)
    x = w.add_parser("find", help="one search (about 2 credits per 10 results)")
    x.add_argument("query")
    x.add_argument("--limit", type=int, default=10)
    s.set_defaults(fn=cmd_trends)

    s = sub.add_parser("station", help="the laptop as Jarvis's operations station "
                       "(docs/LAPTOP-STATION.md)")
    w = s.add_subparsers(dest="station_cmd", required=True)
    x = w.add_parser("pair", help="make this laptop's key and the tunnel to the desktop")
    x.add_argument("desktop", help="your login on the desktop and its address, e.g. "
                   "bauadmin@192.168.1.20")
    w.add_parser("open", help="open Jarvis and his world from the desktop")
    w.add_parser("status", help="is the tunnel up")
    w.add_parser("unpair", help="stop the tunnel and forget the desktop")
    x = w.add_parser("role", help="sudo: this laptop is the station (on): the desktop's "
                     "autopilot, Jarvis and money machine are not started here")
    x.add_argument("role", choices=["on", "off"])
    s.set_defaults(fn=cmd_station)

    s = sub.add_parser("tablet", help="your Android tablet over USB: status, screenshot, "
                       "apps, backups, installs (docs/TABLET.md)")
    w = s.add_subparsers(dest="tablet_cmd", required=True)
    w.add_parser("status", help="model, battery, space, the app in front, your apps' versions")
    w.add_parser("shot", help="save a picture of the tablet's screen on this computer")
    w.add_parser("link", help="let BAU Watch reach Jarvis through the USB cable (Jarvis "
                 "also does it by itself while he runs)")
    w.add_parser("desk", help="copy every department's desk to the tablet, for Career "
                 "Coach's Business tab and its own AI (docs/DESK.md)")
    for name, text in (("open", "open an installed app"), ("stop", "force-close an app"),
                       ("errors", "the error lines an app logged"),
                       ("backup", "copy an app's data to this computer (test builds only)")):
        x = w.add_parser(name, help=text)
        x.add_argument("package", help="the app, e.g. com.bau.bc16")
    x = w.add_parser("install", help="install or update an APK from ~/apks (asks y first)")
    x.add_argument("apk")
    s.add_argument("--serial", default="", help="which tablet, when more than one is plugged in")
    s.set_defaults(fn=cmd_tablet)

    s = sub.add_parser("catalog", help="every tool BAU knows, one record each, with its "
                       "state (discovered ... enabled, revoked) and the evidence")
    s.add_argument("query", nargs="?", help="words to look for, e.g. browser")
    s.add_argument("--state", help="only one state, e.g. APPROVED")
    s.add_argument("--show", metavar="ID", help="one tool's whole record")
    s.set_defaults(fn=cmd_catalog)

    s = sub.add_parser("mcp", help="MCP servers (connectors): list, health check, pin the "
                       "approved tool list, revoke")
    w = s.add_subparsers(dest="mcp_cmd", required=True)
    w.add_parser("list", help="registered servers, status, last check")
    x = w.add_parser("check", help="start an approved server, list its tools, stop it")
    x.add_argument("mcp_id")
    x.add_argument("--timeout", type=float, default=30.0, help="seconds (default 30)")
    x = w.add_parser("pin", help="you: keep the last good check's tool list as the approved "
                     "one (BAU refuses the server if it changes)")
    x.add_argument("mcp_id")
    x = w.add_parser("revoke", help="you: switch a server off for good")
    x.add_argument("mcp_id")
    s.set_defaults(fn=cmd_mcp)

    s = sub.add_parser("usage", help="tokens and dollars per model; your daily limits")
    w = s.add_subparsers(dest="usage_cmd")
    x = w.add_parser("limits", help="you: set daily limits (leave one out for no limit)")
    x.add_argument("--daily-tokens", type=int)
    x.add_argument("--daily-usd", type=float)
    s.set_defaults(fn=cmd_usage)

    s = sub.add_parser("agents", help="agents as folders: instructions, skills, tools, brain")
    w = s.add_subparsers(dest="agents_cmd", required=True)
    w.add_parser("list", help="every agent folder and whether you approved it")
    x = w.add_parser("show", help="one agent: brain, tools, skills, problems")
    x.add_argument("name")
    x = w.add_parser("approve", help="you: approve an agent folder as it is now")
    x.add_argument("name")
    x = w.add_parser("run", help="give an approved agent one task")
    x.add_argument("name")
    x.add_argument("task")
    x = w.add_parser("new", help="start a new agent by copying one (default: producer)")
    x.add_argument("name")
    x.add_argument("--from", dest="start_from", default="producer")
    x = w.add_parser("add-skill", help="bring in a downloaded skill folder (text only)")
    x.add_argument("folder")
    x = w.add_parser("team", help="the smallest ready team of agents for a job, each inside "
                     "its own budget (--run to give it the job)")
    x.add_argument("task")
    x.add_argument("--needs", action="append", metavar="TOOL",
                   help="a tool the job cannot be done without (repeat)")
    x.add_argument("--lead", help="the agent that leads and writes the final answer")
    x.add_argument("--run", action="store_true", help="give the team the job now")
    x = w.add_parser("ready", help="is an agent equipped for a job before it starts: folder, "
                     "approval, tools, the services they need, connectors, model, HOLD")
    x.add_argument("name")
    x.add_argument("--needs", action="append", metavar="TOOL",
                   help="a tool the job cannot be done without (repeat)")
    s.set_defaults(fn=cmd_agents)

    s = sub.add_parser("selflab", help="which code Jarvis's self lab works on "
                       "(docs/SELF-MODIFICATION.md)")
    w = s.add_subparsers(dest="selflab_cmd", required=True)
    x = w.add_parser("repo", help="show it, or you: point it at your git checkout")
    x.add_argument("path", nargs="?")
    s.set_defaults(fn=cmd_selflab)

    s = sub.add_parser("practice", help="practice tasks with a known right result: each "
                       "agent's measured pass rate (docs/PRACTICE.md)")
    w = s.add_subparsers(dest="practice_cmd", required=True)
    w.add_parser("list", help="every practice task and the rules that grade it")
    x = w.add_parser("run", help="run the practice tasks and record each result")
    x.add_argument("--agent", help="only this agent's tasks")
    x.add_argument("--task", help="only this task id")
    w.add_parser("record", help="runs and passes per task and per model")
    s.set_defaults(fn=cmd_practice)

    s = sub.add_parser("workstation", help="the AI workstation: workers, strikes, deadlines and "
                       "your autonomy list (docs/WORKSTATION.md)")
    w = s.add_subparsers(dest="ws_cmd", required=True)
    w.add_parser("show", help="each worker's health, record and strikes, and the open tasks")
    w.add_parser("autonomy", help="your autonomy list: what the manager approves without you")
    x = w.add_parser("set", help="you: change one row of the autonomy list")
    x.add_argument("category", help="a row id from `bau workstation autonomy`")
    x.add_argument("--mode", choices=["PRE_APPROVED", "ASK_ME", "FORBIDDEN"])
    x.add_argument("--daily-limit", help="how many a day it may approve alone (none: no limit)")
    x.add_argument("--min-quality", help="lowest checked-work share in percent (none: off)")
    x.add_argument("--deadline-hours", help="deadline for each new task (none: no deadline)")
    x.add_argument("--agents", help="comma-separated agent names (none: every agent)")
    x = w.add_parser("suspend", help="you: stop a worker at once until you restore it")
    x.add_argument("role")
    x.add_argument("--why")
    x = w.add_parser("restore", help="you: lift a suspension and clear a worker's strikes")
    x.add_argument("role")
    x = w.add_parser("replace", help="you: retire a worker now; a successor takes its tasks")
    x.add_argument("role")
    x.add_argument("--why")
    x = w.add_parser("extend", help="you: move a task's deadline (reopens an expired task)")
    x.add_argument("task")
    x.add_argument("--hours", type=int, required=True)
    s.set_defaults(fn=cmd_workstation)

    s = sub.add_parser("keys", help="bring your API keys from another computer (names only shown)")
    w = s.add_subparsers(dest="keys_cmd", required=True)
    x = w.add_parser("import", help="sudo: open BAU-KEYS.enc and put each key where BAU reads it")
    x.add_argument("file")
    x.add_argument("--etc", help=argparse.SUPPRESS)
    x = w.add_parser("list", help="which key names BAU has (never the values)")
    x.add_argument("--etc", help=argparse.SUPPRESS)
    x = w.add_parser("set", help="sudo: type keys in here (hidden), e.g. FANVUE_CLIENT_ID")
    x.add_argument("names", nargs="+")
    x.add_argument("--etc", help=argparse.SUPPRESS)
    s.set_defaults(fn=cmd_keys)

    s = sub.add_parser("upgrades", help="the Upgrade Center: Jarvis proposes, you decide each "
                       "stage (docs/UPGRADES.md)")
    w = s.add_subparsers(dest="up_cmd", required=True)
    w.add_parser("list", help="every proposal and its status")
    x = w.add_parser("show", help="one proposal's full presentation and fingerprint")
    x.add_argument("proposal")
    x = w.add_parser("decide", help="you: approve, reject, request changes, defer or disable")
    x.add_argument("proposal")
    x.add_argument("decision", choices=["approve", "reject", "changes", "defer", "disable"])
    x.add_argument("--fingerprint", required=True,
                   help="the first 12 characters `bau upgrades show` printed")
    x.add_argument("--note")
    x = w.add_parser("record", help="you: what really happened at an approved stage")
    x.add_argument("proposal")
    x.add_argument("stage", choices=["install", "integrate", "activate"])
    x.add_argument("result", choices=["passed", "failed"])
    x.add_argument("--evidence", required=True, help="test output, commit or benchmark")
    s.set_defaults(fn=cmd_upgrades)

    s = sub.add_parser("pack", help="the BAU Pack: models and keys from a USB stick "
                                    "(docs/PACK.md)")
    w = s.add_subparsers(dest="pack_cmd", required=True)
    x = w.add_parser("install", help="sudo: check, copy and set up what is on the stick; "
                                     "asks yes or no before each change")
    x.add_argument("path", nargs="?", help="the stick or its BAU-PACK folder (found if left out)")
    x.add_argument("--etc", help=argparse.SUPPRESS)
    x = w.add_parser("check", help="check every model on the stick against its pinned hash")
    x.add_argument("path", nargs="?")
    x = w.add_parser("report", help="write the laptop report (network card, firmware) to it")
    x.add_argument("path", nargs="?")
    s.set_defaults(fn=cmd_pack)

    s = sub.add_parser("look", help="your art behind Jarvis and Mission Control (docs/LOOK.md)")
    w = s.add_subparsers(dest="look_cmd")
    w.add_parser("show", help="the art in use, whether it is alive, and the choices")
    x = w.add_parser("set", help="use one of the choices (dusk, summer, your own, or none)")
    x.add_argument("name")
    x = w.add_parser("alive", help="the gentle animation on or off")
    x.add_argument("state", choices=["on", "off"])
    x = w.add_parser("flow", help="which pictures melt into each other in Jarvis "
                                  "(or: all, default)")
    x.add_argument("names", nargs="+")
    x = w.add_parser("add", help="bring in your own image (JPEG or PNG) and use it")
    x.add_argument("file")
    x.add_argument("--name", help="what to call it (default: the file's name)")
    s.set_defaults(fn=cmd_look)

    s = sub.add_parser("update", help="automatic nightly updates on this computer "
                                      "(docs/UPDATES.md)")
    w = s.add_subparsers(dest="update_cmd")
    w.add_parser("status", help="on or off, the build installed, what happened last")
    w.add_parser("now", help="root: check for a tested update and install it now")
    w.add_parser("auto", help="you, with sudo: install tested updates by themselves each night")
    w.add_parser("off", help="you, with sudo: stop automatic updates")
    x = w.add_parser("keep", help="root: record an installed build as the one to go back to "
                                  "(bau-update-first.sh)")
    x.add_argument("wheel")
    x.add_argument("commit")
    s.set_defaults(fn=cmd_update)

    s = sub.add_parser("automaton", help="make money or die: Jarvis runs the Fanvue loop by "
                       "himself on a budget and a deadline (docs/AUTOMATON.md)")
    w = s.add_subparsers(dest="am_cmd")
    w.add_parser("status", help="day, money in, money spent, days left to earn")
    x = w.add_parser("start", help="you: switch it on (posts without asking you)")
    from .fanvue import AUDIENCES
    x.add_argument("--audience", required=True, choices=sorted(AUDIENCES),
                   help="who sees the posts (no default: your choice)")
    x.add_argument("--per-day", type=int, required=True, help="posts a day, 1 to 10")
    x.add_argument("--budget", type=float, default=0.0,
                   help="dollars it may spend from its start (0: free and local tools only)")
    x.add_argument("--days", type=int, default=30,
                   help="it must earn something every this many days, or it stops")
    x.add_argument("--reinvest", type=float, default=0.0,
                   help="percent of what it really earned it may spend too (0: none)")
    x.add_argument("--cap", type=float, default=0.0,
                   help="most dollars of its earnings it may spend (0: none)")
    x.add_argument("--grow-at", type=float, default=0.0,
                   help="dollars earned before it may ask to post more (0: never asks)")
    x = w.add_parser("grow", help="you: more posts a day, once it has earned --grow-at")
    x.add_argument("--per-day", type=int, required=True)
    w.add_parser("stop", help="you: switch it off")
    s.set_defaults(fn=cmd_automaton)

    s = sub.add_parser("autopilot", help="Jarvis works on his own: lanes, vote, compass "
                                         "(docs/AUTOPILOT.md)")
    w = s.add_subparsers(dest="ap_cmd")
    w.add_parser("status", help="what is queued, done, waiting on you")
    x = w.add_parser("run", help="work through the queue now (the timer does this by itself)")
    x.add_argument("--steps", type=int, default=20)
    w.add_parser("digest", help="what happened in the last 24 hours")
    w.add_parser("questions", help="what it is waiting to ask you")
    w.add_parser("pause", help="you: stop starting new work")
    w.add_parser("resume", help="you: carry on")
    x = w.add_parser("focus", help="you: put this first (or 'none')")
    x.add_argument("what", nargs="+")
    x = w.add_parser("skip", help="you: drop one task")
    x.add_argument("task")
    x = w.add_parser("answer", help="you: answer a question yes or no")
    x.add_argument("task")
    x.add_argument("choice", choices=["yes", "no"])
    s.set_defaults(fn=cmd_autopilot)

    s = sub.add_parser("inner", help="Jarvis's inner loop: what he notices and does next "
                                     "(docs/INNER-LOOP.md)")
    w = s.add_subparsers(dest="in_cmd")
    w.add_parser("status", help="on or off, last look, his latest thought")
    w.add_parser("now", help="what he notices right now (records nothing)")
    w.add_parser("tick", help="one look around now (the autopilot timer does this by itself)")
    x = w.add_parser("journal", help="his latest thoughts")
    x.add_argument("-n", type=int, default=20)
    w.add_parser("on", help="you: switch it on")
    w.add_parser("off", help="you: switch it off")
    s.set_defaults(fn=cmd_inner)

    s = sub.add_parser("team", help="who runs the show: boss, thinker, specialist (docs/TEAM.md)")
    w = s.add_subparsers(dest="team_cmd")
    w.add_parser("show", help="the team and whether the specialist may take over by itself")
    x = w.add_parser("set", help="you: name the team (registered, approved models)")
    x.add_argument("--boss", help="runs Jarvis and the agents; uses tools (e.g. qwen3.5-4b)")
    x.add_argument("--thinker", help="your local uncensored model: ideas only, never tools")
    x.add_argument("--specialist", help="on call when the boss is stuck (e.g. claude-opus-5-5)")
    x.add_argument("--takeover", choices=["auto", "ask"],
                   help="auto: the specialist takes over by itself within your daily limit; "
                        "ask: the job stops and waits for you")
    w.add_parser("score", help="the score sheet: jobs, loops, handovers, unchecked facts, cost")
    s.set_defaults(fn=cmd_team)

    s = sub.add_parser("privacy", help="keep every model on this computer (docs/LOCAL-ONLY.md)")
    s.add_argument("choice", nargs="?", choices=["local-only", "cloud"],
                   help="you choose; leave out to see the current choice")
    s.set_defaults(fn=cmd_privacy)


    s = sub.add_parser("factory", help="business factories")
    fs = s.add_subparsers(dest="fac_cmd", required=True)
    fs.add_parser("list")
    x = fs.add_parser("activate")
    x.add_argument("name")
    x.add_argument("--approval-ref", required=True)
    x = fs.add_parser("deactivate")
    x.add_argument("name")
    s.set_defaults(fn=cmd_factory)

    s = sub.add_parser("factory-run", help="start / advance a factory run")
    frs = s.add_subparsers(dest="fr_cmd", required=True)
    x = frs.add_parser("start")
    x.add_argument("name")
    x.add_argument("objective")
    for name in ("advance", "show"):
        x = frs.add_parser(name)
        x.add_argument("run_id")
    x = frs.add_parser("confirm")
    x.add_argument("run_id")
    x.add_argument("item")
    x = frs.add_parser("facts")
    x.add_argument("run_id")
    x.add_argument("domain", help="gate domain, or tool_args")
    x.add_argument("file")
    x = frs.add_parser("approval")
    x.add_argument("run_id")
    x.add_argument("capability")
    x.add_argument("file")
    s.set_defaults(fn=cmd_factory_run)

    s = sub.add_parser("opportunity", help="Opportunity Miner: rank opportunities")
    s.add_argument("file")
    s.set_defaults(fn=cmd_opportunity)

    s = sub.add_parser("economics", help="costs, revenue, metrics, usage")
    es = s.add_subparsers(dest="eco_cmd", required=True)
    x = es.add_parser("cost")
    x.add_argument("kind")
    x.add_argument("usd", type=float)
    x.add_argument("--agent")
    x.add_argument("--mission")
    x.add_argument("--provider")
    x.add_argument("--note")
    x = es.add_parser("sale")
    x.add_argument("gross", type=float)
    x.add_argument("--mission")
    x.add_argument("--factory")
    x.add_argument("--customer")
    x.add_argument("--new-customer", action="store_true")
    x.add_argument("--platform-fee", type=float, default=0.0)
    x.add_argument("--payment-fee", type=float, default=0.0)
    x = es.add_parser("hours")
    x.add_argument("hours", type=float)
    x.add_argument("--mission")
    x = es.add_parser("metrics")
    x.add_argument("--days", type=int)
    es.add_parser("usage")
    s.set_defaults(fn=cmd_economics)

    s = sub.add_parser("books", help="accounting evidence, payees, 1099s, payouts")
    bs = s.add_subparsers(dest="books_cmd", required=True)
    x = bs.add_parser("record")
    x.add_argument("file")
    bs.add_parser("invoice-number")
    x = bs.add_parser("payee")
    x.add_argument("payee_id")
    x.add_argument("--name-ref", required=True)
    x.add_argument("--country", required=True)
    x.add_argument("--form", choices=["W-9", "W-8BEN", "W-8BEN-E"])
    x.add_argument("--tin-on-file", action="store_true")
    x = bs.add_parser("info-returns")
    x.add_argument("year", type=int)
    x = bs.add_parser("payout")
    x.add_argument("payee_id")
    x.add_argument("amount")
    x.add_argument("--ownership-resolved", action="store_true")
    x.add_argument("--sanctions", default="NOT_SCREENED")
    s.set_defaults(fn=cmd_books)

    s = sub.add_parser("sanctions", help="OFAC screening")
    ss = s.add_subparsers(dest="san_cmd", required=True)
    x = ss.add_parser("import")
    x.add_argument("file")
    x.add_argument("--fetched-at", required=True)
    x = ss.add_parser("screen")
    x.add_argument("name")
    x.add_argument("--country")
    x.add_argument("--region")
    s.set_defaults(fn=cmd_sanctions)

    s = sub.add_parser("incident", help="incident management")
    ins = s.add_subparsers(dest="inc_cmd", required=True)
    x = ins.add_parser("open")
    x.add_argument("title")
    x.add_argument("--cls", required=True)
    x.add_argument("--severity", required=True)
    x.add_argument("--personal-data", action="store_true")
    x.add_argument("--jurisdiction", action="append")
    x = ins.add_parser("advance")
    x.add_argument("incident_id")
    x.add_argument("note")
    ins.add_parser("list")
    s.set_defaults(fn=cmd_incident)

    s = sub.add_parser("legal-pages", help="generate and version legal pages")
    lp = s.add_subparsers(dest="lp_cmd", required=True)
    x = lp.add_parser("generate")
    x.add_argument("--page", action="append")
    x.add_argument("--jurisdiction", default="US")
    x.add_argument("--legal-basis", default="see registry")
    x.add_argument("--effective-date", default=dt.date.today().isoformat())
    x = lp.add_parser("approve")
    x.add_argument("page")
    x = lp.add_parser("show")
    x.add_argument("page")
    s.set_defaults(fn=cmd_legal_pages)

    s = sub.add_parser("data", help="data governance and tracking")
    ds = s.add_subparsers(dest="data_cmd", required=True)
    x = ds.add_parser("register")
    x.add_argument("file")
    x = ds.add_parser("may")
    x.add_argument("data_id")
    x.add_argument("use")
    ds.add_parser("expired")
    ds.add_parser("tracking")
    s.set_defaults(fn=cmd_data)

    s = sub.add_parser("platform", help="platform policy registry")
    ps = s.add_subparsers(dest="pl_cmd", required=True)
    x = ps.add_parser("add")
    x.add_argument("file")
    x = ps.add_parser("check")
    x.add_argument("platform")
    x = ps.add_parser("status", help="every platform: connected or not, what BAU can do there, "
                      "what is still yours to do (no secrets); --check asks each platform")
    x.add_argument("--check", action="store_true")
    s.set_defaults(fn=cmd_platform)

    s = sub.add_parser("network", help="network trust")
    ns = s.add_subparsers(dest="net_cmd", required=True)
    ns.add_parser("status")
    x = ns.add_parser("remember")
    x.add_argument("level", choices=["trusted", "limited"])
    s.set_defaults(fn=cmd_network)

    s = sub.add_parser("sandbox", help="run untrusted code in rootless podman")
    s.add_argument("repo")
    s.add_argument("--intake-state", required=True)
    s.add_argument("--approved", action="store_true")
    s.add_argument("--execute", action="store_true", help="default is a dry run")
    s.add_argument("cmd", nargs=argparse.REMAINDER)
    s.set_defaults(fn=cmd_sandbox)

    s = sub.add_parser("a11y", help="accessibility lint and keyboard shortcuts")
    acs = s.add_subparsers(dest="a11y_cmd", required=True)
    x = acs.add_parser("lint")
    x.add_argument("file")
    x = acs.add_parser("shortcut")
    x.add_argument("command")
    x.add_argument("key")
    x.add_argument("--danger", default="LOW")
    x.add_argument("--confirm", action="store_true")
    acs.add_parser("shortcuts")
    s.set_defaults(fn=cmd_a11y)

    s = sub.add_parser("baseline", help="golden baseline and controlled updates")
    bls = s.add_subparsers(dest="bl_cmd", required=True)
    x = bls.add_parser("create")
    x.add_argument("out")
    x = bls.add_parser("verify")
    x.add_argument("manifest")
    x = bls.add_parser("update")
    x.add_argument("component")
    x.add_argument("version")
    x.add_argument("stage")
    x.add_argument("--evidence", required=True)
    s.set_defaults(fn=cmd_baseline)

    s = sub.add_parser("graph", help="capability graph / regulation impact")
    gr = s.add_subparsers(dest="graph_cmd", required=True)
    gr.add_parser("show")
    x = gr.add_parser("impact")
    x.add_argument("reg_id")
    s.set_defaults(fn=cmd_graph)

    s = sub.add_parser("governor", help="watchdog that keeps BAU running while you are away")
    gv = s.add_subparsers(dest="gov_cmd", required=True)
    x = gv.add_parser("tick", help="run all checks and safe repairs once (timer runs this)")
    x.add_argument("--no-resume", action="store_true", help="re-queue jobs but do not rerun")
    gv.add_parser("status")
    x = gv.add_parser("digest", help="while-you-were-away report")
    x.add_argument("--hours", type=float, default=24)
    x = gv.add_parser("hold", help="stop everything except read-only actions")
    x.add_argument("reason")
    gv.add_parser("release", help="human: lift a hold")
    x = gv.add_parser("close", help="human: close a finding you have dealt with")
    x.add_argument("finding_id")
    x.add_argument("--note")
    s.set_defaults(fn=cmd_governor)

    s = sub.add_parser("brain", help="Second Brain: your business as linked notes")
    bs = s.add_subparsers(dest="brain_cmd", required=True)
    x = bs.add_parser("say", help='e.g. "Product team runs Slack questions which consumes '
                                  'tickets and produces answers"')
    x.add_argument("sentence")
    x = bs.add_parser("note", help="create/update a note")
    x.add_argument("title")
    x.add_argument("--type")
    x.add_argument("--data-class", choices=["PUBLIC", "INTERNAL", "CONFIDENTIAL", "PERSONAL",
                                            "SENSITIVE_PERSONAL"])
    x.add_argument("--body")
    bs.add_parser("import", help="seed from agents, models, factories, missions")
    bs.add_parser("lint", help="gaps: incomplete workflows, broken links, personal data")
    bs.add_parser("workflows")
    x = bs.add_parser("context", help="what a model would be given for a question")
    x.add_argument("query")
    x.add_argument("--hops", type=int, default=1)
    x = bs.add_parser("graph")
    x.add_argument("--out")
    s.set_defaults(fn=cmd_brain)

    def video_args(x, many=False):
        x.add_argument("video")
        x.add_argument("--title", required=True)
        x.add_argument("--description", default="")
        x.add_argument("--description-file")
        x.add_argument("--not-ai", action="store_true", help="only for human-made videos")

    s = sub.add_parser("publish", help="one video to several platforms (TikTok...)")
    ps = s.add_subparsers(dest="pub_cmd", required=True)
    ps.add_parser("platforms", help="platforms BAU can publish to")
    ps.add_parser("queue", help="everything waiting for review, all platforms")
    x = ps.add_parser("add", help="queue one video to several platforms")
    video_args(x)
    x.add_argument("--to", required=True, help="comma-separated, e.g. tiktok")
    s.set_defaults(fn=cmd_publish)

    s = sub.add_parser("tiktok", help="review-and-post to TikTok (your click posts it)")
    tt = s.add_subparsers(dest="tt_cmd", required=True)
    x = tt.add_parser("login", help="connect your TikTok account (opens TikTok login)")
    x.add_argument("--port", type=int, default=3455)
    tt.add_parser("logout")
    x = tt.add_parser("add", help="queue a finished video for review")
    x.add_argument("video")
    x.add_argument("--caption", required=True)
    x.add_argument("--not-ai", action="store_true", help="only for human-made videos")
    x = tt.add_parser("queue")
    x.add_argument("--all", action="store_true")
    x = tt.add_parser("review", help="review queued videos; 'y' posts immediately")
    x.add_argument("--draft", action="store_true", help="send to TikTok drafts instead")
    tt.add_parser("status", help="refresh processing status of posted videos")
    s.set_defaults(fn=cmd_tiktok)

    s = sub.add_parser("fanvue", help="Fanvue: queue pictures, your Accept in Jarvis posts "
                       "them; earnings into the ledger (docs/FANVUE.md)")
    fv = s.add_subparsers(dest="fv_cmd", required=True)
    x = fv.add_parser("login", help="connect your Fanvue account (opens Fanvue)")
    x.add_argument("--port", type=int, default=3456)
    x.add_argument("--no-check", action="store_true",
                   help="skip the pre-flight check (bau connect doctor fanvue)")
    fv.add_parser("logout")
    x = fv.add_parser("status", help="is Fanvue connected, for this account (no secrets "
                      "shown); --check asks Fanvue which account it is")
    x.add_argument("--check", action="store_true")
    x = fv.add_parser("add", help="queue a picture from artifacts/media with its caption")
    x.add_argument("picture", help="file name in $BAU_HOME/artifacts/media")
    x.add_argument("--caption", required=True)
    x.add_argument("--level", type=int, choices=[0, 1], required=True)
    x = fv.add_parser("queue")
    x.add_argument("--all", action="store_true")
    x = fv.add_parser("autopost", help="your switch: the autopilot posts queued posts by "
                      "itself, up to your number a day, to the audience you pick")
    x.add_argument("state", choices=["on", "off"])
    x.add_argument("--audience", choices=["subscribers", "followers-and-subscribers"])
    x.add_argument("--per-day", type=int)
    x = fv.add_parser("sync", help="bring Fanvue's earnings into the ledger now")
    x.add_argument("--days", type=int, default=30)
    x = fv.add_parser("chat", help="her replies to fans: drafted, checked, sent on your "
                      "Accept or by auto-send (docs/FAN-CHAT.md)")
    ch = x.add_subparsers(dest="ch_cmd")
    ch.add_parser("run", help="read unread chats and draft replies now")
    y = ch.add_parser("auto", help="you: she sends her replies by herself (on) or waits "
                      "for your Accept (off)")
    y.add_argument("state", choices=["on", "off"])
    y = ch.add_parser("list", help="replies waiting for you")
    y.add_argument("--all", action="store_true", help="every reply, sent and refused too")
    y = ch.add_parser("send", help="you: send one waiting reply")
    y.add_argument("draft")
    y = ch.add_parser("drop", help="you: drop one waiting reply")
    y.add_argument("draft")
    x = fv.add_parser("links", help="tracking links: clicks, new subscribers and money per "
                      "platform")
    x.add_argument("--add", metavar="NAME", help="make a new link with this name")
    x.add_argument("--platform", default="other",
                   choices=["facebook", "instagram", "other", "reddit", "snapchat", "tiktok",
                            "twitter", "youtube"])
    x = fv.add_parser("welcome", help="the message new followers or subscribers get: shown; "
                      "set with --text (asks y first)")
    x.add_argument("--trigger", default="new_subscriber",
                   choices=["new_subscriber", "new_follower", "re_subscribed",
                            "new_free_trial", "subscription_canceled"])
    x.add_argument("--text")
    s.set_defaults(fn=cmd_fanvue)

    s = sub.add_parser("connect", help="platform connections: state, pre-flight doctor, "
                       "copyable report (docs/INTEGRATIONS.md)")
    cs = s.add_subparsers(dest="cn_cmd", required=True)
    x = cs.add_parser("status", help="every platform's connection state")
    x = cs.add_parser("doctor", help="check everything before signing in (no secrets shown)")
    x.add_argument("provider")
    x.add_argument("--port", type=int)
    x.add_argument("--no-probe", action="store_true",
                   help="do not ask the platform whether it accepts the address")
    x = cs.add_parser("report", help="the last attempt, stage by stage, to paste anywhere")
    x.add_argument("provider")
    s.set_defaults(fn=cmd_connect)

    s = sub.add_parser("gateway", help="list gateway capabilities")
    s.set_defaults(fn=cmd_gateway)

    s = sub.add_parser("hands", help="the local model does a job in the terminal; you "
                       "say y to every command (docs/HANDS.md)")
    s.add_argument("task", help="the job, in plain words")
    s.add_argument("--dir", default=".", help="the work folder (default: here)")
    s.set_defaults(fn=cmd_hands)

    s = sub.add_parser("jarvis", help="talk to Jarvis: spoken briefing, conversation, "
                       "actions you confirm")
    s.add_argument("--port", type=int, default=8766)
    s.add_argument("--text", action="store_true", help="talk in this terminal instead")
    s.add_argument("--no-browser", action="store_true")
    s.add_argument("--service", action="store_true",
                   help="run for good under your own login (cloud server): fixed key, no browser")
    s.add_argument("--key-file", type=Path, default=None,
                   help="the fixed key (default ~/.config/bau/jarvis.key)")
    jv = s.add_subparsers(dest="jv_cmd")
    x = jv.add_parser("url", help="the address to open through your SSH tunnel")
    x.add_argument("--key-file", type=Path, default=None)
    x = jv.add_parser("phone", help="the workstation link for your iPhone, checked "
                      "through Tailscale (docs/IPHONE.md)")
    x.add_argument("--key-file", type=Path, default=None)
    x = jv.add_parser("config", help="how Jarvis addresses you, which model, which voice")
    x.add_argument("--call-me")
    x.add_argument("--model", help="registered, approved model id (default claude-opus-5-5)")
    x.add_argument("--voice-id", help="ElevenLabs voice id")
    x.add_argument("--listen", choices=["elevenlabs", "local", "browser"],
                   help="where push-to-talk audio is transcribed (local: this computer, "
                   "the bau-voice service on 127.0.0.1:8767)")
    x.add_argument("--speak", choices=["elevenlabs", "local"],
                   help="who speaks Jarvis's replies (local: Kokoro on this computer)")
    x.add_argument("--local-voice", help="Kokoro voice for --speak local (default af_nicole)")
    jv.add_parser("constitution", help="where your operating constitution lives and what "
                  "Jarvis loads from it")
    s.set_defaults(fn=cmd_jarvis)

    s = sub.add_parser("chats", help="your exported Claude and ChatGPT conversations: "
                       "import, search, read")
    cs = s.add_subparsers(dest="chats_cmd", required=True)
    x = cs.add_parser("import", help="load export ZIPs or conversations.json files")
    x.add_argument("files", nargs="+")
    x = cs.add_parser("search", help="find messages about a topic")
    x.add_argument("query")
    x.add_argument("--source", choices=["claude", "chatgpt"])
    x.add_argument("-n", type=int, default=10)
    x = cs.add_parser("show", help="read one conversation (reference from search)")
    x.add_argument("conversation")
    cs.add_parser("stats", help="what is loaded, per service")
    x = cs.add_parser("sharing", help="may Jarvis send excerpts to a cloud model? your choice")
    x.add_argument("choice", nargs="?", choices=["cloud", "local-only"])
    s.set_defaults(fn=cmd_chats)

    s = sub.add_parser("ui", help="Mission Control web dashboard (localhost, read-only)")
    s.add_argument("--port", type=int, default=8765)
    s.set_defaults(fn=cmd_ui)
