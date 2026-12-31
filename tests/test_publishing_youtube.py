"""YouTube Shorts in the publishing hub (publishing.YouTubeAdapter) and a session's clips sent to
the queues (sessions.queue). YouTube itself is faked; nothing is uploaded."""

from __future__ import annotations

import json

import pytest

from bau import sessions
from bau import youtube as Y
from bau.audit import AuditLog
from bau.publishing import ADAPTERS, Hub, _synthetic


class FakeYouTube:
    def __init__(self, echo=True, fail=None):
        self.uploads, self.echo, self.fail = [], echo, fail

    def connected(self):
        return True

    def upload_short(self, video, title, description, tags, privacy, made_for_kids,
                     synthetic=False):
        if self.fail:
            raise Y.YouTubeError(self.fail)
        self.uploads.append({"video": video.name, "title": title, "privacy": privacy,
                             "kids": made_for_kids, "synthetic": synthetic})
        out = {"id": "vid1", "url": "https://www.youtube.com/shorts/vid1", "privacy": privacy}
        if synthetic:
            out["ai_label"] = self.echo
        return out


def _hub(home, yt):
    return Hub(home, AuditLog(home / "audit.jsonl", key=b""), {"youtube": yt})


def _video(home, name="clip.mp4", data=b"\x00\x00\x00\x18ftypmp42clip"):
    p = home / "artifacts" / "media" / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)
    return p


def test_youtube_is_a_hub_platform():
    assert ADAPTERS["youtube"].label == "YouTube Shorts"


def test_queue_card_and_post_once(tmp_path):
    yt = FakeYouTube()
    hub = _hub(tmp_path, yt)
    [r] = hub.queue(_video(tmp_path), ["youtube"], "human:owner", title="Big moment",
                    description="what a night", is_aigc=True)
    assert r["ok"] and r["ai_label"] is True
    a = hub.adapter("youtube")
    assert [p["item_id"] for p in hub.pending() if p["platform"] == "youtube"] == [r["item_id"]]
    card = a.card(r["item_id"])
    assert "AI-made label (altered or synthetic content): ON" in card["summary"]
    assert [o[0] for o in card["form"]["fields"][0]["options"]] == ["public", "unlisted",
                                                                    "private"]
    assert "error" in a.post(r["item_id"], {}, "human:owner")        # no privacy, no default
    assert "error" in a.post(r["item_id"], {"privacy": "public"}, "process:autopilot")
    done = a.post(r["item_id"], {"privacy": "unlisted"}, "human:owner")
    assert done["status"] == "POSTED" and done["result"]["url"].endswith("vid1")
    assert yt.uploads == [{"video": "clip.mp4", "title": "Big moment", "privacy": "unlisted",
                           "kids": False, "synthetic": True}]
    again = a.post(r["item_id"], {"privacy": "unlisted"}, "human:owner")
    assert "not waiting" in again["error"] and len(yt.uploads) == 1


def test_unconfirmed_ai_label_is_said(tmp_path):
    hub = _hub(tmp_path, FakeYouTube(echo=False))
    [r] = hub.queue(_video(tmp_path), ["youtube"], "human:owner", title="t", is_aigc=True)
    done = hub.adapter("youtube").post(r["item_id"], {"privacy": "private"}, "human:owner")
    assert "did not confirm the AI label" in done["result"]["warning"]


def test_hold_changed_video_and_failure(tmp_path):
    yt = FakeYouTube()
    hub = _hub(tmp_path, yt)
    v = _video(tmp_path)
    [r] = hub.queue(v, ["youtube"], "human:owner", title="t", is_aigc=True)
    a = hub.adapter("youtube")
    (tmp_path / "governor").mkdir()
    (tmp_path / "governor" / "hold.json").write_text(json.dumps({"reason": "spend limit"}))
    assert "HOLD" in a.post(r["item_id"], {"privacy": "public"}, "human:owner")["error"]
    (tmp_path / "governor" / "hold.json").unlink()
    v.write_bytes(b"something else")
    assert "changed" in a.post(r["item_id"], {"privacy": "public"}, "human:owner")["error"]
    assert yt.uploads == []
    [r2] = hub.queue(v, ["youtube"], "human:owner", title="t2", is_aigc=True)
    bad = _hub(tmp_path, FakeYouTube(fail="quota exceeded")).adapter("youtube")
    out = bad.post(r2["item_id"], {"privacy": "public"}, "human:owner")
    assert out["status"] == "FAILED" and "quota" in out["error"]


def test_only_files_in_artifacts(tmp_path):
    outside = tmp_path / "elsewhere.mp4"
    outside.write_bytes(b"x")
    with pytest.raises(Y.YouTubeError, match="artifacts"):
        _hub(tmp_path, FakeYouTube()).queue(outside, ["youtube"], "human:owner", title="t")


def test_label_stays_on_when_in_doubt(tmp_path):
    v = _video(tmp_path)
    assert _synthetic(v, None) is True                       # no provenance record
    assert _synthetic(v, False) is False                     # the owner: human-made
    v.with_suffix(".mp4.provenance.json").write_text(json.dumps({"ai_generated": False}))
    assert _synthetic(v, None) is False


class FakeGoogle:
    """Google's token and upload answers; the upload echoes the status it was sent."""

    def __init__(self):
        self.meta = []

    def request(self, method, url, headers, body=None, timeout=600):
        if url == Y.TOKEN_URL:
            return 200, {}, json.dumps({"access_token": "at", "expires_in": 3599,
                                        "refresh_token": "rt", "scope": Y.SCOPE}).encode()
        if method == "POST" and url == Y.UPLOAD_URL:
            self.meta.append(json.loads(body))
            return 200, {"location": "https://upload.example/s"}, b""
        if method == "PUT":
            return 201, {}, json.dumps({"id": "v1", "status": self.meta[-1]["status"]}).encode()
        raise AssertionError(url)


def test_upload_declares_and_checks_synthetic_media(tmp_path):
    g = FakeGoogle()
    c = Y.YouTubeClient(tmp_path, g, creds=("cid", "secret"), sleep=lambda s: None)
    c.exchange("code-1", "http://127.0.0.1:3457", "verifier")
    v = _video(tmp_path)
    out = c.upload_short(v, "t", "d", [], "private", made_for_kids=False, synthetic=True)
    assert g.meta[-1]["status"]["containsSyntheticMedia"] is True
    assert out["ai_label"] is True                           # echoed back
    plain = c.upload_short(v, "t", "d", [], "private", made_for_kids=False)
    assert "containsSyntheticMedia" not in g.meta[-1]["status"] and "ai_label" not in plain


def _job(home, ai_made=True, status="REVIEW"):
    job_id = "ss_test000001"
    d = home / "sessions" / job_id / "clips"
    d.mkdir(parents=True)
    clips = []
    for n in (1, 2):
        f = d / f"clip_{n:02d}.mp4"
        f.write_bytes(b"\x00\x00\x00\x18ftypmp42" + bytes([n]))
        clips.append({"file": str(f.relative_to(home)), "start": 0, "end": 10,
                      "words": f"line {n}"})
    job = {"job_id": job_id, "creator": "Liv", "ai_made": ai_made, "status": status,
           "source": {"sha256": "x"}, "outputs": {"clips": clips}, "done": [], "errors": []}
    (home / "sessions" / job_id / "job.json").write_text(json.dumps(job))
    return job_id


def test_session_clips_go_to_the_queues_once(tmp_path):
    hub = _hub(tmp_path, FakeYouTube())
    job_id = _job(tmp_path)
    job = sessions.queue(tmp_path, job_id, ["youtube"], "human:owner", "Liv live", hub=hub)
    assert job["status"] == "QUEUED" and len(job["outputs"]["queued"]) == 2
    waiting = hub.adapter("youtube").pending()
    assert sorted(w["title"] for w in waiting) == ["Liv live (1/2)", "Liv live (2/2)"]
    assert all(w["ai_label"] for w in waiting)
    item = hub.adapter("youtube").queue.get(waiting[0]["item_id"])
    assert item["description"] in ("line 1", "line 2")
    again = sessions.queue(tmp_path, job_id, ["youtube"], "human:owner", "Liv live", hub=hub)
    assert len(again["outputs"]["queued"]) == 2 and len(hub.adapter("youtube").pending()) == 2


def test_session_queue_needs_the_owner_and_a_reviewed_job(tmp_path):
    hub = _hub(tmp_path, FakeYouTube())
    job_id = _job(tmp_path, status="RUNNING")
    with pytest.raises(PermissionError):
        sessions.queue(tmp_path, job_id, ["youtube"], "process:autopilot", "t", hub=hub)
    with pytest.raises(sessions.SessionError, match="REVIEW"):
        sessions.queue(tmp_path, job_id, ["youtube"], "human:owner", "t", hub=hub)
