"""The 3D headquarters (docs/WORLD.md, the owner's ask 2026-12-27): everyone can walk to work
without passing through a wall or a desk, it knows the same rooms and looks as world.py, and it
loads nothing from the internet."""

import http.client
import json
import re
import shutil
import subprocess
import threading
from pathlib import Path

import pytest

from bau.ui.jarvis_server import WORLD_3D
from bau.world import OTHER_LOOKS, ROOMS

UI = Path(__file__).resolve().parents[1] / "src" / "bau" / "ui"
W3 = UI / "world3d"
WALK = """
import * as L from %s;
const extra = %s; if (extra) L.FURN.hq.push(extra);
const all = Object.entries(L.SEATS).flatMap(([r, l]) => l.map((s, i) => [r, s, r + i]));
all.push(["hq", L.CONSOLE, "console"]);
const furn = Object.values(L.FURN).flat(), doors = Object.values(L.DOORS);
const bad = new Set(); let n = 0;
for (const [ra, a, na] of all) for (const [rb, b, nb] of all) { if (a === b) continue; n++;
  const p = [[a.x, a.z], ...L.route(ra, a, rb, b)];
  for (let i = 1; i < p.length; i++) { const [x0, z0] = p[i - 1], [x1, z1] = p[i];
    const d = Math.hypot(x1 - x0, z1 - z0) || 1;
    for (let k = 0; k <= d; k += 0.1) { const x = x0 + (x1 - x0) * k / d;
      const z = z0 + (z1 - z0) * k / d;
      if (doors.some(q => Math.hypot(x - q.at[0], z - q.at[1]) < 0.6)) continue;
      for (const [r, [rx, rz, w, h]] of Object.entries(L.ROOMS)) {
        const v = Math.min(Math.abs(x - rx), Math.abs(x - rx - w)) < 0.15 && z > rz && z < rz + h;
        const u = Math.min(Math.abs(z - rz), Math.abs(z - rz - h)) < 0.15 && x > rx && x < rx + w;
        if (u || v) bad.add(`${na} to ${nb}: wall of ${r}`); }
      if (Math.min(Math.hypot(x - a.x, z - a.z), Math.hypot(x - b.x, z - b.z)) < 0.7) continue;
      for (const f of furn) if (Math.abs(x - f.x) < f.w / 2 + 0.15
          && Math.abs(z - f.z) < f.d / 2 + 0.15)
        bad.add(`${na} to ${nb}: ${f.kind}`); } } }
console.log(JSON.stringify({ n, bad: [...bad] }));
"""


def walk(extra="null"):
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")
    src = WALK % (json.dumps((W3 / "layout.js").as_uri()), extra)
    r = subprocess.run([node, "--input-type=module", "-e", src], capture_output=True, text=True,
                       timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_nobody_walks_through_a_wall_or_a_desk():
    got = walk()
    assert got["n"] > 4000 and got["bad"] == []


def test_the_walk_check_sees_a_desk_left_in_the_way():
    assert walk('{kind: "desk", x: 17, z: 8.1, w: 2, d: 1}')["bad"]


def test_same_rooms_and_looks_as_the_records():
    layout, people = (W3 / "layout.js").read_text(), (W3 / "people.js").read_text()
    body = re.search(r"export const ROOMS = \{(.*?)\};", layout, re.S).group(1)
    assert set(re.findall(r"(\w+): \[", body)) == {i for i, _, _ in ROOMS}
    looks = re.search(r"export const LOOKS = \{(.*?)\};", people, re.S).group(1)
    assert set(re.findall(r"^  (\w+): \{", looks, re.M)) == {"jarvis", "researcher", "producer",
                                                            *OTHER_LOOKS}


def test_nothing_comes_from_the_internet_and_the_licence_is_kept():
    for name in ("layout.js", "people.js", "scene.js"):
        text = (W3 / name).read_text()
        assert "http" not in text
        assert all(m.startswith("./") for m in re.findall(r'from "([^"]+)"', text))
    head = (W3 / "three.js").read_text()[:1500]
    assert "MIT License" in head and "Permission is hereby granted" in head


def test_the_page_falls_back_to_the_flat_map():
    html = (UI / "jarvis.html").read_text()
    assert 'import("/world3d/scene.js")' in html and "webglcontextlost" in html
    assert 'id="w-floor"' in html and 'id="w-flat"' in html


def test_the_server_gives_only_its_own_programs(tmp_path):
    from test_assistant import make

    from bau.assistant import Voice
    from bau.ui.jarvis_server import serve
    srv, _ = serve(make(tmp_path), Voice(tmp_path), 0, key="k" * 24)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        port = srv.server_address[1]

        def get(path, host="127.0.0.1"):
            c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            c.request("GET", path, headers={"Host": f"{host}:{port}"})
            r = c.getresponse()
            r.read()
            return r.status, r.getheader("Content-Type")
        for name in WORLD_3D:
            assert get(f"/world3d/{name}") == (200, "text/javascript; charset=utf-8")
        assert get("/world3d/../jarvis_server.py")[0] == 404
        assert get("/world3d/other.js")[0] == 404
        assert get("/world3d/scene.js", "evil.example")[0] == 421
    finally:
        srv.shutdown()
