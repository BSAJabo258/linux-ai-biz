"""Session watch (`bau session watch`, the owner's ask 2026-12-30: "noticing on its own when a
live session starts and ends"): Jarvis watches the folders the owner's recorder writes to
(OBS, Streamlabs, a capture card's program) and turns each finished recording into a session
job (sessions.py) without anyone adding it by hand.

How a session is seen, from the file alone, so it works with any recorder:

- **started** - a new video file appears in a watched folder (state ``LIVE``, with the time it
  was first seen);
- **ended** - the file has not grown for ``settle`` seconds (90 by default; a recorder that
  pauses longer than that should get a longer settle). Then the recording is copied into a
  job, the job runs to REVIEW and the file is marked ``ADDED`` with its job id. A file that
  vanished before it settled is ``GONE``.

Files already in the folder when it is added are old recordings: marked ``EXISTING`` and never
touched (add one by hand with `bau session add`). A recorder that remuxes (OBS's MKV then MP4)
leaves two files of one session: the MP4 is kept and the other is ``SAME_SESSION``.

Consent: a session's people must have agreed to be recorded and clipped. The owner says so
once per folder (``--consent``: "everyone recorded into this folder for this creator has
agreed"), with his name and the time; every job made from the folder carries that record. A
folder added without it is refused. Only the owner adds or removes a folder. Nothing here
posts anything: the job waits at REVIEW for the owner's card.

State: ``BAU_HOME/sessions/watch.json``. Jarvis runs ``watch`` in a background thread while he
runs (he runs as the owner's login, so he can read the owner's recordings folder).
"""

from __future__ import annotations

import datetime as dt
import json
import secrets
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from . import sessions
from .audit import AuditLog
from .home import atomic_write_json, bau_home

SETTLE_S = 90
WATCH_EVERY_S = 30
PREFER = (".mp4", ".mov", ".mkv", ".webm", ".flv", ".ts")     # kept when one session has two


class WatchError(ValueError):
    pass


def _path(home: Path) -> Path:
    return home / "sessions" / "watch.json"


def _now() -> float:
    return time.time()


def _iso(t: float) -> str:
    return dt.datetime.fromtimestamp(t, dt.UTC).isoformat(timespec="seconds")


def load(home: Path) -> dict[str, Any]:
    try:
        return json.loads(_path(home).read_text())
    except (OSError, ValueError):
        return {"folders": [], "files": {}}


def _save(home: Path, state: dict[str, Any]) -> None:
    _path(home).parent.mkdir(parents=True, exist_ok=True)
    atomic_write_json(_path(home), state)


def _audit(home: Path) -> AuditLog:
    return AuditLog(home / "audit" / "chain.jsonl")


def _videos(folder: Path) -> list[Path]:
    try:
        return sorted(p for p in folder.iterdir() if p.is_file() and not p.name.startswith(".")
                      and p.suffix.lower() in sessions.VIDEO_TYPES)
    except OSError:
        return []


def add_folder(home: Path, folder: Path, creator: str, by: str, consent: bool,
               ai_made: bool = False, seconds: int = 30, count: int = 3,
               settle: int = SETTLE_S, now: float | None = None) -> dict[str, Any]:
    if not by.startswith("human:"):
        raise PermissionError("only the owner adds a folder to watch")
    if not consent:
        raise WatchError("say that everyone recorded into this folder for this creator agreed "
                         "to being clipped (--consent)")
    folder = folder.expanduser().resolve()
    if not folder.is_dir():
        raise WatchError(f"not a folder: {folder}")
    if not creator.strip():
        raise WatchError("name the creator (--creator)")
    if not 5 <= seconds <= 180 or not 1 <= count <= sessions.MAX_CLIPS:
        raise WatchError(f"clips are 5 to 180 seconds, 1 to {sessions.MAX_CLIPS} of them")
    if not 15 <= settle <= 3600:
        raise WatchError("settle is 15 to 3600 seconds")
    state = load(home)
    if any(f["folder"] == str(folder) for f in state["folders"]):
        raise WatchError(f"{folder} is already watched: bau session watch list")
    t = _now() if now is None else now
    rec = {"id": "sw_" + secrets.token_hex(3), "folder": str(folder), "creator": creator.strip(),
           "ai_made": bool(ai_made), "seconds": seconds, "count": count, "settle": settle,
           "consent": {"by": by, "at": _iso(t),
                       "said": "everyone recorded into this folder for this creator agreed to "
                               "being recorded and clipped"}}
    state["folders"].append(rec)
    for p in _videos(folder):                       # old recordings: never touched
        state["files"][str(p)] = {"folder": rec["id"], "state": "EXISTING", "seen": _iso(t)}
    _save(home, state)
    _audit(home).append("session.watch_added", by, {"folder": rec["id"], "path": str(folder),
                                                     "creator": rec["creator"]})
    return rec


def remove_folder(home: Path, folder_id: str, by: str) -> dict[str, Any]:
    if not by.startswith("human:"):
        raise PermissionError("only the owner stops watching a folder")
    state = load(home)
    keep = [f for f in state["folders"] if f["id"] != folder_id]
    if len(keep) == len(state["folders"]):
        raise WatchError(f"no watched folder {folder_id!r}: bau session watch list")
    state["folders"] = keep
    _save(home, state)
    _audit(home).append("session.watch_removed", by, {"folder": folder_id})
    return {"removed": folder_id}


def _twin_done(state: dict[str, Any], p: Path) -> bool:
    """Another format of the same recording (same name, other extension) was already made into
    a job, or is a better-kept format that is still being written."""
    for other, rec in state["files"].items():
        o = Path(other)
        if o == p or o.parent != p.parent or o.stem != p.stem:
            continue
        if rec["state"] == "ADDED":
            return True
        if rec["state"] == "LIVE" and PREFER.index(o.suffix.lower()) < PREFER.index(
                p.suffix.lower()):
            return True
    return False


def tick(home: Path | None = None, now: float | None = None, run: Any = None,
         listen: Callable[[bytes], str] | None = None) -> dict[str, Any]:
    """One look at every watched folder. Returns what started, ended and failed this time."""
    home = home or bau_home()
    state = load(home)
    t = _now() if now is None else now
    out: dict[str, Any] = {"live": [], "ended": [], "errors": []}
    by_id = {f["id"]: f for f in state["folders"]}
    for f in state["folders"]:
        for p in _videos(Path(f["folder"])):
            key = str(p)
            try:
                size = p.stat().st_size
            except OSError:
                continue
            rec = state["files"].get(key)
            if rec is None:
                rec = state["files"][key] = {"folder": f["id"], "state": "LIVE", "size": size,
                                             "first_seen": _iso(t), "changed": t}
                _audit(home).append("session.live", "process:session-watch",
                                    {"folder": f["id"], "file": p.name})
            if rec["state"] != "LIVE":
                continue
            if size != rec["size"]:
                rec["size"], rec["changed"] = size, t
            if t - rec["changed"] < f["settle"]:
                out["live"].append({"file": key, "creator": f["creator"],
                                    "since": rec["first_seen"], "bytes": size})
    for key, rec in state["files"].items():
        if rec["state"] != "LIVE":
            continue
        f = by_id.get(rec["folder"])
        p = Path(key)
        if f is None:                                # the owner stopped watching it
            rec["state"] = "UNWATCHED"
            continue
        if not p.is_file():
            rec["state"] = "GONE"
            continue
        if t - rec["changed"] < f["settle"]:
            continue
        if _twin_done(state, p):
            rec["state"] = "SAME_SESSION"
            continue
        rec["ended"] = _iso(t)
        try:
            job = sessions.add(home, p, f["creator"], "process:session-watch", True,
                               started_at=rec["first_seen"], ended_at=rec["ended"],
                               seconds=f["seconds"], count=f["count"], ai_made=f["ai_made"],
                               consent_record=f["consent"])
            rec["state"], rec["job"] = "ADDED", job["job_id"]
            out["ended"].append({"file": key, "job": job["job_id"], "creator": f["creator"]})
        except (sessions.SessionError, OSError) as e:
            rec["state"], rec["error"] = "FAILED", str(e)[:300]
            out["errors"].append({"file": key, "error": rec["error"]})
            continue
        _save(home, state)                           # the job exists before its long run
        try:
            kw = {"listen": listen} if listen else {}
            if run is not None:
                kw["run"] = run
            sessions.run_job(home, job["job_id"], "process:session-watch", **kw)
        except Exception as e:  # noqa: BLE001  the job keeps the step and error; say it here
            out["errors"].append({"file": key, "job": job["job_id"], "error": str(e)[:300]})
    _save(home, state)
    return out


def status(home: Path | None = None) -> dict[str, Any]:
    home = home or bau_home()
    state = load(home)
    return {"folders": state["folders"],
            "live": [{"file": k, "since": r["first_seen"]} for k, r in state["files"].items()
                     if r["state"] == "LIVE"],
            "recent": sorted(({"file": k, **{x: r.get(x) for x in ("state", "job", "ended",
                                                                   "error")}}
                              for k, r in state["files"].items()
                              if r["state"] in ("ADDED", "FAILED", "GONE", "SAME_SESSION")),
                             key=lambda r: r.get("ended") or "", reverse=True)[:10]}


def watch(home: Path | None = None, every: int = WATCH_EVERY_S, sleep: Any = None,
          runs: int | None = None) -> None:
    """Jarvis's background loop: one look every half minute while he runs."""
    sleep = sleep or time.sleep
    n = 0
    while runs is None or n < runs:
        n += 1
        try:
            if load(home or bau_home())["folders"]:
                tick(home)
        except Exception:  # noqa: BLE001 - a folder on a drive that is unplugged: next time
            pass
        sleep(every)
