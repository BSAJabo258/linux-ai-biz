"""One Jarvis card per session (sessions.card_* and publish, assistant session_review): every
clip on it, the owner's title, platforms and YouTube privacy; Accept posts the YouTube clips
once and queues the rest for their own cards; Not now keeps them waiting."""

from __future__ import annotations

import pytest

from bau import sessions
from tests.test_publishing_youtube import FakeYouTube

OWNER = "human:owner"


def ready_job(home, ai_made=True, n=2):
    src = home / "in.mp4"
    src.write_bytes(b"a recording")
    job = sessions.add(home, src, "Liv", OWNER, consent=True, ai_made=ai_made,
                       started_at="2026-12-30T21:00:00+00:00")
    d = home / "sessions" / job["job_id"]
    (d / "versions").mkdir()
    clips = []
    for i in range(1, n + 1):
        plain = d / f"clip_{i:02d}.mp4"
        plain.write_bytes(b"plain %d" % i)
        branded = d / "versions" / f"clip_{i:02d}_9x16.mp4"
        branded.write_bytes(b"branded %d" % i)
        clips.append({"file": str(plain.relative_to(home)), "start": 60.0 * i, "end": 60.0 * i
                      + 30, "seconds": 30.0, "words": f"moment number {i}",
                      "versions": {"9:16": {"file": str(branded.relative_to(home))}}})
    job["outputs"] = {"clips": clips, "highlight": {"seconds": 60.0}}
    job["status"], job["done"] = "REVIEW", list(sessions.STEPS)
    sessions._save(home, job)
    return job


def test_publish_posts_youtube_once_and_leaves_tiktok_on_its_own_card(tmp_path):
    from bau.publishing import Hub
    job = ready_job(tmp_path)
    yt = FakeYouTube()
    hub = Hub(tmp_path, clients={"youtube": yt})
    with pytest.raises(PermissionError):
        sessions.publish(tmp_path, job["job_id"], ["youtube"], "agent:jarvis", "Liv", "public",
                         hub=hub)
    with pytest.raises(sessions.SessionError, match="who sees"):
        sessions.publish(tmp_path, job["job_id"], ["youtube"], OWNER, "Liv", "", hub=hub)
    with pytest.raises(sessions.SessionError, match="pick where"):
        sessions.publish(tmp_path, job["job_id"], ["myspace"], OWNER, "Liv", "public", hub=hub)
    r = sessions.publish(tmp_path, job["job_id"], ["youtube"], OWNER, "Liv live", "unlisted",
                         hub=hub)
    assert [p["url"] for p in r["posted"]] == ["https://www.youtube.com/shorts/vid1"] * 2
    assert [u["title"] for u in yt.uploads] == ["Liv live (1/2)", "Liv live (2/2)"]
    assert all(u["synthetic"] and u["privacy"] == "unlisted" and u["kids"] is False
               for u in yt.uploads)
    assert sessions.get(tmp_path, job["job_id"])["status"] == "POSTED"
    sent = tmp_path / "artifacts" / "media" / f"{job['job_id']}_clip_01.mp4"
    assert sent.read_bytes() == b"branded 1"           # the captioned, branded version
    with pytest.raises(sessions.SessionError):         # a posted job is not sent twice
        sessions.publish(tmp_path, job["job_id"], ["youtube"], OWNER, "Liv", "public", hub=hub)
    assert len(yt.uploads) == 2


def test_a_youtube_failure_stops_and_the_rest_wait(tmp_path):
    from bau.publishing import Hub
    job = ready_job(tmp_path)
    hub = Hub(tmp_path, clients={"youtube": FakeYouTube(fail="quota exceeded")})
    r = sessions.publish(tmp_path, job["job_id"], ["youtube"], OWNER, "Liv", "public", hub=hub)
    assert r["posted"] == [] and "quota exceeded" in r["stopped"]
    assert len(r["waiting"]) == 2
    assert sessions.get(tmp_path, job["job_id"])["status"] == "QUEUED"


def test_the_card_shows_every_clip_and_accept_sends_them(tmp_path, monkeypatch):
    from bau.assistant import Assistant
    job = ready_job(tmp_path)
    j = Assistant(tmp_path)
    yt = FakeYouTube()
    j.clients = {"youtube": yt}
    cards = [c for c in j.setup_waiting() if c["tool"] == "session_review"]
    assert len(cards) == 1
    card = cards[0]
    assert "2 clips ready" in card["summary"] and "moment number 2" in card["summary"]
    assert "AI-made label: ON" in card["summary"] and card["preview"] and not card["voice"]
    assert [f["name"] for f in card["form"]["fields"]] == ["title", "where", "privacy", "kids"]
    assert ["youtube,tiktok", "YouTube Shorts and TikTok"] in card["form"]["fields"][1][
        "options"]
    assert j.pending[card["id"]].preview.endswith("clip_01_9x16.mp4")
    j.confirm(card["id"], False, OWNER)                 # Not now: still waiting, asked later
    assert sessions.get(tmp_path, job["job_id"])["status"] == "REVIEW"
    assert not [c for c in j.setup_waiting() if c["tool"] == "session_review"]
    j.setup_snoozed.clear()
    card = next(c for c in j.setup_waiting() if c["tool"] == "session_review")
    assert j.confirm(card["id"], True, OWNER, choices={"title": "Liv live", "where": "youtube",
                                                       "privacy": "public"}).get("retry")
    out = j.confirm(card["id"], True, OWNER, choices={"title": "Liv live", "where": "youtube",
                                                      "privacy": "public", "kids": "no"})
    assert out["done"] and "2 up on YouTube" in out["result"]["said"]
    assert len(yt.uploads) == 2
    assert not [c for c in j.setup_waiting() if c["tool"] == "session_review"]   # posted


def test_tiktok_clips_wait_in_its_queue_with_the_policy_gate_run(tmp_path):
    from bau.publishing import Hub
    job = ready_job(tmp_path, n=1)
    yt = FakeYouTube()
    r = sessions.publish(tmp_path, job["job_id"], ["youtube", "tiktok"], OWNER, "Liv live",
                         "public", hub=Hub(tmp_path, clients={"youtube": yt}))
    assert len(r["posted"]) == 1 and r["waiting"] == [{"platform": "tiktok",
                                                       "clip": job["outputs"]["clips"][0]["file"]}]
    q = sessions.get(tmp_path, job["job_id"])["outputs"]["queued"]
    tk = next(x for x in q if x["platform"] == "tiktok")
    from bau.tiktok import TikTokQueue
    item = next(i for i in TikTokQueue(tmp_path).pending() if i.item_id == tk["item_id"])
    assert item.is_aigc is True and item.checks.get("gate") not in (None, "UNKNOWN")
