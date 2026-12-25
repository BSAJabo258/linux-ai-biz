"""The chopify engine for campaign clips (src/bau/clips.py, docs/CLIPS.md). chopify itself is
faked: a folder shaped like its install and a fake of its agent CLI (NDJSON, last line the
answer). yt-dlp is faked as in test_campaign_clips; ffmpeg is real when this computer has it."""

import json
import subprocess
from pathlib import Path

import pytest
from test_campaign_clips import (
    PUBLIC,
    STREAM,
    FakeYtdlp,
    campaign,
    home,  # noqa: F401  (the fixture)
    needs_ffmpeg,
    small,  # noqa: F401  (the fixture)
)

from bau import clips as C

CID = "kai-cenat-gta-6"


def install(root: Path, models: bool = True) -> Path:
    """A folder shaped like chopify's install: agent.py, .venv/bin/python, its models."""
    d = root / "chopify"
    (d / ".venv" / "bin").mkdir(parents=True)
    (d / "agent.py").write_text("# the fake never runs this\n")
    py = d / ".venv" / "bin" / "python"
    py.write_text("#!/bin/sh\nexit 1\n")
    py.chmod(0o755)
    if models:
        (d / "models" / C.CHOP_ASR).mkdir(parents=True)
        (d / "models" / C.CHOP_FACES).write_bytes(b"onnx")
    return d


class FakeChopify(FakeYtdlp):
    """yt-dlp as in FakeYtdlp, plus chopify's agent CLI: it finds one clip from 20 s to 30 s
    of the minutes it is given and renders it vertical with real ffmpeg."""

    def __init__(self, candidates=((20.0, 30.0),), fail=""):
        super().__init__()
        self.candidates, self.fail, self.chop = list(candidates), fail, []

    def __call__(self, args, **kw):
        if not str(args[1] if len(args) > 1 else "").endswith("agent.py"):
            return super().__call__(args, **kw)
        self.chop.append((args[2:], kw))
        op = " ".join(args[2:4])

        def answer(data=None, error=""):
            line = ({"event": "error", "code": "PROCESS_FAILED", "message": error} if error
                    else {"event": "result", "op": op, "data": data})
            return subprocess.CompletedProcess(args, 1 if error else 0,
                                               '{"event": "progress"}\n' + json.dumps(line),
                                               "")
        if op == self.fail:
            return answer(error="ffmpeg exploded")
        if op == "project create":
            work = Path(args[args.index("--workdir") + 1])
            project = work / "p1"
            project.mkdir(parents=True)
            return answer({"id": "p1", "path": str(project), "status": "new"})
        if op == "project prepare":
            return answer({"candidates": [{"start": a, "end": b, "overall": 7.0}
                                          for a, b in self.candidates]})
        if op == "project render":
            out = Path(args[args.index("--out") + 1])
            out.mkdir(parents=True)
            mp4 = out / "001-best.mp4"
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                            "testsrc=size=108x192:rate=15:d=10", "-f", "lavfi", "-i",
                            "sine=f=440:d=10", "-c:v", "libx264", "-preset", "ultrafast",
                            "-c:a", "aac", "-shortest", str(mp4)], check=True)
            return answer({"exports": [str(out / "001-best.srt"), str(mp4)]})
        raise AssertionError(op)


def events(root, kind):
    p = root / "audit" / "chain.jsonl"
    return [json.loads(x) for x in p.read_text().splitlines()
            if json.loads(x).get("event") == kind] if p.exists() else []


def test_the_owner_picks_the_engine_per_campaign(home):  # noqa: F811
    assert campaign(home)["engine"] == "loudness"                  # the default
    assert campaign(home, engine="chopify")["engine"] == "chopify"
    with pytest.raises(C.ClipError, match="engine"):
        campaign(home, engine="something-else")


def test_chopify_is_found_only_where_the_service_can_run_it(home, tmp_path,  # noqa: F811
                                                            monkeypatch):
    monkeypatch.setattr(C, "CHOP_PLACES", ())
    monkeypatch.delenv("BAU_CHOPIFY_DIR", raising=False)
    assert C.chopify_dir(home) is None and "not installed" in C.chopify_ready(home)
    d = install(home / "tools")                                     # BAU_HOME/tools/chopify
    assert C.chopify_dir(home) == d and C.chopify_ready(home) is None
    (d / ".venv" / "bin" / "python").chmod(0o644)                   # its python cannot run
    assert C.chopify_dir(home) is None
    other = install(tmp_path / "elsewhere", models=False)
    monkeypatch.setenv("BAU_CHOPIFY_DIR", str(other))
    assert C.chopify_dir(home) == other
    assert "speech-to-text model" in C.chopify_ready(home)          # never downloads it
    (other / "models" / C.CHOP_ASR).mkdir(parents=True)
    assert "face model" in C.chopify_ready(home)


@needs_ffmpeg
def test_chopify_cuts_inside_the_loud_minutes_with_the_same_checks(home, small,  # noqa: F811
                                                                   monkeypatch):
    from bau import youtube
    from bau.assistant import Assistant
    monkeypatch.setattr(C, "CHOP_PLACES", ())
    monkeypatch.setenv("BAU_CHOPIFY_DIR", str(install(home)))
    monkeypatch.setenv("YOUTUBE_CLIENT_SECRET", "s3cret")
    campaign(home, engine="chopify", seconds=40)
    fake = FakeChopify()
    item = C.make(home, CID, STREAM, fake, count=1, resolve=PUBLIC)[0]
    # yt-dlp fetched the sound, then only the minutes around the shout at 140 s
    a, b = (float(x) for x in next(x for x in fake.calls if "--download-sections" in x)[
        next(x for x in fake.calls if "--download-sections" in x).index(
            "--download-sections") + 1][1:].split("-"))
    assert a <= 140 <= b and b - a > 40
    # chopify's clip is 20-30 s into those minutes: the card says where in the stream
    assert item["engine"] == "chopify"
    assert (item["start"], item["end"]) == (round(a + 20, 1), round(a + 30, 1))
    assert 9 <= item["seconds"] <= 11
    assert C.problems(home, item) == []                             # disclosure, caption, tags
    assert item["title"].endswith("#ad") and "Paid clip" in item["description"]
    # chopify got the downloaded file, never a link; no keys; no downloads of its own
    create = next(c for c in fake.chop if c[0][:2] == ["project", "create"])
    source = create[0][create[0].index("--source") + 1]
    assert source.endswith(".mp4") and "bau-clips-" in source and "://" not in source
    opts = json.loads(create[0][create[0].index("--options-json") + 1])
    assert opts["aspect"] == "9:16" and opts["max_len"] == 40 and opts["llm"] is None
    for _, kw in fake.chop:
        assert kw["env"]["HF_HUB_OFFLINE"] == "1" and "YOUTUBE_CLIENT_SECRET" not in kw["env"]
        assert kw["env"]["CHOPIFY_MODELS_DIR"].endswith("chopify/models")
    assert events(home, "clips.made")[-1]["data"]["engine"] == "chopify"
    # and the owner's card says which engine cut it
    monkeypatch.setattr(youtube, "YouTubeClient", lambda h=None: object())
    j = Assistant(home)
    card = next(c for c in j.setup_waiting() if c["tool"] == "clip_post")
    assert "cut by chopify" in card["summary"] and "within 30 minutes" in card["summary"]


@needs_ffmpeg
@pytest.mark.parametrize("why", ["not ready", "finds nothing", "fails"])
def test_without_a_chopify_clip_the_loudness_cut_is_made_and_said(home, small,  # noqa: F811
                                                                  monkeypatch, why):
    monkeypatch.setattr(C, "CHOP_PLACES", ())
    monkeypatch.setenv("BAU_CHOPIFY_DIR", str(install(home, models=why != "not ready")))
    campaign(home, engine="chopify", seconds=10)
    fake = FakeChopify(candidates=() if why == "finds nothing" else ((20.0, 30.0),),
                       fail="project prepare" if why == "fails" else "")
    item = C.make(home, CID, STREAM, fake, count=1, resolve=PUBLIC)[0]
    assert item["engine"] == "loudness"
    assert item["start"] <= 140 <= item["end"] and 9 <= item["seconds"] <= 11  # the shout
    assert C.problems(home, item) == []
    assert events(home, "clips.made")[-1]["data"]["engine"] == "loudness"
    if why == "not ready":
        assert fake.chop == []                                      # chopify never started
        assert "speech-to-text" in events(home, "clips.engine_fallback")[-1]["data"]["why"]
    elif why == "fails":
        assert "ffmpeg exploded" in events(home, "clips.engine_fallback")[-1]["data"]["why"]


def test_the_command_line_offers_both_engines():
    from bau.cli import build_parser
    a = build_parser().parse_args(["clips", "campaign", "x", "--url", "https://c.example/1",
                                   "--source", "https://www.twitch.tv/x", "--caption", "c",
                                   "--engine", "chopify"])
    assert a.engine == "chopify"
