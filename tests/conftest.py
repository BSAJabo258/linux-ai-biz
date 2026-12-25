import datetime as dt
import shutil
from pathlib import Path

import pytest
import yaml

from bau.home import shipped_data
from bau.policy import PolicyEngine
from bau.regulations import Registry

ON = dt.date(2026, 10, 4)
WHEN = dt.datetime(2026, 10, 4, 15, 0, tzinfo=dt.UTC)


@pytest.fixture(autouse=True)
def no_real_network(monkeypatch):
    """Tests never ask the real network whether it is up (Jarvis's tools now pass the
    gateway's network check): an online, unknown, wired network unless a test says else."""
    from bau import network
    monkeypatch.setattr(network, "detect", lambda: network.NetworkFacts(online=True,
                                                                         wired=True))


@pytest.fixture(autouse=True)
def no_live_ultron(monkeypatch):
    """Tests never ask the laptop's real Ultron (it runs on the owner's laptop, 2026-12-14):
    its address is a closed port unless a test hands ultron_search a fake opener."""
    from bau import self_memory
    monkeypatch.setattr(self_memory, "ULTRON_URL", "http://127.0.0.1:9/memory/search")


@pytest.fixture(autouse=True)
def no_live_world(monkeypatch):
    """God's Eye's live checks never reach USGS in tests: always the audience's evening, no
    disaster, no earthquakes. tests/test_godseye_business.py tests the pure checks."""
    from bau import spatial
    monkeypatch.setattr(spatial, "significant_quakes", lambda *a, **k: [])
    monkeypatch.setattr(spatial, "posting_time_ok", lambda home, now: True)


@pytest.fixture(autouse=True)
def pictures_engine_ready(monkeypatch):
    """Tests never probe this computer for a picture engine: the feed may draft unless a test
    says else (tests/test_creator_feed.py)."""
    from bau import creator_feed
    monkeypatch.setattr(creator_feed, "pictures_ready", lambda: True)


@pytest.fixture(autouse=True)
def setup_all_done(monkeypatch, request):
    """Tests never probe this computer's card or services for setup steps: everything is
    set up unless a test says else (tests/test_setup_steps.py). A home with no creator
    profile counts as having one too, except where the setup steps themselves are tested."""
    from bau import setup_steps
    facts = {"nvidia": False, "driver": False, "pictures": False, "search": True,
             "update": "auto", "autopilot": True, "room": False, "pictures_cpu": True,
             "small_memory": False}
    monkeypatch.setattr(setup_steps, "_probe", facts.__getitem__)
    if request.path.name != "test_setup_steps.py":
        real = setup_steps._done
        monkeypatch.setattr(setup_steps, "_done", lambda step, home, probe: True
                            if step == "creator" else real(step, home, probe))


@pytest.fixture(autouse=True)
def no_real_platform_keys(tmp_path, monkeypatch):
    """Tests never read this computer's /etc/bau/platforms.env: on the owner's desktop it holds
    real Fanvue keys, and the Connect Fanvue setup card leaked into 5 tests (2026-11-11)."""
    from bau import fanvue, tiktok
    for mod in (fanvue, tiktok):
        monkeypatch.setattr(mod.app_credentials, "__defaults__", (tmp_path / "no-platforms.env",))
    # Nor /etc/bau/models.env: `bau` commands load it into os.environ, and once the owner's
    # laptop held a Groq key the api_keys card leaked into a later test (2026-12-20).
    from bau import assistant
    monkeypatch.setattr(assistant.load_env_file, "__defaults__", (tmp_path / "no-models.env",))


@pytest.fixture(autouse=True)
def not_a_station(tmp_path, monkeypatch):
    """Tests never read this computer's station marker or ~/.config: on the owner's paired
    laptop they would switch the autopilot, autopost and setup cards off (tests/test_station.py
    tests the station itself)."""
    from bau import station
    monkeypatch.setattr(station, "STATION_MARK", tmp_path / "no-station-mark")
    # Nor the desktop's /etc/bau/hq: with it, `bau jarvis` opens the live service instead
    # and `station role on` refuses, so 3 tests failed on the owner's desktop (2026-11-18).
    monkeypatch.setattr(station, "MARK", tmp_path / "no-hq-mark")
    monkeypatch.setattr(station, "_home", lambda: tmp_path / "no-station-home")


@pytest.fixture(autouse=True)
def isolated_home(tmp_path, monkeypatch):
    home = tmp_path / "bauhome"
    home.mkdir()
    monkeypatch.setenv("BAU_HOME", str(home))
    monkeypatch.setenv("BAU_AUDIT_KEY", str(tmp_path / "no-key"))
    return home


@pytest.fixture
def engine():
    return PolicyEngine.load(Registry.load(shipped_data() / "regulations"),
                             shipped_data() / "policies")


@pytest.fixture
def active_engine(tmp_path):
    """Engine where every in-force rule has been signed off by a reviewer."""
    regs = tmp_path / "regs_active"
    regs.mkdir()
    for f in (shipped_data() / "regulations").glob("*.yaml"):
        docs = yaml.safe_load(f.read_text())
        for d in docs:
            if d["legal_status"] != "proposed":
                d["bau_status"] = "ACTIVE"
                d["reviewed_by"] = "test-counsel"
        (regs / f.name).write_text(yaml.safe_dump(docs, sort_keys=False))
    pol = tmp_path / "pols"
    shutil.copytree(shipped_data() / "policies", pol)
    return PolicyEngine.load(Registry.load(regs), pol)


def repo_root() -> Path:
    return Path(__file__).resolve().parent.parent
