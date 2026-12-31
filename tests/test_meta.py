"""Instagram Reels and Facebook Page Reels (src/bau/meta.py, the hub's adapters): a fake Graph
API that answers only the calls Meta's pages describe (read 2026-12-30), so a wrong host, path,
header or field fails here."""

from __future__ import annotations

import json
import urllib.parse

import pytest

from bau import meta as M
from bau import sessions
from tests.test_publishing_youtube import FakeYouTube
from tests.test_session_card import ready_job

OWNER = "human:owner"
G = M.GRAPH


class FakeGraph:
    def __init__(self, pages=1, ig=True, ig_status=("IN_PROGRESS", "FINISHED"), fb_ok=True):
        self.calls, self.uploads = [], []
        self.pages, self.ig = pages, ig
        self.ig_status = list(ig_status)
        self.fb_ok = fb_ok

    def request(self, method, url, headers, body=None):
        parts = urllib.parse.urlsplit(url)
        q = dict(urllib.parse.parse_qsl(parts.query or (body.decode() if body and method ==
                                                        "POST" and parts.netloc ==
                                                        "graph.facebook.com" else "")))
        self.calls.append((method, parts.netloc, parts.path, q))
        if parts.netloc == "rupload.facebook.com":
            assert headers["Authorization"].startswith("OAuth ") and headers["offset"] == "0"
            assert headers["file_size"] == str(len(body))
            self.uploads.append((parts.path, body))
            return 200, {}, b'{"success": true}'
        path = parts.path.removeprefix(f"/{M.VERSION}")
        ans: dict = {}
        if path == "/oauth/access_token":
            ans = ({"access_token": "short"} if "code" in q else
                   {"access_token": "long", "expires_in": 5183944})
            if "fb_exchange_token" in q:
                assert q["grant_type"] == "fb_exchange_token" and q["fb_exchange_token"] == "short"
        elif path == "/me/accounts":
            assert q["access_token"] == "long"
            ans = {"data": [{"id": f"p{i}", "name": f"Page {i}", "access_token": f"pt{i}",
                             "tasks": ["CREATE_CONTENT"]} for i in range(1, self.pages + 1)]}
        elif path.startswith("/p") and q.get("fields", "").startswith("instagram_business_acc") \
                or q.get("fields") == "name,instagram_business_account":
            ans = {"id": path[1:], "name": "Page 1"}
            if self.ig:
                ans["instagram_business_account"] = {"id": "ig1"}
        elif path == "/ig1/media":
            assert q["media_type"] == "REELS" and q["upload_type"] == "resumable"
            ans = {"id": "c1"}
        elif path == "/c1":
            assert q["fields"] == "status_code"
            ans = {"status_code": self.ig_status.pop(0)}
        elif path == "/ig1/media_publish":
            assert q["creation_id"] == "c1"
            ans = {"id": "m1"}
        elif path == "/p1/video_reels" and q.get("upload_phase") == "start":
            ans = {"video_id": "v1", "upload_url": "https://rupload.facebook.com/video-upload/v1"}
        elif path == "/v1":
            ans = {"status": {"video_status": "processing",
                              "uploading_phase": {"status": "complete"}}}
        elif path == "/p1/video_reels" and q.get("upload_phase") == "finish":
            assert q["video_id"] == "v1" and q["video_state"] == "PUBLISHED"
            ans = {"success": self.fb_ok, "post_id": "p1_99"} if self.fb_ok else \
                {"success": False, "message": "rate limited"}
        else:
            return 400, {}, json.dumps({"error": {"message": f"unexpected {method} {path}"}}
                                       ).encode()
        return 200, {}, json.dumps(ans).encode()


def client(tmp_path, graph):
    return M.MetaClient(tmp_path, http=graph, creds=("app", "secret"), sleep=lambda s: None)


def signed_in(tmp_path, graph):
    c = client(tmp_path, graph)
    c.exchange("code", "http://127.0.0.1:3458/")
    return c


def test_sign_in_keeps_the_page_token_and_its_instagram_account(tmp_path):
    g = FakeGraph()
    c = client(tmp_path, g)
    url = c.authorize_url("http://127.0.0.1:3458/", "st")
    assert url.startswith("https://www.facebook.com/v27.0/dialog/oauth?")
    q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
    assert q["client_id"] == "app" and q["state"] == "st"
    assert set(q["scope"].split(",")) == set(M.SCOPES)
    out = c.exchange("code", "http://127.0.0.1:3458/")
    assert out == {"pages": [{"id": "p1", "name": "Page 1", "instagram": "ig1"}],
                   "picked": "p1"}
    assert "token" not in json.dumps(out)                         # nothing secret shown
    assert c.connected("facebook") and c.connected("instagram")
    code_call = next(x for x in g.calls if "code" in x[3])
    assert code_call[3]["redirect_uri"] == "http://127.0.0.1:3458/"


def test_several_pages_wait_for_the_owner_to_pick_one(tmp_path):
    c = signed_in(tmp_path, FakeGraph(pages=2))
    assert not c.connected()
    with pytest.raises(M.MetaError, match="bau meta page"):
        c.page()
    with pytest.raises(M.MetaError):
        c.pick_page("p9")
    assert c.pick_page("p2")["name"] == "Page 2" and c.connected()


def test_instagram_reel_follows_metas_steps_with_the_ai_flag(tmp_path):
    g = FakeGraph()
    c = signed_in(tmp_path, g)
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"VIDEO")
    out = c.post_instagram_reel(video, "Liv live\n\nAI-generated", synthetic=True)
    assert out["media_id"] == "m1" and out["ai_label_sent"] is True
    create = next(x for x in g.calls if x[2].endswith("/ig1/media"))
    assert create[3]["is_ai_generated"] == "true" and create[3]["access_token"] == "pt1"
    assert g.uploads == [(f"/ig-api-upload/{M.VERSION}/c1", b"VIDEO")]
    order = [x[1].split(".")[0] + ":" + x[2].rsplit("/", 1)[-1] for x in g.calls[-5:]]
    assert order == ["graph:media", "rupload:c1", "graph:c1", "graph:c1",
                     "graph:media_publish"]                       # waited for FINISHED


def test_an_instagram_reel_that_never_finishes_is_not_published(tmp_path):
    g = FakeGraph(ig_status=["IN_PROGRESS"] * M.IG_CHECKS)
    c = signed_in(tmp_path, g)
    v = tmp_path / "clip.mp4"
    v.write_bytes(b"V")
    with pytest.raises(M.MetaError, match="five minutes"):
        c.post_instagram_reel(v, "x", synthetic=False)
    assert not any(x[2].endswith("media_publish") for x in g.calls)
    create = next(x for x in g.calls if x[2].endswith("/ig1/media"))
    assert "is_ai_generated" not in create[3]


def test_facebook_reel_start_upload_finish(tmp_path):
    g = FakeGraph()
    c = signed_in(tmp_path, g)
    v = tmp_path / "clip.mp4"
    v.write_bytes(b"FB")
    out = c.post_facebook_reel(v, "words\n\nAI-generated", "Liv live", synthetic=True)
    assert out == {"video_id": "v1", "post_id": "p1_99", "page": "Page 1",
                   "ai_label_sent": True}
    assert g.uploads == [(f"/video-upload/{M.VERSION}/v1", b"FB")]
    fin = next(x for x in g.calls if x[3].get("upload_phase") == "finish")
    assert fin[3]["is_ai_generated"] == "true" and fin[3]["title"] == "Liv live"
    g2 = FakeGraph(fb_ok=False)
    with pytest.raises(M.MetaError, match="rate limited"):
        signed_in(tmp_path / "b", g2).post_facebook_reel(v, "", "t", synthetic=False)


def test_the_session_card_posts_to_instagram_and_facebook_once(tmp_path):
    from bau.publishing import Hub
    g = FakeGraph(ig_status=["FINISHED", "FINISHED"])
    meta = signed_in(tmp_path, g)
    job = ready_job(tmp_path, n=2)
    hub = Hub(tmp_path, clients={"instagram": meta, "facebook": meta, "youtube": FakeYouTube()})
    r = sessions.publish(tmp_path, job["job_id"], ["instagram", "facebook"], OWNER,
                         "Liv live", "", hub=hub)                 # no YouTube: no privacy
    assert r["stopped"] is None and r["waiting"] == []
    assert sorted(p["platform"] for p in r["posted"]) == ["facebook"] * 2 + ["instagram"] * 2
    caption = next(x for x in g.calls if x[2].endswith("/ig1/media"))[3]["caption"]
    assert caption.startswith("Liv live (1/2)") and caption.endswith("AI-generated")
    assert sessions.get(tmp_path, job["job_id"])["status"] == "POSTED"
    q = sessions.get(tmp_path, job["job_id"])["outputs"]["queued"]
    assert {x["result"].get("media_id") or x["result"].get("video_id") for x in q} == {"m1", "v1"}


def test_facebook_refuses_clips_outside_three_to_ninety_seconds(tmp_path):
    job = ready_job(tmp_path, n=1)
    j = sessions.get(tmp_path, job["job_id"])
    j["outputs"]["clips"][0]["seconds"] = 120.0
    sessions._save(tmp_path, j)
    with pytest.raises(sessions.SessionError, match="3 to 90"):
        sessions.publish(tmp_path, job["job_id"], ["facebook"], OWNER, "Liv", "")


def test_the_jarvis_card_asks_yes_or_no_per_platform(tmp_path):
    from bau.assistant import Assistant
    g = FakeGraph(ig_status=["FINISHED"])
    meta = signed_in(tmp_path, g)
    ready_job(tmp_path, n=1)
    j = Assistant(tmp_path)
    yt = FakeYouTube()
    j.clients = {"youtube": yt, "instagram": meta, "facebook": meta}
    card = next(c for c in j.setup_waiting() if c["tool"] == "session_review")
    names = [f["name"] for f in card["form"]["fields"]]
    assert names == ["title", "to_youtube", "to_tiktok", "to_instagram", "to_facebook",
                     "privacy", "kids"]
    out = j.confirm(card["id"], True, OWNER, choices={
        "title": "Liv live", "to_youtube": "yes", "to_tiktok": "no", "to_instagram": "yes",
        "to_facebook": "no", "privacy": "public", "kids": "no"})
    said = out["result"]["said"]
    assert "1 on YouTube Shorts" in said and "1 on Instagram Reels" in said
    assert len(yt.uploads) == 1 and not any(x[3].get("upload_phase") for x in g.calls)


def test_platform_status_shows_both_rows_honestly(tmp_path, monkeypatch):
    from bau import platforms as P
    monkeypatch.setattr(M, "app_credentials", lambda *a, **k: ("app", "secret"))
    rows = {r["platform"]: r for r in P.connections(tmp_path)}
    assert rows["instagram"]["status"] == rows["facebook"]["status"] == "OWNER-ACTION-REQUIRED"
    assert rows["facebook"]["fix"] == "bau meta login"
    signed_in(tmp_path, FakeGraph(ig=False))
    rows = {r["platform"]: r for r in P.connections(tmp_path)}
    assert rows["facebook"]["status"] == "CONNECTED"
    assert rows["instagram"]["status"] == "OWNER-ACTION-REQUIRED"
    assert "Instagram professional account" in rows["instagram"]["fix"]
