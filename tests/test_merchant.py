"""Our own products: read-only inventory, owner-only lines and packages, an honest board."""

from __future__ import annotations

import datetime as dt
import json
import zipfile

import pytest

from bau import merchant as M
from bau import offers as OF
from bau import trends as TR

NOW = dt.datetime(2026, 12, 21, 12, tzinfo=dt.UTC)
OWNER = "human:owner"


@pytest.fixture
def kit(tmp_path):
    home, work = tmp_path / "home", tmp_path / "beats"
    home.mkdir()
    (work / "drums").mkdir(parents=True)
    for i in range(7):
        (work / "drums" / f"kick{i}.wav").write_bytes(b"RIFF" + bytes(i))
    (work / "midi").mkdir()
    (work / "midi" / "detroit.mid").write_bytes(b"MThd")
    (work / ".cache").mkdir()
    (work / ".cache" / "junk.wav").write_bytes(b"x")
    (work / "notes.xyz").write_text("not a product file")
    return home, work


def _scan_add(home, work, **kw):
    M.scan(home, work, OWNER, now=NOW)
    args = dict(name="BAU Producer Vault", line="music", price=19.0,
                keywords=["drum kit", "sample pack"], sources=[str(work)],
                kinds=["audio", "midi"], by=OWNER)
    args.update(kw)
    return M.add_product(home, "producer-vault", **args)


def test_scan_reads_only_and_by_kind(kit):
    home, work = kit
    before = sorted(p.name for p in work.rglob("*"))
    out = M.scan(home, work, OWNER, now=NOW)
    assert out["counts"] == {"audio": 7, "midi": 1}          # hidden folder and .xyz skipped
    assert sorted(p.name for p in work.rglob("*")) == before
    with pytest.raises(PermissionError):
        M.scan(home, work, "process:autopilot")
    media = home / "artifacts" / "media"
    media.mkdir(parents=True)
    with pytest.raises(M.MerchantError, match="creator's media"):
        M.scan(home, media, OWNER)


def test_product_lines_are_the_owners(kit):
    home, work = kit
    with pytest.raises(M.MerchantError, match="scan"):
        M.add_product(home, "producer-vault", name="x", line="music", price=None,
                      keywords=["drum kit"], sources=[str(work)], kinds=["audio"], by=OWNER)
    with pytest.raises(PermissionError):
        _scan_add(home, work, by="agent:jarvis")
    rec = _scan_add(home, work)
    assert rec["status"] == "idea" and rec["keywords"] == ["drum kit", "sample pack"]
    assert M.net_per_sale(19.0) == 16.6                      # 19 - 1.90 - 0.50


def test_package_needs_own_work_and_makes_two_zips(kit):
    home, work = kit
    _scan_add(home, work)
    with pytest.raises(M.MerchantError, match="own original work"):
        M.package(home, "producer-vault", by=OWNER, own_work=False)
    with pytest.raises(PermissionError):
        M.package(home, "producer-vault", by="process:autopilot", own_work=True)
    out = M.package(home, "producer-vault", by=OWNER, own_work=True, sampler=2, now=NOW)
    full = zipfile.ZipFile(out["full"]["file"]).namelist()
    free = zipfile.ZipFile(out["sampler"]["file"]).namelist()
    assert "README.txt" in free and len(free) == 4
    assert out["full"]["files"] == 8 and "README.txt" in full
    assert out["sampler"]["files"] == 3                      # 2 audio + the 1 midi
    assert "free sampler" in zipfile.ZipFile(out["sampler"]["file"]).read("README.txt").decode()
    assert M.products(home)["producer-vault"]["status"] == "packaged"
    assert "bau gumroad add" in out["next"]


def test_package_stops_when_a_file_changed_since_the_scan(kit):
    home, work = kit
    _scan_add(home, work)
    (work / "drums" / "kick3.wav").write_bytes(b"changed and longer")
    with pytest.raises(M.MerchantError, match="changed since the scan"):
        M.package(home, "producer-vault", by=OWNER, own_work=True)


def _signals(home, *rows):
    d = home / "trends"
    d.mkdir(parents=True, exist_ok=True)
    with (d / "signals.jsonl").open("a") as f:
        for i, (title, at) in enumerate(rows):
            f.write(json.dumps({"at": at.isoformat(), "query": "q", "url": f"https://s/{i}",
                                "title": title, "description": ""}) + "\n")


def test_board_puts_demand_beside_ours_and_partners(kit):
    home, work = kit
    _scan_add(home, work)
    OF.add(home, "acme-mic", network="Impact", merchant="Acme", product="USB microphone",
           commission="8%", link="https://a.example/x", disclosure="#ad affiliate link",
           channels=["tiktok"], keywords=["microphone"], by=OWNER)
    _signals(home, ("Best drum kit 2026", NOW), ("Free sample pack", NOW),
             ("Podcast microphone guide", NOW), ("Sacred geometry wall art", NOW),
             ("Old drum kit news", NOW - dt.timedelta(days=30)))
    b = M.board(home, NOW)
    assert b["signals"] == 4
    assert b["ours"][0]["evidence"] == 2 and b["ours"][0]["net_per_sale_usd"] == 16.6
    assert b["partners"][0]["evidence"] == 1
    assert "unknown" in b["partners"][0]["net_per_1000_views"]
    assert [u["title"] for u in b["demand_we_do_not_serve_yet"]] == ["Sacred geometry wall art"]
    text = M.board_text(b)
    assert "nets $16.6 a sale" in text and "DEMAND WE DO NOT SERVE YET" in text


def test_tick_gives_nova_the_board_once_a_day(kit, monkeypatch):
    home, work = kit
    monkeypatch.setattr("bau.station.is_station", lambda *a, **k: False)
    monkeypatch.setattr("bau.governor.hold_reason", lambda *a, **k: None)
    got = []

    def assign(home, role, objective, by, kind, source_note):
        got.append((role, by, kind, objective))
        return {"id": "t1"}
    assert M.tick(home, now=NOW, assign=assign) == 0          # nothing to sell yet
    _scan_add(home, work)
    assert M.tick(home, now=NOW, assign=assign) == 1
    assert M.tick(home, now=NOW + dt.timedelta(hours=3), assign=assign) == 0
    role, by, kind, objective = got[0]
    assert (role, by, kind) == ("producer", "process:autopilot", "draft")
    assert "BAU Producer Vault" in objective and "Drafts only" in objective
    assert (home / "merchant" / "board.md").exists()
    monkeypatch.setattr("bau.governor.hold_reason", lambda *a, **k: "hold")
    assert M.tick(home, now=NOW + dt.timedelta(days=1), assign=assign) == 0


def test_daily_hunt_searches_our_own_products_too(kit, monkeypatch):
    home, work = kit
    _scan_add(home, work)
    TR.set_caps(home, 25, 1000, OWNER)
    calls = []

    def find(home, q, limit, now=None, audit=None):
        calls.append(q)
        return {"credits": 2, "new": 0}
    OF.hunt(home, now=NOW, find=find)
    assert calls == ["drum kit", "sample pack"]
