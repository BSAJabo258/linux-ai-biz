"""Session clips in every shape, with captions and the creator's branding burned in (the
owner's ask 2026-12-30: "captions, the creator's branding, a version for each platform's
shape").

For each clip of a session job, from the untouched recording and the clip's own moment:

- ``9:16`` (1080x1920: Shorts, Reels, TikTok), ``16:9`` (1920x1080: YouTube, X, Facebook feed)
  and ``1:1`` (1080x1080: Instagram and Facebook feed). The picture fills the shape over a
  blurred copy of itself, as campaign clips do, so nothing is stretched.
- Captions: what is said in the clip (the job's ``words`` step), in short lines, burned in
  with libass. When the local Whisper gives timed segments they are used as they are; when it
  gives only text, each line is placed on the seconds where there is sound in the clip
  (the job's own loudness meter), in order. The job says which (``captions_timing``: ``speech``
  or ``sound``), so nobody takes approximate timing for exact. A clip with no words gets no
  captions, never made-up ones.
- Branding, per creator (``bau session brand``): her handle in the corner, an optional logo
  picture, and an accent colour for the captions' outline.
- The AI label: a session added as AI-made gets "AI-generated" burned into every version,
  besides each platform's own label when it is posted.

Profiles: ``BAU_HOME/sessions/creators/<slug>.json``. Only the owner writes one.
"""

from __future__ import annotations

import json
import re
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .home import atomic_write_json

Run = Callable[..., subprocess.CompletedProcess]
SHAPES = {"9:16": (1080, 1920), "16:9": (1920, 1080), "1:1": (1080, 1080)}
AI_TEXT = "AI-generated"
WORDS_PER_LINE = 5
SOUND_DB = -40.0                  # a second louder than this has sound in it
_COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")
_SLUG = re.compile(r"[^a-z0-9]+")


class MediaError(ValueError):
    pass


def slug(creator: str) -> str:
    return _SLUG.sub("-", creator.strip().lower()).strip("-") or "creator"


def _profile_path(home: Path, creator: str) -> Path:
    return home / "sessions" / "creators" / f"{slug(creator)}.json"


def brand(home: Path, creator: str, by: str, handle: str = "", logo: Path | None = None,
          color: str = "") -> dict[str, Any]:
    """The owner sets a creator's branding. A logo is copied into her profile folder, so the
    clips never depend on a file somewhere else that can move."""
    import shutil
    if not by.startswith("human:"):
        raise PermissionError("only the owner sets a creator's branding")
    if handle and (len(handle) > 40 or "\n" in handle):
        raise MediaError("a handle is one line, up to 40 characters")
    if color and not _COLOR.match(color):
        raise MediaError("the colour is #RRGGBB")
    prof = profile(home, creator)
    prof.update({"creator": creator.strip()})
    if handle:
        prof["handle"] = handle.strip()
    if color:
        prof["color"] = color.lower()
    if logo is not None:
        logo = logo.expanduser().resolve()
        if not logo.is_file() or logo.suffix.lower() not in (".png", ".webp"):
            raise MediaError("the logo is a .png or .webp picture (transparent works best)")
        dest = _profile_path(home, creator).with_suffix(logo.suffix.lower())
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(logo, dest)
        prof["logo"] = str(dest.relative_to(home))
    prof["set_by"] = by
    _profile_path(home, creator).parent.mkdir(parents=True, exist_ok=True)
    atomic_write_json(_profile_path(home, creator), prof)
    return prof


def profile(home: Path, creator: str) -> dict[str, Any]:
    try:
        return json.loads(_profile_path(home, creator).read_text())
    except (OSError, ValueError):
        return {"creator": creator.strip()}


# ---------------------------------------------------------------- captions
def lines(words: str, per_line: int = WORDS_PER_LINE) -> list[str]:
    w = words.split()
    return [" ".join(w[i:i + per_line]) for i in range(0, len(w), per_line)]


def timed_by_sound(text_lines: list[str], levels: list[tuple[float, float]], start: float,
                   end: float) -> list[tuple[float, float, str]]:
    """Each line on the seconds with sound in them, in order, the clip's time from 0. Without
    any sound the lines share the clip evenly."""
    voiced = [t - start for t, db in levels if start <= t < end and db > SOUND_DB]
    span = end - start
    if not text_lines or span <= 0:
        return []
    if not voiced:
        voiced = [i * span / max(len(text_lines), 1) for i in range(len(text_lines))]
    per = max(1, len(voiced) // len(text_lines))
    out = []
    for i, line in enumerate(text_lines):
        chunk = voiced[i * per:(i + 1) * per] or voiced[-1:]
        a = chunk[0]
        b = min(span, chunk[-1] + 1.0)
        if i == len(text_lines) - 1:
            b = max(b, min(span, a + 1.5))
        out.append((round(a, 2), round(max(b, a + 0.8), 2), line))
    return out


def _ass_time(t: float) -> str:
    cs = int(round(max(t, 0.0) * 100))
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def _ass_text(s: str) -> str:
    return s.replace("\\", "/").replace("{", "(").replace("}", ")").replace("\n", " ")


def _ass_color(hexrgb: str) -> str:
    r, g, b = hexrgb[1:3], hexrgb[3:5], hexrgb[5:7]
    return f"&H00{b}{g}{r}".upper()


def ass(shape: str, captions: list[tuple[float, float, str]], seconds: float,
        handle: str = "", ai_label: bool = False, color: str = "#000000") -> str:
    """One libass script: the captions low in the middle, the handle top left, the AI label
    top right, for the whole clip."""
    w, h = SHAPES[shape]
    size = round(h * (0.045 if shape == "9:16" else 0.06))
    small = round(size * 0.55)
    edge = _ass_color(color)
    head = (
        "[Script Info]\nScriptType: v4.00+\n"
        f"PlayResX: {w}\nPlayResY: {h}\nWrapStyle: 0\nScaledBorderAndShadow: yes\n\n"
        "[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, "
        "OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, "
        "Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, "
        "Encoding\n"
        f"Style: Cap,DejaVu Sans,{size},&H00FFFFFF,&H00FFFFFF,{edge},&H64000000,1,0,0,0,100,"
        f"100,0,0,1,{max(3, size // 12)},1,2,60,60,{round(h * 0.16)},1\n"
        f"Style: Tag,DejaVu Sans,{small},&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,1,0,0,0,"
        f"100,100,0,0,1,2,1,7,40,40,40,1\n"
        f"Style: Ai,DejaVu Sans,{small},&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,1,0,0,0,"
        f"100,100,0,0,1,2,1,9,40,40,40,1\n\n"
        "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, "
        "Text\n")
    ev = [f"Dialogue: 0,{_ass_time(a)},{_ass_time(b)},Cap,,0,0,0,,{_ass_text(t)}"
          for a, b, t in captions]
    whole = f"{_ass_time(0)},{_ass_time(seconds + 1)}"
    if handle:
        ev.append(f"Dialogue: 1,{whole},Tag,,0,0,0,,{_ass_text(handle)}")
    if ai_label:
        ev.append(f"Dialogue: 1,{whole},Ai,,0,0,0,,{AI_TEXT}")
    return head + "\n".join(ev) + "\n"


# ---------------------------------------------------------------- the picture
def render(src: Path, out: Path, shape: str, start: float, seconds: float, script: Path,
           logo: Path | None = None, run: Run = subprocess.run) -> None:
    w, h = SHAPES[shape]
    graph = (f"[0:v]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},"
             f"boxblur=20:2[bg];[0:v]scale={w}:{h}:force_original_aspect_ratio=decrease[fg];"
             f"[bg][fg]overlay=(W-w)/2:(H-h)/2[v0]")
    args = ["ffmpeg", "-hide_banner", "-nostats", "-y", "-ss", f"{start:.2f}", "-i", str(src)]
    if logo is not None:
        args += ["-i", str(logo)]
        graph += (f";[1:v]scale={round(min(w, h) * 0.16)}:-2[lg];"
                  f"[v0][lg]overlay=W-w-40:H-h-40[v1]")
    else:
        graph += ";[v0]copy[v1]"
    esc = str(script).replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")
    graph += f";[v1]ass='{esc}'[v]"
    args += ["-filter_complex", graph, "-map", "[v]", "-map", "0:a?", "-t", f"{seconds:.2f}",
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p",
             "-c:a", "aac", "-b:a", "128k", "-ar", "48000", "-ac", "2",
             "-movflags", "+faststart", str(out)]
    r = run(args, capture_output=True, text=True, timeout=1800)
    if r.returncode != 0 or not out.is_file():
        raise MediaError("ffmpeg could not make the version: " + (r.stderr or "")[-300:])
