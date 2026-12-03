"""The Upgrade Center: Jarvis proposes, the owner decides, stage by stage.

The owner's rule (2026-12-03): "Jarvis may discover, research, design and propose updates
independently. It cannot install, activate or deploy an update until you approve it." Every
proposed tool, model, module, skill, quantization or workstation facility is a proposal with
its full technical presentation. It reaches the owner as an ``upgrade_decide`` card (Jarvis,
the workstation, the tablet) with four answers: approve, reject, request changes, defer.

Research needs no approval: it is the read-only work BAU already does by itself (Repo Scout
inspects in quarantine, the autopilot writes proposals). After that, each approval grants
one stage only:

  install    download and install into an isolated place (never the live system)
  integrate  connect it to the modules the proposal names
  activate   switch it on for real

An approval names the proposal's fingerprint (a SHA-256 of everything it presents). Any
change to the proposal makes a new fingerprint and voids every approval: a changed proposal is
asked again. Only a human decides (``by`` must be ``human:``); Jarvis, agents and processes
can only propose and record what really happened. A stage's result is recorded with its
evidence; nothing is "active" until the activation's own result passed. A failed stage stops
there with its rollback procedure. Every proposal, decision and result goes to the audit
chain, whose records are hash-linked, so an edited history shows.

Nothing in this module installs, downloads or runs anything: ``authorized`` is the check an
installer must pass first. Installing stays the coding task a person or coding agent does.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
import secrets
from pathlib import Path
from typing import Any

from .home import atomic_write_json, bau_home

KINDS = ("tool", "model", "module", "skill", "quantization", "facility")
STAGES = ("install", "integrate", "activate")
DECISIONS = ("approve", "reject", "changes", "defer", "disable")
DEFER_DAYS = 7

# Everything the owner must see before any approval: (field, what Jarvis must say).
FIELDS: tuple[tuple[str, str], ...] = (
    ("title", "What is being updated"),
    ("source_url", "Repository or page, exact https URL"),
    ("current_version", "What BAU runs now (or 'none')"),
    ("proposed_version", "Exact version, tag or commit proposed"),
    ("licence", "Licence and its restrictions"),
    ("purpose", "Why: the problem it solves"),
    ("overlap", "What Jarvis already has that does this"),
    ("benefits", "Expected improvements, and how they are measured"),
    ("architecture", "Modules and files that change"),
    ("dependencies", "New packages and services"),
    ("resources", "RAM, graphics memory, storage and CPU"),
    ("storage", "Where its files and models will live"),
    ("security", "Permissions, network and outside access"),
    ("data_access", "What information it can read or send"),
    ("cost", "Free, paid or ongoing costs"),
    ("implementation", "The steps, in order"),
    ("testing", "How success is verified"),
    ("acceptance", "The results that must pass"),
    ("failure_handling", "What happens when it fails"),
    ("rollback", "How the previous state comes back"),
)
MODEL_FIELDS: tuple[tuple[str, str], ...] = (
    ("model_size", "Size on disk"),
    ("quantization", "Quantization method"),
    ("speed", "Inference speed measured on this computer"),
    ("memory", "Memory it uses while answering"),
    ("benchmark", "Benchmark results compared with the model it replaces"),
)
FACILITY_FIELDS: tuple[tuple[str, str], ...] = (
    ("backend_service", "The real BAU service behind it"),
    ("interface", "The screens and controls"),
    ("manager_agent", "The agent folder that manages it"),
    ("staff_roles", "Workers and what each does"),
    ("procedures", "Operating procedures"),
    ("training", "Training: the skills its workers load"),
    ("data_events", "The real data and job events it shows"),
    ("monitoring", "Health and performance checks"),
)
TEXT_LIMIT = 3000


def required(kind: str) -> tuple[tuple[str, str], ...]:
    extra = MODEL_FIELDS if kind in ("model", "quantization") else \
        FACILITY_FIELDS if kind == "facility" else ()
    return FIELDS + extra


def _now() -> str:
    return dt.datetime.now(dt.UTC).isoformat(timespec="seconds")


def _dir(home: Path) -> Path:
    return home / "upgrades"


def _audit(home: Path, event: str, who: str, data: dict[str, Any]) -> None:
    from .audit import AuditLog
    AuditLog(home / "audit" / "chain.jsonl").append(f"upgrade.{event}", who, data)


def fingerprint(p: dict[str, Any]) -> str:
    """SHA-256 of everything the proposal presents: the approval is bound to it."""
    body = {k: p.get("presentation", {}).get(k, "") for k, _ in required(p["kind"])}
    return hashlib.sha256(json.dumps({"kind": p["kind"], **body}, sort_keys=True)
                          .encode()).hexdigest()


def problems(p: dict[str, Any]) -> list[str]:
    """What stops an approval: a missing field, a source that is not https, a licence the
    business may not use (the owner's rule, 2026-11-04: free open source only)."""
    from .autopilot import OK_LICENCES
    pres = p.get("presentation", {})
    out = [f"missing: {label} ({k})" for k, label in required(p["kind"])
           if not str(pres.get(k, "")).strip()]
    url = str(pres.get("source_url", "")).strip()
    if url and not url.startswith("https://"):
        out.append("source must be an exact https URL")
    lic = str(pres.get("licence", "")).strip()
    if lic and not OK_LICENCES.match(lic):
        out.append(f"licence {lic!r} does not allow free business use")
    return out


def load(home: Path, pid: str) -> dict[str, Any]:
    if not re.fullmatch(r"up_[0-9a-f]{8}", pid or ""):
        raise KeyError(f"no proposal {pid!r}")
    try:
        return json.loads((_dir(home) / f"{pid}.json").read_text())
    except (OSError, ValueError):
        raise KeyError(f"no proposal {pid!r}") from None


def _save(home: Path, p: dict[str, Any]) -> None:
    atomic_write_json(_dir(home) / f"{p['id']}.json", p)


def all_(home: Path | None = None) -> list[dict[str, Any]]:
    home = home or bau_home()
    out = []
    for f in sorted(_dir(home).glob("up_*.json")):
        try:
            out.append(json.loads(f.read_text()))
        except (OSError, ValueError):
            continue
    return sorted(out, key=lambda p: p.get("created", ""))


def propose(home: Path | None, fields: dict[str, Any], by: str,
            pid: str | None = None, origin: str = "") -> dict[str, Any]:
    """Jarvis (or anyone) writes or revises a proposal. A revision that changes what it
    presents voids every approval it had: the owner is asked again. ``origin`` names what
    made it (an autopilot task), so the same find is proposed once."""
    home = home or bau_home()
    if origin and not pid:
        same = next((p for p in all_(home) if p.get("origin") == origin), None)
        if same is not None:
            return same
    if pid:
        p = load(home, pid)
        if p["status"] in ("rejected", "active", "disabled"):
            raise ValueError(f"proposal {pid} is {p['status']}; propose a new one")
    else:
        kind = str(fields.get("kind", "")).strip()
        if kind not in KINDS:
            raise ValueError(f"kind must be one of {', '.join(KINDS)}")
        p = {"id": "up_" + secrets.token_hex(4), "kind": kind, "created": _now(),
             "proposed_by": by, "status": "proposed", "presentation": {}, "approvals": [],
             "history": [], "results": [], "origin": origin}
    names = {k for k, _ in required(p["kind"])}
    for k, v in fields.items():
        if k in names:
            p["presentation"][k] = (" ".join(str(v).split()) if k != "implementation"
                                    else str(v).strip())[:TEXT_LIMIT]
    before = p.get("fingerprint", "")
    p["fingerprint"] = fingerprint(p)
    p["problems"] = problems(p)
    if before and before != p["fingerprint"]:
        voided = [a["stage"] for a in p["approvals"] if a.get("valid", True)]
        for a in p["approvals"]:
            a["valid"] = False
        stage = _last_done(p)
        p["status"] = {"": "proposed", "install": "installed",
                       "integrate": "integrated"}.get(stage, "proposed")
        p["history"].append({"at": _now(), "by": by, "event": "revised",
                             "voided": voided})
    p["updated"] = _now()
    _save(home, p)
    _audit(home, "proposed" if not before else "revised", by,
           {"proposal": p["id"], "title": p["presentation"].get("title", ""),
            "fingerprint": p["fingerprint"], "problems": len(p["problems"])})
    return p


def _last_done(p: dict[str, Any]) -> str:
    done = [r["stage"] for r in p.get("results", []) if r.get("ok")
            and r.get("fingerprint") == p.get("fingerprint")]
    return done[-1] if done else ""


def next_stage(p: dict[str, Any]) -> str | None:
    """The stage an approval would grant now, or None when nothing can be approved."""
    return {"proposed": "install", "deferred": "install", "changes_requested": None,
            "installed": "integrate", "integrated": "activate"}.get(p["status"])


def decide(home: Path | None, pid: str, decision: str, by: str, shown: str,
           note: str = "") -> dict[str, Any]:
    """The owner's answer. ``shown`` is the fingerprint on the card he answered: an approval
    of anything else is refused, so he approves exactly what he read."""
    if not str(by).startswith("human:"):
        raise PermissionError("only the owner decides on an upgrade")
    home = home or bau_home()
    if decision not in DECISIONS:
        raise ValueError(f"decision must be one of {', '.join(DECISIONS)}")
    p = load(home, pid)
    if shown != p["fingerprint"]:
        raise PermissionError("the proposal changed since this card was made; read it again")
    note = " ".join(str(note or "").split())[:1000]
    if decision == "approve":
        if p["problems"]:
            raise PermissionError("not complete: " + "; ".join(p["problems"][:5]))
        stage = next_stage(p)
        if stage is None:
            raise ValueError(f"nothing to approve while it is {p['status']}")
        p["approvals"].append({"stage": stage, "fingerprint": p["fingerprint"], "by": by,
                               "at": _now(), "valid": True,
                               "scope": p["presentation"].get("architecture", ""),
                               "permissions": p["presentation"].get("security", "")})
        p["status"] = f"{stage}_approved"
    elif decision == "reject":
        p["status"] = "rejected"
    elif decision == "changes":
        if not note or note == "-":
            raise ValueError("say what should change")
        p["status"] = "changes_requested"
    elif decision == "defer":
        if p["status"] not in ("proposed", "changes_requested", "deferred"):
            raise ValueError(f"only a proposal not started yet can wait; it is {p['status']}")
        p["status"] = "deferred"
        p["deferred_until"] = (dt.datetime.now(dt.UTC) + dt.timedelta(days=DEFER_DAYS)
                               ).isoformat(timespec="seconds")
    elif decision == "disable":
        if p["status"] not in ("installed", "integrated", "active", "failed") \
                and not p["status"].endswith("_approved"):
            raise ValueError(f"nothing to stop while it is {p['status']}")
        p["status"] = "disabled"
    for a in p["approvals"]:                       # any answer but approve ends open grants
        if decision != "approve" and a.get("valid"):
            a["valid"] = False
    p["history"].append({"at": _now(), "by": by, "event": decision, "note": note,
                         "fingerprint": p["fingerprint"]})
    p["updated"] = _now()
    _save(home, p)
    _audit(home, "decided", by, {"proposal": pid, "decision": decision, "note": note,
                                 "fingerprint": p["fingerprint"], "status": p["status"]})
    return p


def authorized(home: Path | None, pid: str, stage: str) -> bool:
    """The check an installer must pass before it acts: an approval of this very stage, of
    the proposal as it is now, that is still valid and not used yet."""
    try:
        p = load(home or bau_home(), pid)
    except KeyError:
        return False
    return p["status"] == f"{stage}_approved" and any(
        a["stage"] == stage and a.get("valid") and a["fingerprint"] == p["fingerprint"]
        for a in p["approvals"])


def record(home: Path | None, pid: str, stage: str, ok: bool, evidence: str,
           by: str) -> dict[str, Any]:
    """What really happened at an approved stage, with its evidence (test output, the
    commit, the bench). Only after this does the status move on."""
    if stage not in STAGES:
        raise ValueError(f"stage must be one of {', '.join(STAGES)}")
    home = home or bau_home()
    evidence = str(evidence or "").strip()[:TEXT_LIMIT]
    if not evidence:
        raise ValueError("say what showed it: test output, commit, benchmark")
    if not authorized(home, pid, stage):
        raise PermissionError(f"{stage} is not approved for {pid} as it is now")
    p = load(home, pid)
    p["results"].append({"stage": stage, "ok": bool(ok), "evidence": evidence, "by": by,
                         "at": _now(), "fingerprint": p["fingerprint"]})
    for a in p["approvals"]:
        if a["stage"] == stage and a.get("valid"):
            a["used"] = _now()                     # one approval, one stage, one go
    if ok:
        p["status"] = {"install": "installed", "integrate": "integrated",
                       "activate": "active"}[stage]
    else:
        p["status"] = "failed"
        p["history"].append({"at": _now(), "by": by, "event": "rollback due",
                             "note": p["presentation"].get("rollback", "")})
    p["updated"] = _now()
    _save(home, p)
    _audit(home, "result", by, {"proposal": pid, "stage": stage, "ok": bool(ok),
                                "status": p["status"], "evidence": evidence[:300]})
    return p


def waiting(home: Path | None = None) -> list[dict[str, Any]]:
    """Proposals that need the owner now: each becomes one card."""
    now = _now()
    return [p for p in all_(home)
            if p["status"] in ("proposed", "installed", "integrated", "failed")
            or (p["status"] == "deferred" and p.get("deferred_until", "") <= now)]


def presentation(p: dict[str, Any]) -> str:
    """The card's text: every field, in order, then what an approval would grant."""
    pres = p.get("presentation", {})
    lines = [f"JARVIS UPDATE CENTER · {p['status'].replace('_', ' ')}",
             f"{pres.get('title') or '(no title)'} · {p['kind']} · {p['id']}",
             f"Proposed by {p.get('proposed_by', '?')} · fingerprint {p['fingerprint'][:12]}",
             ""]
    for k, label in required(p["kind"]):
        lines.append(f"{label}: {pres.get(k) or '— missing —'}")
    lines.append("")
    if p["problems"]:
        lines.append("Cannot be approved yet: " + "; ".join(p["problems"][:6]))
    elif next_stage(p):
        lines.append(f"Approve grants one stage only: {next_stage(p)}. "
                     "Nothing else is allowed by it.")
    if p.get("results"):
        r = p["results"][-1]
        lines.append(f"Last result: {r['stage']} {'passed' if r['ok'] else 'FAILED'}: "
                     f"{r['evidence'][:300]}")
    if p["status"] == "failed":
        lines.append(f"Roll back: {pres.get('rollback', '')}")
    lines.append("No answer means nothing is installed.")
    return "\n".join(lines)


def card_form(p: dict[str, Any]) -> dict[str, Any]:
    """The card's choices: approve only when complete and a stage is next."""
    opts = []
    if not p["problems"] and next_stage(p):
        opts.append(["approve", f"Approve {next_stage(p)}"])
    opts.append(["reject", "Reject"])
    opts.append(["changes", "Request changes"])
    if p["status"] in ("proposed", "deferred"):
        opts.append(["defer", "Defer a week"])
    if p["status"] in ("installed", "integrated", "failed"):
        opts.append(["disable", "Stop and roll back"])
    return {"fields": [{"name": "decision", "label": "Your decision", "options": opts},
                       {"name": "note", "label": "Note (what to change, or why)",
                        "type": "text", "value": "-"}]}
