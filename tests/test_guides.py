"""How-to guides: the producer writes from the owner's notes, Gumroad's rules hold, the
owner builds, makes the videos and posts."""

from __future__ import annotations

import datetime as dt
import shutil
import subprocess
import zipfile

import pytest

from bau import guides as G

NOW = dt.datetime(2026, 12, 21, 12, tzinfo=dt.UTC)
OWNER = "human:owner"
CHAPTER = ("# {t}\n\nStep one: list what you already made. Step two: pick one thing people "
           "ask you about.\n\nVIDEO:\nYou already own a product\nList what you made\n"
           "Pick what people ask about\nFull guide: link in description\n")


@pytest.fixture
def guide(tmp_path, monkeypatch):
    monkeypatch.setattr("bau.station.is_station", lambda *a, **k: False)
    monkeypatch.setattr("bau.governor.hold_reason", lambda *a, **k: None)
    notes = tmp_path / "ideas.md"
    notes.write_text("Turn ideas into products: beats, kits, templates.")
    home = tmp_path / "home"
    G.new(home, "idea-to-income", title="Turn Ideas Into Products",
          chapters=["What you own", "Pick one", "Package it"], notes=[notes], by=OWNER, now=NOW)
    return home


class Floor:
    """A fake producer: tasks are done the moment they are given."""

    def __init__(self, texts):
        self.texts, self.tasks = list(texts), {}

    def assign(self, home, role, objective, by, kind, source_note):
        tid = f"t{len(self.tasks) + 1}"
        self.tasks[tid] = {"id": tid, "status": "done", "report": self.texts.pop(0),
                           "objective": objective, "by": by, "role": role}
        return {"id": tid}

    def task(self, tid):
        return self.tasks.get(tid)


def _write_all(home, floor):
    for _ in range(6):
        G.tick(home, now=NOW, assign=floor.assign, task=floor.task)


def test_new_is_the_owners_and_checks_gumroads_rules(tmp_path):
    n = tmp_path / "n.md"
    n.write_text("notes")
    with pytest.raises(PermissionError):
        G.new(tmp_path, "g1", title="T", chapters=["a", "b", "c"], notes=[n], by="agent:x")
    with pytest.raises(G.GuideError, match="prohibited"):
        G.new(tmp_path, "g1", title="Get Rich With Beats", chapters=["a", "b", "c"],
              notes=[n], by=OWNER)
    with pytest.raises(G.GuideError, match="3 to 15"):
        G.new(tmp_path, "g1", title="T", chapters=["a"], notes=[n], by=OWNER)


def test_producer_writes_one_chapter_at_a_time(guide):
    floor = Floor([CHAPTER.format(t=t) for t in ("What you own", "Pick one", "Package it")])
    G.tick(guide, now=NOW, assign=floor.assign, task=floor.task)
    assert len(floor.tasks) == 1
    first = floor.tasks["t1"]
    assert first["role"] == "producer" and first["by"] == "process:autopilot"
    assert "Turn ideas into products" in first["objective"]          # the owner's notes
    assert "Never promise or estimate earnings" in first["objective"]
    _write_all(guide, floor)
    g = G._load(guide, "idea-to-income")
    assert g["status"] == "review"
    assert [c["state"] for c in g["chapters"]] == ["drafted"] * 3
    assert g["chapters"][0]["video"][0] == "You already own a product"
    assert "VIDEO" not in (guide / "guides" / "idea-to-income" / "chapters" / "01.md").read_text()


def test_a_chapter_with_an_income_promise_is_kept_back(guide):
    bad = CHAPTER.format(t="Pick one").replace("Step two", "This is passive income. Step two")
    floor = Floor([CHAPTER.format(t="What you own"), bad, CHAPTER.format(t="Package it")])
    _write_all(guide, floor)
    g = G._load(guide, "idea-to-income")
    assert g["chapters"][1]["state"] == "flagged" and "passive income" in \
        g["chapters"][1]["problem"]
    with pytest.raises(G.GuideError, match="kept back"):
        G.build(guide, "idea-to-income", author="BAUBSA", by=OWNER)
    f = guide / "guides" / "idea-to-income" / "chapters" / "02.md"
    f.write_text(f.read_text().replace("This is passive income. ", ""))
    assert G.fix(guide, "idea-to-income", 2, OWNER)["state"] == "drafted"


def test_build_makes_a_pdf_and_an_epub(guide):
    _write_all(guide, Floor([CHAPTER.format(t=t) for t in ("a", "b", "c")]))
    with pytest.raises(PermissionError):
        G.build(guide, "idea-to-income", author="BAUBSA", by="process:autopilot")
    out = G.build(guide, "idea-to-income", author="BAUBSA", by=OWNER)
    pdf = open(out["pdf"], "rb").read()
    assert pdf.startswith(b"%PDF-1.4") and pdf.rstrip().endswith(b"%%EOF")
    assert b"Turn Ideas Into Products" in pdf and b"No results are promised" in pdf
    assert b"/Count 4" in pdf                                    # title page + 3 chapters
    z = zipfile.ZipFile(out["epub"])
    assert z.namelist()[0] == "mimetype" and z.getinfo("mimetype").compress_type == 0
    assert "Pick what people ask about" not in z.read("OEBPS/c1.xhtml").decode()
    assert "list what you already made" in z.read("OEBPS/c1.xhtml").decode()
    assert "bau gumroad add" in out["next"]


def test_videos_need_the_owners_own_music(guide, tmp_path):
    _write_all(guide, Floor([CHAPTER.format(t=t) for t in ("a", "b", "c")]))
    beat = tmp_path / "beat.wav"
    beat.write_bytes(b"RIFF")
    with pytest.raises(G.GuideError, match="your own beat"):
        G.videos(guide, "idea-to-income", by=OWNER, music=beat)
    ran = []

    def run(args, **kw):
        ran.append(args)
        open(args[-1], "wb").write(b"mp4")
        return subprocess.CompletedProcess(args, 0, "", "")
    made = G.videos(guide, "idea-to-income", by=OWNER, music=beat, own_music=True, run=run)
    assert len(made) == 3 and all(str(beat) in a for a in ran)
    graph = ran[0][ran[0].index("-filter_complex") + 1]
    assert "between(t,0.0,3.5)" in graph and "ai.txt" in graph


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")
def test_render_makes_a_real_vertical_video(tmp_path):
    out = G.render(["One idea", "Full guide: link in description"], tmp_path / "v.mp4")
    probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                            "stream=width,height", "-of", "csv=p=0", str(out)],
                           capture_output=True, text=True)
    assert probe.stdout.strip() == "1080,1920"


def test_post_is_the_owners_with_the_howto_category_and_link(guide):
    _write_all(guide, Floor([CHAPTER.format(t=t) for t in ("a", "b", "c")]))

    def run(args, **kw):
        open(args[-1], "wb").write(b"mp4")
        return subprocess.CompletedProcess(args, 0, "", "")
    G.videos(guide, "idea-to-income", by=OWNER, run=run)
    sent = []

    class YT:
        def upload_short(self, video, title, desc, tags, privacy, made_for_kids, category):
            sent.append((title, desc, privacy, category))
            return {"url": "https://youtu.be/x"}
    with pytest.raises(G.GuideError, match="https link"):
        G.post(guide, "idea-to-income", 1, client=YT(), by=OWNER, privacy="public",
               made_for_kids=False, link="gumroad")
    with pytest.raises(PermissionError):
        G.post(guide, "idea-to-income", 1, client=YT(), by="process:autopilot",
               privacy="public", made_for_kids=False, link="https://x.gumroad.com/l/a")
    G.post(guide, "idea-to-income", 1, client=YT(), by=OWNER, privacy="unlisted",
           made_for_kids=False, link="https://x.gumroad.com/l/a")
    title, desc, privacy, category = sent[0]
    assert category == "26" and "https://x.gumroad.com/l/a" in desc and G.AI_LINE in desc
    with pytest.raises(G.GuideError, match="posted already"):
        G.post(guide, "idea-to-income", 1, client=YT(), by=OWNER, privacy="public",
               made_for_kids=False, link="https://x.gumroad.com/l/a")
