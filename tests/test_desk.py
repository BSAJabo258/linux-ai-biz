"""The department desk (the owner, 2026-12-26: every part of the workstation knows what it
can do and where its work stands, with the connected sites' own data). Read only."""

import datetime as dt
import json
from pathlib import Path

import pytest

from bau import desk as DK
from bau import gumroad
from bau import services as SV

NOW = dt.datetime(2026, 12, 26, 15, tzinfo=dt.UTC)
OWNER = "human:owner"


class FakeGumroad:
    def __init__(self):
        self.calls = 0

    def call(self, method, path, form=None, query=None):
        assert (method, path) == ("GET", "/products")          # read only
        self.calls += 1
        return {"success": True, "products": [
            {"name": "Checklist", "published": True, "formatted_price": "$7",
             "short_url": "https://x.gumroad.com/l/a", "sales_count": 2,
             "sales_usd_cents": 1400, "description": "long text", "custom_html": "<b>"},
            {"name": "Old", "published": False, "deleted": True, "sales_count": 9}]}


def _connect_gumroad(home):
    d = gumroad._dir(home)
    d.mkdir(parents=True, exist_ok=True)
    (d / "check.json").write_text(json.dumps({"connected": True, "account": "Shop"}))


def test_every_department_answers_on_a_new_computer(tmp_path):
    d = DK.desk(tmp_path)
    assert list(d) == list(DK.DEPARTMENTS)
    for name, v in d.items():
        assert v["about"] and v["bau_does"] and v["owner_does"], name
        assert "error" not in v["state"], (name, v["state"])
        assert v["next"], name


def test_unknown_department_is_refused(tmp_path):
    with pytest.raises(ValueError, match="no department"):
        DK.desk(tmp_path, "payroll")


def test_products_read_gumroad_live_and_keep_only_what_is_needed(tmp_path):
    _connect_gumroad(tmp_path)
    g = FakeGumroad()
    st = DK.desk(tmp_path, "products", gumroad_client=g, now=NOW)["products"]["state"]
    assert [p["name"] for p in st["on_gumroad"]] == ["Checklist"]      # deleted left out
    assert "custom_html" not in st["on_gumroad"][0]
    assert st["sales_total"] == 2 and st["revenue_usd"] == 14.0
    # asked again within 15 minutes: the saved answer, no second call
    DK.desk(tmp_path, "products", gumroad_client=g, now=NOW + dt.timedelta(minutes=10))
    assert g.calls == 1
    DK.desk(tmp_path, "products", gumroad_client=g, now=NOW + dt.timedelta(minutes=16))
    assert g.calls == 2


def test_a_failing_site_says_so_and_the_rest_still_answers(tmp_path):
    _connect_gumroad(tmp_path)

    class Down:
        def call(self, *a, **k):
            raise gumroad.GumroadError("Gumroad answered 500")

    d = DK.desk(tmp_path, gumroad_client=Down(), now=NOW)
    assert "500" in d["products"]["state"]["gumroad_error"]
    assert d["sales"]["state"]["leads_to_review"] == 0


def test_no_customer_email_reaches_the_desk(tmp_path):
    SV.set_price(tmp_path, "quickstart", "149", OWNER)
    SV.order(tmp_path, "quickstart", "buyer@example.com", "a bakery in Detroit, MI", OWNER)
    text = json.dumps(DK.desk(tmp_path))
    assert "buyer@example.com" not in text
    assert '"new": 1' in json.dumps(DK.desk(tmp_path, "services"))


def test_jarvis_and_the_workers_both_have_the_desk(tmp_path, monkeypatch):
    from bau import agentfolders as AF
    from bau.gateway import CallRequest
    from bau.runtime import build_gateway
    monkeypatch.setenv("BAU_HOME", str(tmp_path))
    out = build_gateway(tmp_path).invoke(CallRequest("agent:producer", "data.desk",
                                                     {"department": "clips"}))
    assert list(out) == ["clips"]
    for name in ("finance", "marketer", "producer", "researcher"):
        assert "data.desk" in AF.load(name, None).tools, name
    from test_assistant import make
    a = make(tmp_path)
    assert "desk" in {t.name for t in a._tools()}
    assert list(a.t_desk("floor")) == ["floor"]


def test_the_phone_reads_the_desk_from_jarvis_with_the_key_only(tmp_path):
    import threading
    import urllib.error
    import urllib.request

    from bau.assistant import Assistant, Voice
    from bau.ui.jarvis_server import serve
    srv, _ = serve(Assistant(tmp_path), Voice(tmp_path), 0, key="k123")
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_address[1]}/api/desk"

    def get(key):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, None,
                                                               {"X-Jarvis-Key": key})) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, {}
    try:
        assert get("nope")[0] == 403
        code, d = get("k123")
        assert code == 200 and list(d) == list(DK.DEPARTMENTS)   # what the iPhone decodes
    finally:
        srv.shutdown()


def test_each_worker_on_the_floor_has_her_character_for_the_apps(tmp_path):
    from bau import world
    from bau.workstation import _load, _save
    st = _load(tmp_path)
    st["workers"] = [{"name": "Tess", "role": "researcher", "health": 90, "status": "idle"},
                     {"name": "Remy", "role": "finance", "health": 25, "status": "idle"}]
    _save(tmp_path, st)
    ws = DK.floor(tmp_path)["state"]["workers"]
    assert [w["look"] for w in ws] == ["researcher", world.look("finance")]
    sheet = json.loads((Path(world.__file__).parent / "ui" / "world" / "characters.json")
                       .read_text())["characters"]
    assert all(w["look"] in sheet for w in ws)      # the apps find her on the sprite sheet


def test_the_iphone_team_draws_the_worlds_own_characters():
    root = Path(__file__).resolve().parents[1]
    for name in ("characters.png", "characters.json"):
        world = (root / "src" / "bau" / "ui" / "world" / name).read_bytes()
        phone = (root / "ios" / "Jarvis" / "Sources" / "Jarvis" / "World" / name).read_bytes()
        assert phone == world, f"copy {name} again into ios/Jarvis/Sources/Jarvis/World/"
    gradle = (root / "android" / "coach" / "build.gradle.kts").read_text()
    assert 'assets.srcDir("../../src/bau/ui/world")' in gradle   # the tablet reads the same
