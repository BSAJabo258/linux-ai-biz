"""Clips for paid clipping campaigns (the owner's ask, 2026-11-24: GTA 6 clips "making a bunch
of money"). See docs/CLIPS.md.

How the money works (read 2026-11-24 on contentrewards.com): a streamer or brand funds a
campaign; clippers post short clips of that campaign's own footage to TikTok, Instagram Reels or
YouTube Shorts and are paid per 1,000 verified views from the campaign's budget ($0.50 to $1.50
per 1,000 on the GTA 6 campaigns that day, with a cap per clip). The brief names the only footage
allowed ("Only use KreekCraft's official GTA 6 livestreams and stream replays"), a caption and
hashtags every clip must carry, sometimes an overlay, and forbids "Stolen clips, reuploads,
fabricated context, fake reactions, and misleading titles". A clip is paid only if its link is
submitted in the campaign within 30 minutes of posting, from an account connected there
(help.contentrewards.com: "Connect your social accounts"; contentrewards.com/articles/
get-paid-to-clip-videos). Content Rewards showed no way for software to submit.

Why campaigns and not BAU's own GTA channel: Rockstar's policy (support.rockstargames.com,
"Policy on posting copyrighted Rockstar Games material", updated 2025-01-10) allows fans'
gameplay footage for non-commercial use only ("'Non-commercial' means that you don't make money
through the game footage you post") and takes down pre-release footage and cheating or exploit
videos; YouTube's reused-content policy keeps clip compilations "with little or no narrative"
out of ad money. A campaign pays from the streamer's own budget for clips of his own streams.

What runs by itself (the autopilot, `tick`): for each campaign the owner added, the newest
stream from the brief's own channels; its sound only, to find the loudest moments; just those
minutes of video; a vertical 1080x1920 clip each, with the campaign's overlay. Every clip waits
on a card: the owner picks the privacy and answers made-for-kids, Accept uploads it to YouTube
Shorts and the card gives the campaign link to submit it within 30 minutes. Nothing is posted
without that Accept: an unsubmitted clip earns nothing.

Two engines cut the clip; the owner picks one per campaign. "loudness" (the default) is the
above: the clip is the loudest seconds as they are. "chopify" (MIT, github.com/mehbul/chopify,
read 2026-12-18) downloads three minutes around each loud moment instead and lets chopify, a
local program, pick the best sentence-bounded clip inside them, follow the streamer's face in the
vertical crop and burn in word-by-word captions from its own speech-to-text. It runs from its
own folder (BAU_CHOPIFY_DIR, /opt/bau-tools/chopify or BAU_HOME/tools/chopify) with its models
already there: it gets only the downloaded minutes as a local file, never a link, never BAU's
keys, and no model download (HF_HUB_OFFLINE, its models folder set, its face model copied in).
When it is not ready or finds nothing, the loudness cut is made instead and the card and the
audit chain say which engine cut each clip. Either way the clip goes through the same checks,
disclosure and Accept card.

Whop's Content Rewards (docs.whop.com/memberships-and-access/third-party-apps/content-rewards,
read 2026-12-21; the method behind the "Whop clipping" videos, the owner's ask that day): a
creator runs a clipping campaign with a reward per 1,000 views, a budget, a minimum payout
before a video reaches review and a maximum payout per video, the platforms it accepts
(TikTok, YouTube Shorts, X, Instagram Reels), the footage clippers may use ("Available
content", often a shared folder) and its requirements; the creator approves each submission
and Whop then pays by views. So a campaign here may name its footage as a folder of the
files the owner downloaded from the campaign (`footage`) instead of channels.

Picking the moments: YouTube's "Most Replayed" graph when the video has one (yt-dlp gives it
as `heatmap`, segments with a value from 0 to 1): the parts viewers rewatch; else the loudest
seconds. Volume: up to 100 clips a day per campaign, YouTube's default of 100 video uploads a
day per project (developers.google.com/youtube/data/determine_quota_cost, read 2026-12-21).
The owner posts a campaign's whole batch with one command (`post_batch`) and gets the links to
submit; `export` puts clips and their captions in a folder for the platforms BAU does not
post to.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import secrets
import shutil
import subprocess
import tempfile
import urllib.parse
from collections.abc import Callable
from pathlib import Path
from typing import Any

import yaml

from .audit import AuditLog
from .home import atomic_write_json

SOURCE_HOSTS = ("youtube.com", "youtu.be", "twitch.tv", "kick.com")
EXTRACTORS = "youtube.*,twitch.*,kick.*"
CLIP_SECONDS = 40
MAX_SECONDS = 180                 # YouTube: a vertical video up to three minutes is a Short
PER_DAY = 3
MAX_PER_DAY = 100                 # YouTube's default video uploads a day per project
NETWORKS = ("whop", "contentrewards", "other")
PLATFORMS = ("youtube", "tiktok", "instagram", "x")
VIDEO_EXT = (".mp4", ".mov", ".mkv", ".webm", ".m4v")
BATCH_LIMIT = 20                  # clips one Accept posts
HEAT_FLOOR = 0.4                  # a replayed part counts from 40% of the video's peak
SKIP_START = 120                  # a stream's first minutes are its waiting screen
W, H = 1080, 1920
AD = "#ad"
ENGINES = ("loudness", "chopify")
CHOP_WINDOW = 180                 # seconds of stream chopify reads around each loud moment
CHOP_PLACES = ("/opt/bau-tools/chopify",)
CHOP_ASR = "sherpa-onnx-nemo-parakeet-tdt-0.6b-v2-int8"     # its speech-to-text model
CHOP_FACES = "yunet.onnx"                                    # its face finder

Run = Callable[..., subprocess.CompletedProcess]


class ClipError(ValueError):
    pass


def _dir(home: Path) -> Path:
    return home / "clips"


def _now() -> dt.datetime:
    return dt.datetime.now(dt.UTC)


def _audit(home: Path) -> AuditLog:
    return AuditLog(home / "audit" / "chain.jsonl")


def _sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


# ---------------------------------------------------------------- campaigns (the owner's)
def campaigns(home: Path) -> dict[str, dict[str, Any]]:
    p = _dir(home) / "campaigns.yaml"
    return (yaml.safe_load(p.read_text()) or {}) if p.exists() else {}


def _source_ok(url: str) -> bool:
    u = urllib.parse.urlsplit(url)
    host = (u.hostname or "").lower()
    return u.scheme == "https" and any(host == h or host.endswith("." + h)
                                       for h in SOURCE_HOSTS)


def add_campaign(home: Path, by: str, name: str, url: str, sources: list[str], caption: str,
                 hashtags: list[str], rate_per_1k: float = 0.0, overlay: str = "",
                 seconds: int = CLIP_SECONDS, per_day: int = PER_DAY,
                 engine: str = "loudness", network: str = "other",
                 platforms: list[str] | None = None, min_payout: float = 0.0,
                 max_payout: float = 0.0, footage: str = "") -> dict[str, Any]:
    """The owner copies the brief: which channels' streams, the caption and hashtags every
    clip must carry, the overlay file (put in BAU_HOME/clips/overlays). He also picks the
    engine that cuts the clips (ENGINES)."""
    if not by.startswith("human:"):
        raise PermissionError("only the owner adds a campaign (he joins it and reads its brief)")
    if not url.startswith("https://"):
        raise ClipError("the campaign's own link, starting https://")
    sources = [s.strip().rstrip("/") for s in sources if s.strip()]
    if not all(_source_ok(s) for s in sources):
        raise ClipError("sources: the streamer's own channel links from the brief (https, "
                        "on " + ", ".join(SOURCE_HOSTS) + ")")
    folder = Path(footage).expanduser().resolve() if footage else None
    if folder is not None and not folder.is_dir():
        raise ClipError(f"no folder at {folder}: put the campaign's footage there first")
    if not sources and folder is None:
        raise ClipError("give the brief's channels (--source) or the folder of the footage "
                        "the campaign shared (--footage)")
    if network not in NETWORKS:
        raise ClipError("network: " + ", ".join(NETWORKS))
    platforms = sorted(set(platforms or ["youtube"]))
    if bad := [p for p in platforms if p not in PLATFORMS]:
        raise ClipError(f"platform {bad[0]!r}: " + ", ".join(PLATFORMS))
    if not 1 <= int(per_day) <= MAX_PER_DAY:
        raise ClipError(f"1 to {MAX_PER_DAY} clips a day (YouTube's daily upload limit)")
    if not caption.strip():
        raise ClipError("the caption the brief asks every clip to carry")
    if not 5 <= int(seconds) <= MAX_SECONDS:
        raise ClipError(f"a clip is 5 to {MAX_SECONDS} seconds")
    if engine not in ENGINES:
        raise ClipError("engine: " + " or ".join(ENGINES))
    if overlay and not (_dir(home) / "overlays" / Path(overlay).name).is_file():
        raise ClipError(f"put the overlay in {_dir(home) / 'overlays'} first")
    cid = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:40] or "campaign"
    data = campaigns(home)
    data[cid] = {"name": name.strip(), "url": url, "sources": sources,
                 "caption": caption.strip(),
                 "hashtags": [h if h.startswith("#") else "#" + h for h in hashtags if h],
                 "rate_per_1k": float(rate_per_1k), "overlay": Path(overlay).name if overlay
                 else "", "seconds": int(seconds), "per_day": int(per_day),
                 "engine": engine, "network": network, "platforms": platforms,
                 "min_payout": float(min_payout), "max_payout": float(max_payout),
                 "footage": str(folder) if folder else "",
                 "added_by": by, "added_at": _now().isoformat(timespec="seconds")}
    p = _dir(home) / "campaigns.yaml"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(yaml.safe_dump(data, sort_keys=True))
    _audit(home).append("clips.campaign_added", by, {"campaign": cid, "url": url,
                                                     "engine": engine})
    return data[cid]


def batched(camp: dict[str, Any]) -> bool:
    """Over PER_DAY clips a day, Jarvis shows one card for the campaign's batch, not a card
    per clip."""
    return int(camp.get("per_day", PER_DAY)) > PER_DAY


def from_campaign(camp: dict[str, Any], meta: dict[str, Any]) -> bool:
    """Is this video one of the brief's own channels' streams? (by what the site says it is)"""
    seen = [meta.get(k) or "" for k in ("webpage_url", "channel_url", "uploader_url")]
    if meta.get("uploader_id") and "twitch" in (meta.get("extractor") or "").lower():
        seen.append(f"https://www.twitch.tv/{meta['uploader_id']}")
    seen = [s.lower().rstrip("/") for s in seen if s]
    return any(s == src.lower() or s.startswith(src.lower() + "/") for s in seen
               for src in camp["sources"])


# ---------------------------------------------------------------- the downloader
def _ytdlp(run: Run, args: list[str], timeout: int) -> subprocess.CompletedProcess:
    from .watch import NOT_INSTALLED, _call, ytdlp
    exe = ytdlp()
    if exe is None:
        raise ClipError(NOT_INSTALLED)
    try:
        return _call(run, [exe, "--no-warnings", "--ignore-config", "--no-cache-dir",
                           "--use-extractors", EXTRACTORS, *args], timeout)
    except ValueError as e:
        raise ClipError(str(e)) from None


def latest(camp: dict[str, Any], run: Run = subprocess.run, n: int = 3) -> list[str]:
    """The newest videos on the brief's channels (links only, nothing downloaded)."""
    out: list[str] = []
    for src in camp.get("sources") or []:
        data = json.loads(_ytdlp(run, ["--flat-playlist", "--playlist-end", str(n), "-J",
                                       "--", src], 120).stdout or "{}")
        for e in data.get("entries") or []:
            link = e.get("url") or e.get("webpage_url")
            if link and link.startswith("https://") and link not in out:
                out.append(link)
    return out


# ---------------------------------------------------------------- finding the moments
_RMS = re.compile(r"pts_time:([\d.]+)|lavfi\.astats\.Overall\.RMS_level=(-?[\d.]+|-inf)")


def loudness(audio: Path, run: Run = subprocess.run) -> list[tuple[float, float]]:
    """(second, loudness in dB) for each second of the sound, from ffmpeg's own meter."""
    r = run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(audio), "-af",
             "aresample=16000,asetnsamples=n=16000,astats=metadata=1:reset=1,"
             "ametadata=print:key=lavfi.astats.Overall.RMS_level:file=-", "-f", "null", "-"],
            capture_output=True, text=True, timeout=3600)
    if r.returncode != 0:
        raise ClipError("ffmpeg could not read the sound: " + (r.stderr or "")[-300:])
    out, t = [], None
    for m in _RMS.finditer(r.stdout):
        if m.group(1) is not None:
            t = float(m.group(1))
        elif t is not None:
            out.append((t, -120.0 if m.group(2) == "-inf" else float(m.group(2))))
            t = None
    return out


def moments(levels: list[tuple[float, float]], seconds: int, count: int,
            skip: float = SKIP_START) -> list[tuple[float, float]]:
    """The loudest seconds (a shout, a crash, the chat going wild), each far from the others;
    every clip starts a little before its peak so the moment has its run-up."""
    end = max((t for t, _ in levels), default=0.0)
    picked: list[float] = []
    for t, _ in sorted((x for x in levels if skip <= x[0] <= end - 5), key=lambda x: -x[1]):
        if all(abs(t - p) >= seconds for p in picked):
            picked.append(t)
        if len(picked) == count:
            break
    out = []
    for p in sorted(picked):
        start = max(0.0, p - seconds * 0.6)
        out.append((round(start, 1), round(min(start + seconds, end), 1)))
    return out


def replayed(heat: list[dict[str, Any]], seconds: int, count: int) -> list[tuple[float, float]]:
    """The most rewatched parts from YouTube's Most Replayed graph, each far from the others;
    a clip starts a little before the part's middle. Parts under HEAT_FLOOR of the peak are
    left out: they are not what people come back for."""
    segs = [(float(h["start_time"]), float(h["end_time"]), float(h["value"])) for h in heat
            if {"start_time", "end_time", "value"} <= set(h)]
    if not segs:
        return []
    top = max(v for _, _, v in segs) or 1.0
    end = max(b for _, b, _ in segs)
    picked: list[float] = []
    for a, b, v in sorted(segs, key=lambda s: -s[2]):
        if v < HEAT_FLOOR * top:
            break
        mid = (a + b) / 2
        if all(abs(mid - p) >= seconds for p in picked):
            picked.append(mid)
        if len(picked) == count:
            break
    out = []
    for p in sorted(picked):
        start = max(0.0, min(p - seconds * 0.4, end - seconds))
        out.append((round(start, 1), round(min(start + seconds, end), 1)))
    return out


# ---------------------------------------------------------------- making the clip
def render(src: Path, out: Path, seconds: float, overlay: Path | None = None,
           run: Run = subprocess.run, skip: float = 0.0) -> None:
    """Vertical 1080x1920: the stream in the middle at full width over a blurred copy of
    itself, the campaign's overlay on top when it has one, from `skip` seconds in. A clip
    that is vertical already (chopify's) fills the frame, so the blur never shows."""
    graph = (f"[0:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
             f"boxblur=20:2[bg];[0:v]scale={W}:-2[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2[v0]")
    args = ["ffmpeg", "-hide_banner", "-nostats", "-y"]
    if skip > 0:
        args += ["-ss", f"{skip:.1f}"]
    args += ["-i", str(src)]
    if overlay is not None:
        args += ["-i", str(overlay)]
        graph += f";[1:v]scale={W}:-2[ov];[v0][ov]overlay=0:0[v]"
    else:
        graph += ";[v0]copy[v]"
    args += ["-filter_complex", graph, "-map", "[v]", "-map", "0:a?", "-t", f"{seconds:.1f}",
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p",
             "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(out)]
    r = run(args, capture_output=True, text=True, timeout=1800)
    if r.returncode != 0 or not out.is_file():
        raise ClipError("ffmpeg could not make the clip: " + (r.stderr or "")[-300:])


def duration(video: Path, run: Run = subprocess.run) -> float:
    r = run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of",
             "default=nw=1:nk=1", str(video)], capture_output=True, text=True, timeout=60)
    try:
        return float(r.stdout.strip())
    except ValueError:
        raise ClipError("ffprobe could not read the clip") from None


# ---------------------------------------------------------------- the chopify engine
def chopify_dir(home: Path) -> Path | None:
    """chopify's own folder (its code and its .venv), where the service can read it."""
    places = [os.environ.get("BAU_CHOPIFY_DIR", ""), *CHOP_PLACES, str(home / "tools" /
                                                                       "chopify")]
    for p in places:
        d = Path(p).expanduser() if p else None
        if d and (d / "agent.py").is_file() and os.access(d / ".venv" / "bin" / "python",
                                                          os.X_OK):
            return d
    return None


def chopify_ready(home: Path) -> str | None:
    """Why chopify cannot cut clips now (None: it can). Its models must already be in its own
    models folder: it never downloads anything on the autopilot's turn."""
    d = chopify_dir(home)
    if d is None:
        return ("chopify is not installed where BAU can read it (BAU_CHOPIFY_DIR, "
                + ", ".join(CHOP_PLACES) + " or BAU_HOME/tools/chopify)")
    models = d / "models"
    if not (models / CHOP_ASR).is_dir():
        return f"chopify's speech-to-text model is not in {models / CHOP_ASR}"
    if not (models / CHOP_FACES).is_file():
        return f"chopify's face model is not in {models / CHOP_FACES}"
    return None


def _chopify(run: Run, d: Path, args: list[str], timeout: int) -> dict[str, Any]:
    """One chopify command; its last line is the answer (NDJSON, `result` or `error`)."""
    from .keys import safe_env
    env = {**safe_env(), "CHOPIFY_MODELS_DIR": str(d / "models"), "HF_HUB_OFFLINE": "1",
           "PYTHONNOUSERSITE": "1"}
    try:
        r = run([str(d / ".venv" / "bin" / "python"), str(d / "agent.py"), *args],
                capture_output=True, text=True, timeout=timeout, cwd=str(d), env=env)
    except subprocess.TimeoutExpired:
        raise ClipError("chopify took too long") from None
    lines = [x for x in (r.stdout or "").splitlines() if x.strip().startswith("{")]
    try:
        last = json.loads(lines[-1]) if lines else {}
    except ValueError:
        last = {}
    if last.get("event") == "result" and r.returncode == 0:
        return last.get("data") or {}
    why = last.get("message") or (r.stderr or "").strip()[-300:] or "no reason given"
    raise ClipError(f"chopify failed: {why}"[:400])


def chop(home: Path, part: Path, seconds: int, work: Path,
         run: Run = subprocess.run) -> tuple[Path, float, float] | None:
    """chopify's best clip inside these downloaded minutes: (its vertical captioned file, its
    start and end in them), or None when it finds no clip. The minutes were picked by their
    loudness already, so its own pass mark is set low (it is built for whole podcasts)."""
    d = chopify_dir(home)
    if d is None:
        raise ClipError("chopify is not installed")
    work.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(d / "models" / CHOP_FACES, work / CHOP_FACES)   # found by its project
    opts = {"aspect": "9:16", "max_len": int(seconds), "min_len": max(5, int(seconds) // 2),
            "max_clips": 1, "min_score": 1.0, "asr": "parakeet", "llm": None}
    made = _chopify(run, d, ["project", "create", "--source", str(part), "--workdir",
                             str(work / "projects"), "--options-json", json.dumps(opts)], 120)
    project = str(made.get("path") or "")
    if not project:
        raise ClipError("chopify made no project")
    got = _chopify(run, d, ["project", "prepare", "--project", project], 3600)
    cands = got.get("candidates") or []
    if not cands:
        return None
    best = cands[0]
    out = _chopify(run, d, ["project", "render", "--project", project, "--pick", "1",
                            "--out", str(work / "out")], 1800)
    mp4 = next((Path(x) for x in out.get("exports") or [] if str(x).endswith(".mp4")), None)
    if mp4 is None or not mp4.is_file():
        raise ClipError("chopify rendered no clip")
    return mp4, float(best["start"]), float(best["end"])


# ---------------------------------------------------------------- the queue
def _qdir(home: Path) -> Path:
    return _dir(home) / "queue"


def items(home: Path) -> list[dict[str, Any]]:
    d = _qdir(home)
    if not d.is_dir():
        return []
    return sorted((json.loads(p.read_text()) for p in d.glob("cl_*.json")),
                  key=lambda i: i["created_at"])


def _save(home: Path, item: dict[str, Any]) -> None:
    atomic_write_json(_qdir(home) / f"{item['clip_id']}.json", item)


def get(home: Path, clip_id: str) -> dict[str, Any] | None:
    return next((i for i in items(home) if i["clip_id"] == clip_id), None)


def review(home: Path) -> list[dict[str, Any]]:
    return [i for i in items(home) if i["status"] == "REVIEW"]


def words(camp: dict[str, Any], meta: dict[str, Any]) -> tuple[str, str, list[str]]:
    """Title, description and tags: the brief's caption and hashtags, the paid-clip disclosure
    (the FTC's endorsement guides: a material connection said plainly), never a made-up claim."""
    who = meta.get("uploader") or meta.get("channel") or camp["name"]
    day = (meta.get("upload_date") or "")
    when = f" ({day[:4]}-{day[4:6]}-{day[6:]})" if len(day) == 8 else ""
    title = f"{who} stream moment{when} {AD}"
    desc = "\n".join([f"Paid clip for the {camp['name']} clipping campaign.", camp["caption"],
                      " ".join(camp["hashtags"]),
                      f"From {who}'s stream: {meta.get('webpage_url', '')}"])
    return title[:100], desc, [h.lstrip("#") for h in camp["hashtags"]][:30]


def problems(home: Path, item: dict[str, Any]) -> list[str]:
    """Why this clip must not go up (empty: it may). The brief's rules and the disclosure."""
    out = []
    camp = campaigns(home).get(item["campaign"])
    if camp is None:
        return ["its campaign was removed"]
    p = home / item["file"]
    if not p.is_file():
        return ["the clip file is gone"]
    if _sha256(p) != item["sha256"]:
        out.append("the clip changed after it was made")
    if not item.get("from_campaign"):
        out.append("its footage is not from the brief's own channels")
    if camp["caption"] not in item["description"]:
        out.append("the brief's caption is missing")
    if any(h not in item["description"] for h in camp["hashtags"]):
        out.append("a hashtag the brief asks for is missing")
    if AD not in item["title"] or "Paid clip" not in item["description"]:
        out.append("the paid-clip disclosure is missing")
    if item["seconds"] > MAX_SECONDS:
        out.append(f"longer than a Short ({MAX_SECONDS} s)")
    return out


def make(home: Path, cid: str, url: str, run: Run = subprocess.run, count: int = 1,
         resolve: Any = None) -> list[dict[str, Any]]:
    """One stream: its sound, its loudest moments, a clip of each, on cards."""
    from . import web
    camp = campaigns(home).get(cid)
    if camp is None:
        raise ClipError(f"no campaign {cid!r}: bau clips campaign add")
    if not _source_ok(url):
        raise ClipError("only stream links on " + ", ".join(SOURCE_HOSTS))
    web._check(url, resolve or web._resolve)             # http(s), public addresses only
    meta = json.loads(_ytdlp(run, ["-J", "--skip-download", "--no-playlist", "--", url],
                             120).stdout or "{}")
    if not from_campaign(camp, meta):
        raise ClipError("this video is not from the brief's own channels; campaigns pay only "
                        "for clips of their own streams")
    done = [i for i in items(home) if i["source_url"] == (meta.get("webpage_url") or url)]
    made: list[dict[str, Any]] = []
    out_dir = _dir(home) / "out"
    out_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="bau-clips-") as tmp:
        t = Path(tmp)
        _ytdlp(run, ["-f", "ba/b", "--no-playlist", "-o", str(t / "sound.%(ext)s"), "--", url],
               3600)
        sound = next(iter(sorted(t.glob("sound.*"))), None)
        if sound is None:
            raise ClipError("the stream's sound did not download")
        seconds = camp["seconds"]
        engine = camp.get("engine", "loudness")
        if engine == "chopify" and (why := chopify_ready(home)) is not None:
            _audit(home).append("clips.engine_fallback", "process:clips",
                                {"campaign": cid, "why": why[:300]})
            engine = "loudness"
        span = max(seconds, CHOP_WINDOW) if engine == "chopify" else seconds
        levels = loudness(sound, run)
        want = replayed(meta.get("heatmap") or [], span, count + len(done))
        picked_by = "most_replayed" if want else "loudness"
        want = want or moments(levels, span, count + len(done))
        taken = [(i["start"], i["end"]) for i in done]
        want = [w for w in want if all(w[1] <= a or w[0] >= b for a, b in taken)][:count]
        overlay = (_dir(home) / "overlays" / camp["overlay"]) if camp["overlay"] else None
        for start, end in want:
            part = t / f"part-{int(start)}.mp4"
            _ytdlp(run, ["-f", "bv*[height<=1080]+ba/b[height<=1080]", "--no-playlist",
                         "--download-sections", f"*{start}-{end}", "--merge-output-format",
                         "mp4", "-o", str(part), "--", url], 1800)
            clip_id = "cl_" + secrets.token_hex(5)
            out = out_dir / f"{clip_id}.mp4"
            cut, a, b = None, 0.0, min(float(seconds), end - start)
            if engine == "chopify":
                try:
                    got = chop(home, part, seconds, t / f"chop-{int(start)}", run)
                except ClipError as e:
                    got = None
                    _audit(home).append("clips.engine_fallback", "process:clips",
                                        {"campaign": cid, "why": str(e)[:300]})
                if got is not None:
                    cut, a, b = got
                else:                     # the loudness cut, around these minutes' peak
                    peak = max((x for x in levels if start <= x[0] <= end),
                               key=lambda x: x[1], default=(start, 0.0))[0]
                    a = max(0.0, min(peak - start - seconds * 0.6, end - start - seconds))
                    b = min(a + seconds, end - start)
            used = "chopify" if cut is not None else "loudness"
            render(cut or part, out, b - a, overlay, run, skip=0.0 if cut else a)
            title, desc, tags = words(camp, meta)
            item = {"clip_id": clip_id, "campaign": cid, "campaign_url": camp["url"],
                    "source_url": meta.get("webpage_url") or url,
                    "source_title": (meta.get("title") or "")[:200], "from_campaign": True,
                    "start": round(start + a, 1), "end": round(start + b, 1),
                    "seconds": round(duration(out, run), 1), "engine": used,
                    "picked_by": picked_by,
                    "file": str(out.relative_to(home)), "sha256": _sha256(out),
                    "title": title, "description": desc, "tags": tags, "status": "REVIEW",
                    "created_at": _now().isoformat(timespec="seconds"), "result": {}}
            _save(home, item)
            _audit(home).append("clips.made", "process:clips", {"clip": clip_id,
                                                                "campaign": cid,
                                                                "engine": used})
            made.append(item)
    return made


def make_file(home: Path, cid: str, video: Path, run: Run = subprocess.run,
              count: int = 1) -> list[dict[str, Any]]:
    """Clips from one file of the campaign's own footage (its shared folder): the loudest
    moments, each a vertical clip with the overlay, on cards like the stream clips."""
    camp = campaigns(home).get(cid)
    if camp is None:
        raise ClipError(f"no campaign {cid!r}: bau clips campaign add")
    folder = Path(camp.get("footage") or "")
    video = video.resolve()
    if not camp.get("footage") or folder not in video.parents:
        raise ClipError("only files in the campaign's footage folder")
    key = f"footage:{video.name}"
    done = [i for i in items(home) if i["campaign"] == cid and i["source_url"] == key]
    seconds = camp["seconds"]
    levels = loudness(video, run)
    want = moments(levels, seconds, count + len(done), skip=0.0)
    taken = [(i["start"], i["end"]) for i in done]
    want = [w for w in want if all(w[1] <= a or w[0] >= b for a, b in taken)][:count]
    overlay = (_dir(home) / "overlays" / camp["overlay"]) if camp["overlay"] else None
    out_dir = _dir(home) / "out"
    out_dir.mkdir(parents=True, exist_ok=True)
    made = []
    for start, end in want:
        clip_id = "cl_" + secrets.token_hex(5)
        out = out_dir / f"{clip_id}.mp4"
        render(video, out, end - start, overlay, run, skip=start)
        title, desc, tags = words(camp, {"uploader": camp["name"],
                                         "webpage_url": f"the campaign's footage, {video.name}"})
        item = {"clip_id": clip_id, "campaign": cid, "campaign_url": camp["url"],
                "source_url": key, "source_title": video.name[:200], "from_campaign": True,
                "start": start, "end": end, "seconds": round(duration(out, run), 1),
                "engine": "loudness", "picked_by": "loudness",
                "file": str(out.relative_to(home)), "sha256": _sha256(out),
                "title": title, "description": desc, "tags": tags, "status": "REVIEW",
                "created_at": _now().isoformat(timespec="seconds"), "result": {}}
        _save(home, item)
        _audit(home).append("clips.made", "process:clips", {"clip": clip_id, "campaign": cid,
                                                            "engine": "loudness"})
        made.append(item)
    return made


def tick(home: Path, run: Run = subprocess.run, now: dt.datetime | None = None,
         resolve: Any = None) -> int:
    """The autopilot's turn: for each campaign under its number a day, the newest stream not
    clipped yet. Returns how many clips now wait on cards."""
    from .governor import hold_reason
    from .station import is_station
    if is_station() or hold_reason(home) is not None:
        return 0
    day = (now or _now()).date().isoformat()
    made = 0
    for cid, camp in campaigns(home).items():
        today = sum(1 for i in items(home) if i["campaign"] == cid
                    and i["created_at"][:10] == day)
        if today >= camp["per_day"]:
            continue
        clipped = {i["source_url"] for i in items(home) if i["campaign"] == cid}
        try:
            fresh = [u for u in latest(camp, run) if u not in clipped]
            if fresh:
                made += len(make(home, cid, fresh[0], run, count=camp["per_day"] - today,
                                 resolve=resolve))
            elif camp.get("footage"):
                files = sorted(p for p in Path(camp["footage"]).iterdir()
                               if p.suffix.lower() in VIDEO_EXT
                               and f"footage:{p.name}" not in clipped)
                if files:
                    made += len(make_file(home, cid, files[0], run,
                                          count=camp["per_day"] - today))
        except ClipError as e:
            _audit(home).append("clips.skipped", "process:clips",
                                {"campaign": cid, "why": str(e)[:300]})
    return made


def post(home: Path, clip_id: str, client: Any, by: str, privacy: str,
         made_for_kids: bool) -> dict[str, Any]:
    """Only on the owner's Accept: up to YouTube Shorts once; then he submits the link."""
    from .governor import hold_reason
    if not by.startswith("human:"):
        raise PermissionError("only the owner posts a clip")
    if (why := hold_reason(home)) is not None:
        raise ClipError(f"BAU is on HOLD ({why}): nothing is posted until it is released")
    item = get(home, clip_id)
    if item is None or item["status"] != "REVIEW":
        raise ClipError(f"{clip_id} is not waiting to be posted")
    if made_for_kids:
        raise ClipError("these clips are not made for kids (YouTube's rules for children's "
                        "videos are not set up here)")
    if bad := problems(home, item):
        raise ClipError("; ".join(bad))
    item["status"] = "POSTING"                                   # never twice
    _save(home, item)
    try:
        out = client.upload_short(home / item["file"], item["title"], item["description"],
                                  item["tags"], privacy, made_for_kids=False)
    except Exception as e:
        item["status"], item["result"] = "FAILED", {"error": str(e)[:300]}
        _save(home, item)
        _audit(home).append("clips.failed", by, {"clip": clip_id})
        raise
    item.update(status="POSTED", posted_at=_now().isoformat(timespec="seconds"), result=out)
    _save(home, item)
    _audit(home).append("clips.posted", by, {"clip": clip_id, "url": out.get("url"),
                                             "privacy": privacy})
    return item


def post_batch(home: Path, cid: str, client: Any, by: str, privacy: str,
               made_for_kids: bool, limit: int = 20,
               now: dt.datetime | None = None) -> dict[str, Any]:
    """The owner posts a campaign's waiting clips to YouTube Shorts with one command, at most
    `limit` and never past 100 uploads today; stops at the first failure. Answers the links
    to submit in the campaign (a clip earns only once submitted and approved)."""
    if not by.startswith("human:"):
        raise PermissionError("only the owner posts clips")
    camp = campaigns(home).get(cid)
    if camp is None:
        raise ClipError(f"no campaign {cid!r}")
    if "youtube" not in camp.get("platforms", ["youtube"]):
        raise ClipError("this campaign does not accept YouTube; use bau clips export")
    day = (now or _now()).date().isoformat()
    posted_today = sum(1 for i in items(home) if (i.get("posted_at") or "")[:10] == day)
    room = max(0, min(int(limit), MAX_PER_DAY - posted_today))
    out, stopped = [], None
    for item in [i for i in review(home) if i["campaign"] == cid][:room]:
        try:
            done = post(home, item["clip_id"], client, by, privacy, made_for_kids)
        except Exception as e:  # noqa: BLE001 - said plainly, the rest wait for the next run
            stopped = f"{item['clip_id']}: {e}"[:300]
            break
        out.append({"clip": done["clip_id"], "url": done["result"].get("url", "")})
    left = sum(1 for i in review(home) if i["campaign"] == cid)
    return {"posted": out, "submit_at": camp["url"], "stopped": stopped, "waiting": left,
            "uploads_today": posted_today + len(out), "limit_today": MAX_PER_DAY}


def export(home: Path, cid: str, dest: Path, by: str, limit: int = 50) -> dict[str, Any]:
    """The owner takes a campaign's waiting clips to post by hand where BAU does not post
    (TikTok, Instagram Reels, X): each clip with a .txt of its caption and hashtags, in his
    folder. Every check a post gets runs first."""
    if not by.startswith("human:"):
        raise PermissionError("only the owner takes clips out to post")
    camp = campaigns(home).get(cid)
    if camp is None:
        raise ClipError(f"no campaign {cid!r}")
    dest = dest.expanduser()
    dest.mkdir(parents=True, exist_ok=True)
    out, held = [], []
    for item in [i for i in review(home) if i["campaign"] == cid][:max(0, int(limit))]:
        if bad := problems(home, item):
            held.append({"clip": item["clip_id"], "why": "; ".join(bad)})
            continue
        target = dest / f"{item['clip_id']}.mp4"
        shutil.copy2(home / item["file"], target)
        (dest / f"{item['clip_id']}.txt").write_text(f"{item['title']}\n\n{item['description']}\n")
        item.update(status="EXPORTED", exported_to=str(target),
                    exported_at=_now().isoformat(timespec="seconds"))
        _save(home, item)
        out.append(str(target))
    _audit(home).append("clips.exported", by, {"campaign": cid, "clips": len(out)})
    return {"exported": out, "held": held, "folder": str(dest), "submit_at": camp["url"],
            "platforms": camp.get("platforms", ["youtube"])}


def drop(home: Path, clip_id: str, by: str) -> dict[str, Any]:
    if not by.startswith("human:"):
        raise PermissionError("only the owner drops a clip")
    item = get(home, clip_id)
    if item is None or item["status"] != "REVIEW":
        raise ClipError(f"{clip_id} is not waiting")
    item["status"] = "DROPPED"
    _save(home, item)
    (home / item["file"]).unlink(missing_ok=True)                # laptop disk is small
    _audit(home).append("clips.dropped", by, {"clip": clip_id})
    return item
