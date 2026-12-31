"""Views back onto session clips (sessions.refresh_results, youtube.stats) and into bau money:
read only with a sign-in that may read, written with the time read, never projected."""

from __future__ import annotations

import datetime as dt
import json
import urllib.parse

import pytest

from bau import sessions
from bau import youtube as Y
from tests.test_publishing_youtube import FakeYouTube
from tests.test_session_card import ready_job

OWNER = "human:owner"
T0 = dt.datetime(2026, 12, 31, 12, tzinfo=dt.UTC)


class FakeStats:
    def __init__(self, items, fail=None):
        self.items, self.fail, self.asked = items, fail, []

    def stats(self, ids):
        self.asked.append(list(ids))
        if self.fail:
            raise Y.YouTubeError(self.fail)
        return {i: self.items[i] for i in ids if i in self.items}


def posted_job(home, n=2):
    from bau.publishing import Hub
    job = ready_job(home, n=n)
    sessions.publish(home, job["job_id"], ["youtube"], OWNER, "Liv", "public",
                     hub=Hub(home, clients={"youtube": FakeYouTube()}))
    return job


def test_views_are_read_written_with_the_time_and_not_reread_too_soon(tmp_path):
    job = posted_job(tmp_path)
    yt = FakeStats({"vid1": {"views": 120, "likes": 9, "comments": 2}})
    out = sessions.refresh_results(tmp_path, yt, now=T0)
    assert out["read"] == 2 and yt.asked == [["vid1", "vid1"]]
    q = sessions.get(tmp_path, job["job_id"])["outputs"]["queued"]
    assert all(x["results"] == {"views": 120, "likes": 9, "comments": 2,
                                "read_at": T0.isoformat(timespec="seconds"),
                                "from": "YouTube"} for x in q)
    assert sessions.refresh_results(tmp_path, yt, now=T0 + dt.timedelta(hours=1))["read"] == 0
    assert len(yt.asked) == 1                                    # not again within 6 hours
    sessions.refresh_results(tmp_path, yt, now=T0 + dt.timedelta(hours=7))
    assert len(yt.asked) == 2
    s = sessions.results_summary(tmp_path)
    assert s["platforms"]["youtube"] == {"posted": 2, "views": 240, "read": 2,
                                         "last_read": (T0 + dt.timedelta(hours=7)).isoformat(
                                             timespec="seconds")}


def test_a_failed_read_keeps_the_old_numbers_and_says_why(tmp_path):
    job = posted_job(tmp_path, n=1)
    sessions.refresh_results(tmp_path, FakeStats({"vid1": {"views": 5}}), now=T0)
    out = sessions.refresh_results(tmp_path, FakeStats({}, fail="quota"),
                                   now=T0 + dt.timedelta(hours=8))
    assert out["read"] == 0 and "quota" in out["problems"][0]
    q = sessions.get(tmp_path, job["job_id"])["outputs"]["queued"][0]
    assert q["results"]["views"] == 5                            # nothing made up or lost


def test_a_removed_video_is_said_not_counted(tmp_path):
    job = posted_job(tmp_path, n=1)
    sessions.refresh_results(tmp_path, FakeStats({}), now=T0)
    q = sessions.get(tmp_path, job["job_id"])["outputs"]["queued"][0]
    assert "views" not in q["results"] and "no longer" in q["results"]["note"]
    assert sessions.results_summary(tmp_path)["platforms"]["youtube"]["views"] == 0


def test_youtube_stats_needs_the_read_scope_and_asks_videos_list(tmp_path):
    class G:
        def __init__(self):
            self.urls = []

        def request(self, method, url, headers, body=None, timeout=600):
            self.urls.append(url)
            ids = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))["id"]
            items = [{"id": i, "statistics": {"viewCount": "42", "likeCount": "3",
                                              "commentCount": "1"}} for i in ids.split(",")]
            return 200, {}, json.dumps({"items": items}).encode()
    g = G()
    c = Y.YouTubeClient(tmp_path, http=g, creds=("id", "secret"))
    c.store.save({"access_token": "a", "refresh_token": "r", "expires_at": 9e18,
                  "scope": Y.SCOPE})
    assert not c.can_read()
    with pytest.raises(Y.YouTubeError, match="login once more"):
        c.stats(["v1"])
    c.store.save({"access_token": "a", "refresh_token": "r", "expires_at": 9e18,
                  "scope": f"{Y.SCOPE} {Y.READ_SCOPE}"})
    got = c.stats([f"v{i}" for i in range(60)])
    assert got["v59"] == {"views": 42, "likes": 3, "comments": 1}
    assert len(g.urls) == 2 and g.urls[0].startswith(Y.STATS_URL + "?part=statistics")
    url = c.authorize_url("http://127.0.0.1:3457", "s", "c")
    scope = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))["scope"]
    assert scope.split() == [Y.SCOPE, Y.READ_SCOPE]


def test_bau_money_shows_the_sessions_channel_with_views(tmp_path):
    from bau import money
    posted_job(tmp_path, n=1)
    sessions.refresh_results(tmp_path, FakeStats({"vid1": {"views": 77}}), now=T0)
    ch = next(c for c in money.channels(tmp_path, probe=lambda what: False)
              if c["channel"].startswith("Creator sessions"))
    assert "77 views" in ch["happened"] and ch["received_usd"] is None
    assert ch["next_fix"].startswith("bau session watch add")
