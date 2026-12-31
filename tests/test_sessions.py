"""Session to clips (src/bau/sessions.py), with real ffmpeg on a made-up 90-second recording:
quiet talk with three loud moments, at 20, 50 and 75 seconds."""

from __future__ import annotations

import json
import shutil
import subprocess

import pytest

from bau import sessions

needs_ffmpeg = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg not installed")
LOUD = (20, 50, 75)


@pytest.fixture(scope="module")
def recording(tmp_path_factory):
    if not shutil.which("ffmpeg"):
        pytest.skip("ffmpeg not installed")
    p = tmp_path_factory.mktemp("rec") / "stream.mp4"
    bursts = "+".join(f"between(t,{t},{t + 2})" for t in LOUD)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error",
                    "-f", "lavfi", "-i", "testsrc=size=320x180:rate=10:duration=90",
                    "-f", "lavfi", "-i",
                    f"aevalsrc='0.02*sin(2*PI*440*t)+if({bursts},0.9*sin(2*PI*880*t),0)'"
                    ":s=16000:d=90",
                    "-shortest", "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac",
                    str(p)], check=True)
    return p


def _add(home, rec, **kw):
    return sessions.add(home, rec, "Liv", "human:owner", consent=True, seconds=10, count=3,
                        **kw)


@needs_ffmpeg
def test_recording_to_clips_and_highlight(tmp_path, recording):
    job = _add(tmp_path, recording, ai_made=True)
    assert job["status"] == "NEW" and job["creator"] == "Liv" and job["ai_made"] is True
    heard = []
    done = sessions.run_job(tmp_path, job["job_id"], "process:test",
                            listen=lambda wav: heard.append(len(wav)) or "what a moment")
    assert done["status"] == "REVIEW" and done["done"] == list(sessions.STEPS)
    cl = done["outputs"]["clips"]
    assert len(cl) == 3
    # each clip holds one of the loud moments
    for c, t in zip(cl, LOUD, strict=True):
        assert c["start"] <= t <= c["end"], (c, t)
        assert 9 <= c["seconds"] <= 11 and (tmp_path / c["file"]).is_file()
        assert c["words"] == "what a moment" and c["words_from"] == "local Whisper"
    hl = done["outputs"]["highlight"]
    assert 27 <= hl["seconds"] <= 33 and (tmp_path / hl["file"]).is_file()
    assert len(heard) == 3
    # the recording was copied once and is unchanged
    src = tmp_path / done["source"]["file"]
    assert sessions._sha256(src) == sessions._sha256(recording) == done["source"]["sha256"]
    # vertical, as clips.render makes them
    probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0",
                            "-show_entries", "stream=width,height", "-of", "json",
                            str(tmp_path / cl[0]["file"])], capture_output=True, text=True)
    st = json.loads(probe.stdout)["streams"][0]
    assert (st["width"], st["height"]) == (1080, 1920)


@needs_ffmpeg
def test_same_recording_is_the_same_job(tmp_path, recording):
    a = _add(tmp_path, recording)
    b = _add(tmp_path, recording)
    assert a["job_id"] == b["job_id"] and len(sessions.jobs(tmp_path)) == 1


def test_consent_and_file_checked(tmp_path):
    f = tmp_path / "notes.txt"
    f.write_text("x")
    with pytest.raises(sessions.SessionError, match="consent"):
        sessions.add(tmp_path, f, "Liv", "human:owner", consent=False)
    with pytest.raises(sessions.SessionError, match="not a video"):
        sessions.add(tmp_path, f, "Liv", "human:owner", consent=True)
    assert sessions.jobs(tmp_path) == []


@needs_ffmpeg
def test_failure_is_recorded_and_the_job_carries_on(tmp_path, recording):
    job = _add(tmp_path, recording)
    calls = {"render": 0, "concat": 0}

    def flaky(args, **kw):
        if "-filter_complex" in args and "/clips/" in args[-1]:   # a clip, not a version
            calls["render"] += 1
        if "concat" in args:
            calls["concat"] += 1
            if calls["concat"] == 1:
                return subprocess.CompletedProcess(args, 1, "", "disk full")
        return subprocess.run(args, **kw)

    with pytest.raises(sessions.SessionError, match="disk full"):
        sessions.run_job(tmp_path, job["job_id"], "process:test", run=flaky,
                         listen=lambda w: "")
    j = sessions.get(tmp_path, job["job_id"])
    assert j["status"] == "FAILED" and j["errors"][-1]["step"] == "highlight"
    assert j["done"] == ["analyze", "moments", "clips"]
    done = sessions.run_job(tmp_path, job["job_id"], "process:test", run=flaky,
                            listen=lambda w: "")
    assert done["status"] == "REVIEW" and done["retries"] == 1
    assert calls["render"] == 3                       # the clips were not made twice
    assert all(c["words_from"] == "no speech heard" for c in done["outputs"]["clips"])


@needs_ffmpeg
def test_changed_recording_stops_the_job(tmp_path, recording):
    job = _add(tmp_path, recording)
    with open(tmp_path / job["source"]["file"], "ab") as fh:
        fh.write(b"tampered")
    with pytest.raises(sessions.SessionError, match="changed"):
        sessions.run_job(tmp_path, job["job_id"], "process:test")
    assert sessions.get(tmp_path, job["job_id"])["status"] == "FAILED"


@needs_ffmpeg
def test_words_are_optional_and_said(tmp_path, recording):
    def deaf(wav):
        raise OSError("connection refused")
    job = _add(tmp_path, recording)
    done = sessions.run_job(tmp_path, job["job_id"], "process:test", listen=deaf)
    assert done["status"] == "REVIEW"
    assert all(c["words"] == "" and "not available" in c["words_from"]
               for c in done["outputs"]["clips"])
