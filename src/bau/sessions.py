"""Session to clips (`bau session`, the owner's ask 2026-12-30: "a live stream is a source of
future content"): one recording of a creator's session becomes a production job that makes
short vertical clips of its best moments and one stitched highlight reel.

A job lives in ``BAU_HOME/sessions/<job_id>/``: ``job.json`` (the record), ``source.<ext>``
(the recording, copied once and never changed: its SHA-256 is checked before every step),
``clips/`` and ``highlight.mp4``. The same recording added twice is the same job. Each step is
saved when it finishes, so a job that failed or was stopped carries on from where it stopped;
a failure is recorded with its step and never touches the source.

Steps: ``analyze`` (the loudness of every second, ffmpeg's own meter, as clips.py does),
``moments`` (the loudest moments, each far from the others), ``clips`` (one vertical
1080x1920 clip per moment, clips.render), ``highlight`` (the clips joined in order into one
reel), ``words`` (what is said in each clip, from the local Whisper on 127.0.0.1:8767 when it
answers; a clip without words is said, not invented), ``versions`` (each clip in 9:16, 16:9
and 1:1 with its captions, the creator's branding and the AI label burned in:
session_media.py). Then the job waits for the owner's
review (status REVIEW): nothing here posts anything.

Only recordings the owner adds, from his own computer; nothing is downloaded. The session's
people must have agreed to be recorded and clipped: the owner says so when adding it
(``--consent``), and a job without it is refused. A session of an AI-generated creator is added
with ``--ai-made``, and its clips carry the AI label wherever they go.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import secrets
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

from . import clips
from .audit import AuditLog
from .home import atomic_write_json

Run = Callable[..., subprocess.CompletedProcess]
STEPS = ("analyze", "moments", "clips", "highlight", "words", "versions")
VIDEO_TYPES = {".mp4", ".mov", ".mkv", ".webm", ".flv", ".ts"}
MAX_CLIPS = 20


class SessionError(ValueError):
    pass


def _dir(home: Path) -> Path:
    return home / "sessions"


def _now() -> str:
    return dt.datetime.now(dt.UTC).isoformat(timespec="seconds")


def _sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _audit(home: Path) -> AuditLog:
    return AuditLog(home / "audit" / "chain.jsonl")


def _save(home: Path, job: dict[str, Any]) -> None:
    job["updated_at"] = _now()
    atomic_write_json(_dir(home) / job["job_id"] / "job.json", job)


def get(home: Path, job_id: str) -> dict[str, Any]:
    p = _dir(home) / job_id / "job.json"
    if not p.is_file() or "/" in job_id or job_id.startswith("."):
        raise SessionError(f"no session job {job_id!r}: bau session list")
    return json.loads(p.read_text())


def jobs(home: Path) -> list[dict[str, Any]]:
    out = []
    for p in sorted(_dir(home).glob("*/job.json")):
        try:
            out.append(json.loads(p.read_text()))
        except ValueError:
            continue
    return sorted(out, key=lambda j: j.get("ingested_at", ""), reverse=True)


def add(home: Path, src: Path, creator: str, by: str, consent: bool,
        started_at: str | None = None, seconds: int = 30, count: int = 3,
        ai_made: bool = False, ended_at: str | None = None,
        consent_record: dict[str, Any] | None = None) -> dict[str, Any]:
    """Copy one recording into a new job (or return the job that already has it).
    ``ai_made``: the creator or the footage is AI-generated (a virtual creator such as one made
    with `bau creator`), so every clip is labeled as AI-made wherever it is posted.
    ``consent_record``: who said the people agreed, and when (session_watch passes the owner's
    standing word for the folder); by default the one adding it, now."""
    if not consent:
        raise SessionError("say that everyone in the recording agreed to it being clipped "
                           "(--consent)")
    src = src.expanduser().resolve()
    if not src.is_file() or src.suffix.lower() not in VIDEO_TYPES:
        raise SessionError(f"not a video file: {src} ({', '.join(sorted(VIDEO_TYPES))})")
    if not creator.strip():
        raise SessionError("name the creator (--creator)")
    if not 5 <= seconds <= 180 or not 1 <= count <= MAX_CLIPS:
        raise SessionError(f"clips are 5 to 180 seconds, 1 to {MAX_CLIPS} of them")
    sha = _sha256(src)
    for j in jobs(home):
        if j["source"]["sha256"] == sha:
            return j                                 # the same recording: the same job
    job_id = "ss_" + secrets.token_hex(5)
    d = _dir(home) / job_id
    d.mkdir(parents=True)
    dest = d / f"source{src.suffix.lower()}"
    shutil.copy2(src, dest)
    if _sha256(dest) != sha:
        shutil.rmtree(d)
        raise SessionError("the copy of the recording does not match it: nothing was kept")
    job = {"job_id": job_id, "creator": creator.strip(), "added_by": by, "consent": True,
           "consent_record": consent_record or {"by": by, "at": _now(), "said": "--consent"},
           "ai_made": bool(ai_made),
           "source": {"name": src.name, "file": str(dest.relative_to(home)), "sha256": sha,
                      "bytes": dest.stat().st_size},
           "started_at": started_at, "ended_at": ended_at, "ingested_at": _now(),
           "seconds": seconds, "count": count,
           "status": "NEW", "done": [], "errors": [], "retries": 0, "outputs": {}}
    _save(home, job)
    _audit(home).append("session.added", by, {"job": job_id, "creator": job["creator"],
                                               "sha256": sha})
    return job


def _source(home: Path, job: dict[str, Any]) -> Path:
    p = home / job["source"]["file"]
    if not p.is_file() or _sha256(p) != job["source"]["sha256"]:
        raise SessionError("the job's recording is missing or changed: it is never edited, "
                           "so the job stops here")
    return p


def _join(paths: list[Path], out: Path, run: Run) -> None:
    """The clips one after another (they share size and codecs, clips.render makes them)."""
    lst = out.with_suffix(".txt")
    lst.write_text("".join(f"file '{p.as_posix()}'\n" for p in paths))
    r = run(["ffmpeg", "-hide_banner", "-nostats", "-y", "-f", "concat", "-safe", "0",
             "-i", str(lst), "-c", "copy", "-movflags", "+faststart", str(out)],
            capture_output=True, text=True, timeout=1800)
    lst.unlink(missing_ok=True)
    if r.returncode != 0 or not out.is_file():
        raise SessionError("ffmpeg could not join the clips: " + (r.stderr or "")[-300:])


def _words(clip: Path, run: Run, listen: Callable[[bytes], str]) -> str:
    wav = clip.with_suffix(".wav")
    r = run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-i", str(clip), "-vn",
             "-ac", "1", "-ar", "16000", str(wav)], capture_output=True, text=True, timeout=300)
    if r.returncode != 0 or not wav.is_file():
        raise SessionError("ffmpeg could not take the clip's sound")
    try:
        return listen(wav.read_bytes()).strip()
    finally:
        wav.unlink(missing_ok=True)


def _default_listen(wav: bytes) -> str:
    from .watch import _listen
    return _listen(wav)


def _versions(home: Path, job: dict[str, Any], src: Path, run: Run) -> None:
    """Each clip in 9:16, 16:9 and 1:1 with its captions, the creator's branding and, for an
    AI-made session, the AI label burned in (session_media.py)."""
    from . import session_media as M
    d = _dir(home) / job["job_id"]
    (d / "versions").mkdir(exist_ok=True)
    levels = [tuple(x) for x in json.loads((d / "levels.json").read_text())]
    prof = M.profile(home, job["creator"])
    logo = home / prof["logo"] if prof.get("logo") else None
    if logo is not None and not logo.is_file():
        logo = None
    for n, c in enumerate(job["outputs"]["clips"], 1):
        seconds = c["end"] - c["start"]
        if c.get("segments"):                 # timed by the speech itself
            caps = [(s["start"], s["end"], s["text"]) for s in c["segments"]]
            c["captions_timing"] = "speech"
        else:
            caps = M.timed_by_sound(M.lines(c.get("words") or ""), levels, c["start"],
                                    c["end"])
            c["captions_timing"] = "sound" if caps else "no words"
        c["versions"] = {}
        for shape in M.SHAPES:
            tag = shape.replace(":", "x")
            script = d / "versions" / f"clip_{n:02d}_{tag}.ass"
            script.write_text(M.ass(shape, caps, seconds, handle=prof.get("handle", ""),
                                    ai_label=bool(job.get("ai_made")),
                                    color=prof.get("color", "#000000")))
            out = d / "versions" / f"clip_{n:02d}_{tag}.mp4"
            M.render(src, out, shape, c["start"], seconds, script, logo, run)
            c["versions"][shape] = {"file": str(out.relative_to(home)), "sha256": _sha256(out),
                                    "captions": len(caps), "ai_label": bool(job.get("ai_made")),
                                    "handle": prof.get("handle", "")}


def run_job(home: Path, job_id: str, by: str, run: Run = subprocess.run,
            listen: Callable[[bytes], str] | None = None) -> dict[str, Any]:
    """Do every step not done yet, in order, saving after each. A failure is recorded on the
    job (step, error, time) and raised; running again carries on from that step."""
    job = get(home, job_id)
    if job["status"] in ("QUEUED", "POSTED", "DROPPED") or (
            job["status"] == "REVIEW" and all(s in job["done"] for s in STEPS)):
        return job                    # a job made before a new step was added gets that step
    d = _dir(home) / job_id
    if job["errors"]:
        job["retries"] += 1
    job["status"] = "RUNNING"
    _save(home, job)
    step = ""
    try:
        for step in STEPS:
            if step in job["done"]:
                continue
            src = _source(home, job)
            if step == "analyze":
                levels = clips.loudness(src, run)
                if not levels:
                    raise SessionError("the recording has no sound to find moments in")
                atomic_write_json(d / "levels.json", levels)
            elif step == "moments":
                levels = [tuple(x) for x in json.loads((d / "levels.json").read_text())]
                found = clips.moments(levels, job["seconds"], job["count"], skip=0.0)
                if not found:
                    raise SessionError("no moment found: the recording is shorter than a clip")
                job["outputs"]["moments"] = [list(m) for m in found]
            elif step == "clips":
                (d / "clips").mkdir(exist_ok=True)
                made = []
                for n, (start, end) in enumerate(job["outputs"]["moments"], 1):
                    out = d / "clips" / f"clip_{n:02d}.mp4"
                    clips.render(src, out, end - start, None, run, skip=start)
                    made.append({"file": str(out.relative_to(home)), "start": start,
                                 "end": end, "seconds": round(clips.duration(out, run), 1),
                                 "sha256": _sha256(out), "shape": "9:16"})
                job["outputs"]["clips"] = made
            elif step == "highlight":
                parts = [home / c["file"] for c in job["outputs"]["clips"]]
                out = d / "highlight.mp4"
                _join(parts, out, run)
                job["outputs"]["highlight"] = {
                    "file": str(out.relative_to(home)), "sha256": _sha256(out),
                    "seconds": round(clips.duration(out, run), 1), "shape": "9:16"}
            elif step == "words":
                hear = listen or _default_listen
                for c in job["outputs"]["clips"]:
                    try:
                        c["words"] = _words(home / c["file"], run, hear)
                        c["words_from"] = "local Whisper" if c["words"] else "no speech heard"
                    except Exception as e:  # noqa: BLE001  the words are optional; say why
                        c["words"], c["words_from"] = "", f"not available: {str(e)[:120]}"
            elif step == "versions":
                _versions(home, job, src, run)
            job["done"].append(step)
            _save(home, job)
    except Exception as e:
        job["status"] = "FAILED"
        job["errors"].append({"step": step, "error": str(e)[:500], "at": _now()})
        _save(home, job)
        _audit(home).append("session.failed", by, {"job": job_id, "step": step})
        raise
    job["status"] = "REVIEW"
    _save(home, job)
    _audit(home).append("session.ready", by, {"job": job_id,
                                               "clips": len(job["outputs"]["clips"])})
    return job


def queue(home: Path, job_id: str, platforms: list[str], by: str, title: str,
          description: str = "", hub: Any = None, engine: Any = None) -> dict[str, Any]:
    """The owner sends a reviewed job's clips to the publishing hub's queues (YouTube Shorts,
    TikTok). Nothing posts here: each platform's own card and the owner's Accept do that.
    Each clip is copied once into BAU_HOME/artifacts/media (the queues read only from there),
    with the job's AI label."""
    from .publishing import Hub
    if not by.startswith("human:"):
        raise PermissionError("only the owner sends a session's clips on")
    job = get(home, job_id)
    if job["status"] not in ("REVIEW", "QUEUED"):
        raise SessionError(f"job {job_id} is {job['status']}: run it to REVIEW first")
    if not title.strip():
        raise SessionError("give the clips a title (--title)")
    hub = hub or Hub(home)
    media = home / "artifacts" / "media"
    media.mkdir(parents=True, exist_ok=True)
    sent = job["outputs"].setdefault("queued", [])
    already = {(q["clip"], q["platform"]) for q in sent}
    clip_list = job["outputs"]["clips"]
    for n, c in enumerate(clip_list, 1):
        todo = [p for p in platforms if (c["file"], p) not in already]
        if not todo:
            continue
        copy = media / f"{job_id}_clip_{n:02d}.mp4"
        best = (c.get("versions") or {}).get("9:16", {}).get("file") or c["file"]
        if not copy.exists():
            shutil.copy2(home / best, copy)   # the captioned, branded vertical one when made
        name = title.strip() if len(clip_list) == 1 else f"{title.strip()} ({n}/{len(clip_list)})"
        words = (description or c.get("words") or "").strip()
        for r in hub.queue(copy, todo, by, title=name, description=words,
                           is_aigc=bool(job.get("ai_made")) or None, engine=engine):
            sent.append({"clip": c["file"], "platform": r["platform"],
                         "item_id": r.get("item_id"), "ok": r.get("ok", True),
                         "problems": r.get("problems", [])})
    job["status"] = "QUEUED"
    _save(home, job)
    _audit(home).append("session.queued", by, {"job": job_id, "platforms": platforms})
    return job


# ---------------------------------------------------------------- the session's one card
# Where a session's clips can go from its card. Platforms whose own rules ask for their own
# confirmation screen (TikTok: privacy from the account, commercial disclosure) are queued by
# the session's Accept and then posted from their own card.
CARD_PLATFORMS = {"youtube": "YouTube Shorts", "tiktok": "TikTok",
                  "instagram": "Instagram Reels", "facebook": "Facebook Page Reels"}
POSTS_ON_ACCEPT = ("youtube", "instagram", "facebook")


def card_fields() -> list[dict[str, Any]]:
    """One yes/no answer per platform (no default), so any mix can be picked."""
    return [{"name": f"to_{n}", "label": f"Post to {label}?",
             "options": [["yes", "Yes"], ["no", "No"]]} for n, label in CARD_PLATFORMS.items()]


def picked(choices: dict[str, Any]) -> list[str]:
    return [n for n in CARD_PLATFORMS if choices.get(f"to_{n}") == "yes"]


def card_summary(home: Path, job: dict[str, Any]) -> str:
    cl = job["outputs"].get("clips") or []
    lines = [f"Session by {job['creator']}: {len(cl)} clips ready"
             + (f" (from {job['started_at']})" if job.get("started_at") else "") + "."]
    for n, c in enumerate(cl, 1):
        said = (c.get("words") or "").strip()
        v = c.get("versions") or {}
        lines.append(f"{n}. {c['seconds']:.0f} s at {int(c['start'] // 60)}:"
                     f"{int(c['start'] % 60):02d}"
                     + (f" - \"{said[:80]}{'...' if len(said) > 80 else ''}\"" if said else
                        " - no words heard")
                     + (f" [{', '.join(v)}]" if v else ""))
    if job["outputs"].get("highlight"):
        lines.append(f"Highlight reel: {job['outputs']['highlight']['seconds']:.0f} s.")
    lines.append("AI-made label: " + ("ON everywhere (and burned in)" if job.get("ai_made")
                                      else "off (a person's own session)"))
    lines.append("\nAccept: the captioned vertical clips go up now where you say yes on YouTube "
                 "Shorts, Instagram Reels and your Facebook Page (public there), one after "
                 "another, stopping at the first failure; TikTok gets them in its queue: ask "
                 "Jarvis to post them and TikTok's own card asks its choices. Not now: they keep "
                 "waiting; asked again later.")
    return "\n".join(lines)


def card_preview(home: Path, job: dict[str, Any]) -> str | None:
    cl = job["outputs"].get("clips") or []
    if not cl:
        return None
    f = (cl[0].get("versions") or {}).get("9:16", {}).get("file") or cl[0]["file"]
    return str(home / f)


def publish(home: Path, job_id: str, platforms: list[str], by: str, title: str,
            privacy: str, hub: Any = None, engine: Any = None) -> dict[str, Any]:
    """The owner's Accept on the session card: queue every clip for each picked platform, then
    post the YouTube ones at once with his privacy choice (stops at the first failure; what is
    left stays queued with its own card). Others wait on their own cards."""
    from .publishing import Hub
    from .youtube import PRIVACY
    if not by.startswith("human:"):
        raise PermissionError("only the owner sends a session's clips out")
    bad = [p for p in platforms if p not in CARD_PLATFORMS]
    if not platforms or bad:
        raise SessionError(f"pick where they go: {', '.join(CARD_PLATFORMS)}")
    if "youtube" in platforms and privacy not in PRIVACY:
        raise SessionError("choose who sees them on YouTube")
    if any(p == "facebook" for p in platforms):
        long = [c for c in get(home, job_id)["outputs"].get("clips") or []
                if not 3 <= c["seconds"] <= 90]
        if long:
            raise SessionError("Facebook reels are 3 to 90 seconds; "
                               f"{len(long)} clip(s) here are not: leave Facebook out")
    hub = hub or Hub(home)
    if engine is None and any(p not in POSTS_ON_ACCEPT for p in platforms):
        from .policy import PolicyEngine  # TikTok's queue runs the policy gate on each clip
        from .regulations import Registry
        engine = PolicyEngine.load(Registry.load())
    job = queue(home, job_id, platforms, by, title, hub=hub, engine=engine)
    posted, stopped = [], None
    for q in job["outputs"]["queued"]:
        if q["platform"] not in POSTS_ON_ACCEPT or q.get("posted") or not q.get("item_id"):
            continue
        r = hub.adapter(q["platform"]).post(q["item_id"], {"privacy": privacy}, by)
        if r.get("status") != "POSTED":
            stopped = f"{q['clip']}: {r.get('error') or r.get('status')}"[:300]
            break
        res = r.get("result") or {}
        q["posted"] = res.get("url") or True
        q["result"] = {k: v for k, v in res.items()
                       if k in ("id", "url", "media_id", "video_id", "post_id", "ai_label",
                                "ai_label_sent", "warning")}
        posted.append({"platform": q["platform"], "clip": q["clip"], "url": q["posted"],
                       "warning": (r.get("result") or {}).get("warning")})
    waiting = [q for q in job["outputs"]["queued"] if not q.get("posted")]
    job["status"] = "POSTED" if not waiting else "QUEUED"
    _save(home, job)
    _audit(home).append("session.published", by, {"job": job_id, "posted": len(posted),
                                                   "waiting": len(waiting)})
    return {"job": job_id, "posted": posted, "stopped": stopped,
            "waiting": [{"platform": q["platform"], "clip": q["clip"]} for q in waiting]}


# ---------------------------------------------------------------- results back
RESULTS_EVERY_H = 6
NOT_READ = {"instagram": "not read yet: BAU does not read Instagram views",
            "facebook": "not read yet: BAU does not read Facebook views",
            "tiktok": "not read here (TikTok's own queue keeps its numbers)"}


def refresh_results(home: Path, youtube: Any = None, now: Any = None,
                    force: bool = False) -> dict[str, Any]:
    """Views, likes and comments of every posted session clip, as each platform reports them
    now, written on the job with the time read (data.sessions and bau money show them).
    YouTube only for now; other platforms say plainly that they are not read."""
    import datetime as dtm
    t = now or dtm.datetime.now(dtm.UTC)
    posted = []
    for j in jobs(home):
        for q in (j.get("outputs") or {}).get("queued") or []:
            if q.get("posted"):
                posted.append((j, q))
    if not posted:
        return {"read": 0, "note": "no posted session clips yet"}
    stamp = t.isoformat(timespec="seconds")
    due = [(j, q) for j, q in posted if force or not (q.get("results") or {}).get("read_at")
           or dtm.datetime.fromisoformat(q["results"]["read_at"]) <= t - dtm.timedelta(
               hours=RESULTS_EVERY_H)]
    out: dict[str, Any] = {"read": 0, "problems": []}
    yt = [(j, q) for j, q in due if q["platform"] == "youtube" and (q.get("result") or {}).get(
        "id")]
    if yt:
        if youtube is None:
            from .youtube import YouTubeClient
            youtube = YouTubeClient(home)
        try:
            got = youtube.stats([q["result"]["id"] for _, q in yt])
        except Exception as e:  # noqa: BLE001  said, and tried again next time
            got = None
            out["problems"].append(f"YouTube: {str(e)[:200]}")
        if got is not None:
            for _, q in yt:
                r = got.get(q["result"]["id"])
                q["results"] = ({**r, "read_at": stamp, "from": "YouTube"} if r is not None
                                else {"read_at": stamp, "note": "YouTube no longer shows it "
                                      "(removed or private)"})
                out["read"] += r is not None
    for _, q in due:
        if q["platform"] in NOT_READ and not q.get("results"):
            q["results"] = {"note": NOT_READ[q["platform"]]}
    for j in {id(j): j for j, _ in due}.values():
        _save(home, j)
    return out


def results_summary(home: Path) -> dict[str, Any]:
    """For bau money: sessions, clips posted per platform and the views last read."""
    per: dict[str, dict[str, Any]] = {}
    sessions_n = 0
    for j in jobs(home):
        sessions_n += 1
        for q in (j.get("outputs") or {}).get("queued") or []:
            if not q.get("posted"):
                continue
            p = per.setdefault(q["platform"], {"posted": 0, "views": 0, "read": 0,
                                               "last_read": None})
            p["posted"] += 1
            r = q.get("results") or {}
            if "views" in r:
                p["views"] += r["views"]
                p["read"] += 1
                p["last_read"] = max(p["last_read"] or "", r["read_at"])
    return {"sessions": sessions_n, "platforms": per}
