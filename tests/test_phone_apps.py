"""The two phone apps (docs/IPHONE.md, the owner's ask 2026-12-27): BAU World is the game, where
he watches and accepts; BAU Tech is everything technical. Both behind Jarvis's key."""

import json
import re
import shutil
import subprocess
import threading
from pathlib import Path

import pytest
from test_assistant import call, make

from bau import setup_steps as SS
from bau.assistant import Pending, Voice
from bau.ui.jarvis_server import APP_FILES, serve

UI = Path(__file__).resolve().parents[1] / "src" / "bau" / "ui"


@pytest.fixture()
def jarvis(tmp_path):
    a = make(tmp_path)
    srv, _ = serve(a, Voice(tmp_path), 0, key="k123")
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}", a
    srv.shutdown()


@pytest.mark.parametrize("path,name", [("/world", "BAU World"), ("/tech", "BAU Tech")])
def test_each_app_and_its_manifest_need_the_key(jarvis, path, name):
    url, _ = jarvis
    for p in (path, path + ".webmanifest"):
        assert call(url, p, raw=True)[0] == 403
        assert call(url, p + "?k=wrong", raw=True)[0] == 403
        assert call(url, p + "?k=k123", headers={"Host": "evil.example"}, raw=True)[0] == 421
    code, page = call(url, path + "?k=k123", raw=True)
    assert code == 200 and f"<title>{name}</title>".encode() in page
    man = json.loads(call(url, path + ".webmanifest?k=k123", raw=True)[1])
    # Two apps, not one: each has its own name, icon and pages, and opens with its key.
    assert (man["id"], man["scope"], man["name"]) == (path, path, name)
    assert man["start_url"] == path + "?k=k123"
    assert call(url, man["icons"][0]["src"], raw=True)[1][:4] == b"\x89PNG"


def test_only_the_listed_files_are_served(jarvis):
    url, _ = jarvis
    assert all(call(url, p, raw=True)[0] == 200 for p in APP_FILES)
    assert call(url, "/app/../jarvis_server.py", raw=True)[0] == 404
    assert call(url, "/app/other.js", raw=True)[0] == 404


def test_every_setup_step_is_either_the_owners_choice_or_technical(tmp_path):
    ids = {s.id for s in SS.STEPS}
    assert SS.CHOICES <= ids
    for step in ids:
        got = SS.technical("setup_step", {"step": step}, tmp_path)
        assert got["tech"] is (step not in SS.CHOICES)
        # A technical step shows its command, except the two the card does by itself.
        assert bool(got["command"]) is (got["tech"] and step not in ("laws", "api_keys")), step


def test_a_card_says_which_app_it_belongs_to(jarvis):
    url, a = jarvis
    a.setup_waiting = lambda: []
    a.pending.clear()
    for i, (tool, args) in enumerate([("setup_step", {"step": "search"}),
                                      ("governor_finding", {"finding": "f"}),
                                      ("work_review", {"task": "t"}),
                                      ("setup_step", {"step": "prices"})]):
        a.pending[str(i)] = Pending(str(i), tool, args, "x", "2026-12-27T00:00:00+00:00")
    for path in ("/api/world", "/api/state", "/api/mansion"):
        cards = call(url, path)[1]["pending"]
        assert [c["tech"] for c in cards] == [True, True, False, False], path
    assert "bau-search-setup.sh" in cards[0]["command"]
    assert call(url, "/api/world")[1]["income"]["all_usd"] == 0


def test_the_pages_are_sound_and_load_nothing_from_outside(tmp_path):
    node = shutil.which("node")
    for name in ("game.html", "tech.html"):
        text = (UI / name).read_text()
        assert not re.search(r"https?://", text)
        code = re.search(r'<script type="module">(.*)</script>', text, re.S).group(1)
        ids = set(re.findall(r'\bid="([\w-]+)"', text))
        assert set(re.findall(r'\$\("([\w-]+)"\)', code)) <= ids
        if node:
            f = tmp_path / (name + ".mjs")
            f.write_text(code)
            r = subprocess.run([node, "--check", str(f)], capture_output=True, text=True)
            assert r.returncode == 0, r.stderr
    common = (UI / "app" / "common.js").read_text()
    jarvis = (UI / "jarvis.html").read_text()
    # The same cards say Accept, and a stray tap waits as long, as on Jarvis's own page.
    words = re.compile(r"/\^\((setup_step\|[\w|]+)\)\$/")
    assert words.search(common).group(1) == words.search(jarvis).group(1)
    assert "SETTLE_MS = 900" in common and "CONFIRM_SETTLE_MS = 900" in jarvis
