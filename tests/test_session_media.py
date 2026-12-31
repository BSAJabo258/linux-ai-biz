"""Session clips in every shape (src/bau/session_media.py): captions placed where the sound is,
the creator's branding, the AI label, and real ffmpeg versions in 9:16, 16:9 and 1:1."""

from __future__ import annotations

import json
import shutil
import subprocess

import pytest

from bau import session_media as M
from bau import sessions
from tests.test_sessions import recording  # noqa: F401  the shared made-up recording


def test_captions_land_on_the_seconds_with_sound_in_order():
    levels = [(float(t), -20.0 if 12 <= t < 18 else -90.0) for t in range(0, 30)]
    caps = M.timed_by_sound(M.lines("one two three four five six seven eight nine ten"),
                            levels, 10.0, 20.0)
    assert [c[2] for c in caps] == ["one two three four five", "six seven eight nine ten"]
    assert caps[0][0] == 2.0 and caps[1][0] >= caps[0][0]       # 12 s into a 10 s start
    assert all(b > a for a, b, _ in caps) and caps[-1][1] <= 10.0
    assert M.timed_by_sound([], levels, 10, 20) == []
    quiet = M.timed_by_sound(["a", "b"], [(t, -90.0) for t in range(30)], 0, 10)
    assert [round(c[0]) for c in quiet] == [0, 5]                # no sound: shared evenly


def test_the_script_holds_captions_handle_and_ai_label_safely():
    s = M.ass("9:16", [(0.5, 2.0, "hi {\\b1}there")], 10, handle="@liv", ai_label=True,
              color="#ff3399")
    assert "PlayResX: 1080\nPlayResY: 1920" in s
    assert "Dialogue: 0,0:00:00.50,0:00:02.00,Cap,,0,0,0,,hi (/b1)there" in s   # no override
    assert ",Tag,,0,0,0,,@liv" in s and f",Ai,,0,0,0,,{M.AI_TEXT}" in s
    assert "&H009933FF" in s                                      # #ff3399 as ASS BGR
    plain = M.ass("1:1", [], 10)
    assert "Tag,," not in plain.split("[Events]")[1] and "Ai,," not in plain.split("[Events]")[1]


def test_branding_is_the_owners_and_checked(tmp_path):
    with pytest.raises(PermissionError):
        M.brand(tmp_path, "Liv", "process:jarvis", handle="@liv")
    with pytest.raises(M.MediaError, match="colour"):
        M.brand(tmp_path, "Liv", "human:owner", color="pink")
    logo = tmp_path / "logo.png"
    logo.write_bytes(b"\x89PNG fake")
    p = M.brand(tmp_path, "Liv Star", "human:owner", handle="@liv", logo=logo, color="#FF3399")
    assert p["handle"] == "@liv" and p["color"] == "#ff3399"
    assert p["logo"] == "sessions/creators/liv-star.png" and (tmp_path / p["logo"]).is_file()
    assert M.profile(tmp_path, "liv star")["handle"] == "@liv"


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg not installed")
def test_a_job_makes_three_branded_versions_per_clip(tmp_path, recording):  # noqa: F811
    M.brand(tmp_path, "Liv", "human:owner", handle="@liv", color="#ff3399")
    job = sessions.add(tmp_path, recording, "Liv", "human:owner", consent=True, seconds=6,
                       count=1, ai_made=True)
    done = sessions.run_job(tmp_path, job["job_id"], "process:test",
                            listen=lambda wav: "what a moment right there")
    c = done["outputs"]["clips"][0]
    assert set(c["versions"]) == {"9:16", "16:9", "1:1"}
    assert c["captions_timing"] == "sound"
    for shape, (w, h) in M.SHAPES.items():
        v = c["versions"][shape]
        f = tmp_path / v["file"]
        probe = json.loads(subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height,"
             "sample_rate,channels", "-of", "json", str(f)],
            capture_output=True, text=True, check=True).stdout)["streams"]
        vid = next(s for s in probe if s["codec_type"] == "video")
        aud = next(s for s in probe if s["codec_type"] == "audio")
        assert (vid["width"], vid["height"]) == (w, h)
        assert aud["sample_rate"] == "48000" and aud["channels"] == 2
        assert v["ai_label"] is True and v["handle"] == "@liv" and v["captions"] >= 1
        script = f.with_suffix(".ass").read_text()
        assert "what a moment" in script and M.AI_TEXT in script
    # the queue sends the captioned, branded vertical version
    from bau.publishing import Hub
    sessions.queue(tmp_path, job["job_id"], ["youtube"], "human:owner", "Liv live",
                   hub=Hub(tmp_path))
    sent = tmp_path / "artifacts" / "media" / f"{job['job_id']}_clip_01.mp4"
    assert sessions._sha256(sent) == c["versions"]["9:16"]["sha256"]
