"""Session watch (src/bau/session_watch.py): a recorder's folder, a recording that appears
(live), grows, stops growing (ended) and becomes a job that runs to REVIEW. The job's run is
the real one (real ffmpeg) in the last test; the others replace it so they stay fast."""

from __future__ import annotations

import shutil

import pytest

from bau import session_watch as SW
from bau import sessions
from tests.test_sessions import recording  # noqa: F401  the shared made-up recording

OWNER = "human:owner"


def _folder(tmp_path):
    rec = tmp_path / "obs"
    rec.mkdir()
    return rec


def test_a_folder_needs_the_owner_and_his_word_on_consent(tmp_path):
    rec = _folder(tmp_path)
    with pytest.raises(PermissionError):
        SW.add_folder(tmp_path, rec, "Liv", "process:jarvis", True)
    with pytest.raises(SW.WatchError, match="consent"):
        SW.add_folder(tmp_path, rec, "Liv", OWNER, False)
    with pytest.raises(SW.WatchError, match="not a folder"):
        SW.add_folder(tmp_path, tmp_path / "nope", "Liv", OWNER, True)
    f = SW.add_folder(tmp_path, rec, "Liv", OWNER, True, ai_made=True, now=1000.0)
    assert f["consent"]["by"] == OWNER and "agreed" in f["consent"]["said"]
    with pytest.raises(SW.WatchError, match="already watched"):
        SW.add_folder(tmp_path, rec, "Liv", OWNER, True)
    with pytest.raises(PermissionError):
        SW.remove_folder(tmp_path, f["id"], "process:jarvis")
    assert SW.remove_folder(tmp_path, f["id"], OWNER) == {"removed": f["id"]}
    assert SW.load(tmp_path)["folders"] == []


def test_live_while_it_grows_then_ended_makes_one_job(tmp_path, monkeypatch):
    rec = _folder(tmp_path)
    (rec / "old.mp4").write_bytes(b"an old recording")
    f = SW.add_folder(tmp_path, rec, "Liv", OWNER, True, ai_made=True, seconds=10, count=2,
                      settle=60, now=1000.0)
    added, ran = [], []

    def fake_add(home, src, creator, by, consent, **kw):
        added.append((src.name, creator, by, consent, kw))
        return {"job_id": "ss_test"}
    monkeypatch.setattr(sessions, "add", fake_add)
    monkeypatch.setattr(sessions, "run_job", lambda home, job, by, **kw: ran.append(job))

    live = rec / "2026-12-30 21-00-00.mkv"
    live.write_bytes(b"x" * 10)
    out = SW.tick(tmp_path, now=1010.0)
    assert [x["creator"] for x in out["live"]] == ["Liv"] and out["ended"] == []
    live.write_bytes(b"x" * 20)                       # still recording
    assert SW.tick(tmp_path, now=1060.0)["live"]
    assert SW.tick(tmp_path, now=1110.0)["ended"] == []   # 50 s since it last grew
    out = SW.tick(tmp_path, now=1125.0)               # 65 s without growing: ended
    assert out["ended"] == [{"file": str(live), "job": "ss_test", "creator": "Liv"}]
    name, creator, by, consent, kw = added[0]
    assert (name, creator, by, consent) == (live.name, "Liv", "process:session-watch", True)
    assert kw["ai_made"] is True and kw["seconds"] == 10 and kw["count"] == 2
    assert kw["consent_record"] == f["consent"]       # the owner's standing word goes along
    assert kw["started_at"] < kw["ended_at"]
    assert ran == ["ss_test"]
    assert SW.tick(tmp_path, now=2000.0) == {"live": [], "ended": [], "errors": []}
    assert len(added) == 1                            # once only
    files = SW.load(tmp_path)["files"]
    assert files[str(rec / "old.mp4")]["state"] == "EXISTING"   # never touched
    assert files[str(live)]["state"] == "ADDED" and files[str(live)]["job"] == "ss_test"


def test_a_remuxed_recording_is_one_session_and_a_vanished_one_is_gone(tmp_path, monkeypatch):
    rec = _folder(tmp_path)
    SW.add_folder(tmp_path, rec, "Liv", OWNER, True, settle=30, now=0.0)
    added = []
    monkeypatch.setattr(sessions, "add", lambda home, src, *a, **k: added.append(src.name)
                        or {"job_id": "ss_" + src.suffix[1:]})
    monkeypatch.setattr(sessions, "run_job", lambda *a, **k: None)
    (rec / "show.mkv").write_bytes(b"m" * 5)
    (rec / "show.mp4").write_bytes(b"p" * 5)
    (rec / "short.mp4").write_bytes(b"s")
    SW.tick(tmp_path, now=1.0)
    (rec / "short.mp4").unlink()
    SW.tick(tmp_path, now=100.0)
    files = SW.load(tmp_path)["files"]
    assert added == ["show.mp4"]
    assert files[str(rec / "show.mkv")]["state"] == "SAME_SESSION"
    assert files[str(rec / "short.mp4")]["state"] == "GONE"


def test_a_failed_add_is_recorded_and_not_retried_forever(tmp_path, monkeypatch):
    rec = _folder(tmp_path)
    SW.add_folder(tmp_path, rec, "Liv", OWNER, True, settle=30, now=0.0)

    def refuse(*a, **k):
        raise sessions.SessionError("not a video file")
    monkeypatch.setattr(sessions, "add", refuse)
    (rec / "broken.mp4").write_bytes(b"?")
    SW.tick(tmp_path, now=1.0)
    out = SW.tick(tmp_path, now=100.0)
    assert out["errors"] == [{"file": str(rec / "broken.mp4"), "error": "not a video file"}]
    assert SW.tick(tmp_path, now=200.0)["errors"] == []
    assert SW.status(tmp_path)["recent"][0]["state"] == "FAILED"


def test_the_background_loop_survives_a_broken_look(tmp_path, monkeypatch):
    rec = _folder(tmp_path)
    SW.add_folder(tmp_path, rec, "Liv", OWNER, True)
    calls = []
    monkeypatch.setattr(SW, "tick", lambda home: calls.append(1) or 1 / 0)
    SW.watch(tmp_path, sleep=lambda s: None, runs=2)
    assert calls == [1, 1]


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg not installed")
def test_a_real_recording_ends_up_waiting_for_review(tmp_path, recording):  # noqa: F811
    rec = _folder(tmp_path)
    SW.add_folder(tmp_path, rec, "Liv", OWNER, True, ai_made=True, seconds=10, count=3,
                  settle=30, now=0.0)
    shutil.copy2(recording, rec / "stream.mp4")
    SW.tick(tmp_path, now=1.0)
    out = SW.tick(tmp_path, now=100.0, listen=lambda wav: "")
    assert out["errors"] == [] and len(out["ended"]) == 1
    job = sessions.get(tmp_path, out["ended"][0]["job"])
    assert job["status"] == "REVIEW" and len(job["outputs"]["clips"]) == 3
    assert job["added_by"] == "process:session-watch" and job["ai_made"] is True
    assert job["consent_record"]["by"] == OWNER and job["ended_at"]
