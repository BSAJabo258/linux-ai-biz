"""The 8 GB laptop must not freeze (the owner, 2026-12-30): a heavy job waits when memory is
short, and each BAU model service is capped so a full memory stops the model, never the desktop.
Fake /proc/meminfo and systemctl only."""

import re
from pathlib import Path

import pytest

from bau import ram
from bau.media import sdcpp

ROOT = Path(__file__).parent.parent


def meminfo(tmp_path, total_gb=7.6, free_gb=1.0, swap_gb=3.8, swap_free_gb=3.8):
    p = tmp_path / "meminfo"
    k = 1024 * 1024
    p.write_text(f"MemTotal: {int(total_gb * k)} kB\nMemFree: 1 kB\n"
                 f"MemAvailable: {int(free_gb * k)} kB\nSwapTotal: {int(swap_gb * k)} kB\n"
                 f"SwapFree: {int(swap_free_gb * k)} kB\n")
    return p


def test_a_heavy_job_waits_when_memory_is_short_and_says_why(tmp_path):
    assert ram.room(ram.PICTURE_NEED, "a picture", meminfo(tmp_path, free_gb=4.0)) is None
    why = ram.room(ram.PICTURE_NEED, "a picture", meminfo(tmp_path, free_gb=1.2))
    assert "1.2 GB free" in why and "2.3 GB needed" in why and "freeze" in why


def test_no_picture_program_starts_into_a_full_memory(tmp_path, monkeypatch):
    for f in sdcpp.FILES:                                   # the engine looks installed
        (tmp_path / f).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / f).write_text("x")
    full, real = meminfo(tmp_path, free_gb=0.9), ram.room
    monkeypatch.setattr(ram, "room", lambda need, what: real(need, what, full))
    started = []
    with pytest.raises(sdcpp.LaptopError, match="not enough free memory"):
        sdcpp.render("a portrait", "", 1, home=tmp_path, run=lambda *a, **k: started.append(a))
    assert started == []


def test_the_report_names_what_fills_memory_and_the_fix(tmp_path):
    def systemctl(cmd, **kw):
        unit = cmd[-1]
        active = unit in ("bau-llm.service", "bau-colibri.service")
        out = f"ActiveState={'active' if active else 'inactive'}\nMemoryCurrent={3 * ram.GB}\n"
        return type("P", (), {"stdout": out})()
    env = tmp_path / "colibri.env"
    env.write_text("COLI_CAP=32\n")
    r = ram.report(meminfo(tmp_path, free_gb=0.6), run=systemctl, etc=tmp_path)
    assert set(r["bau_models_running"]) == {"bau-llm.service", "bau-colibri.service"}
    assert r["picture_can_start"] is False and r["guard_on_for"] == "none"
    text = " ".join(r["do"])
    assert "two models run at once" in text and "sudo bau ram guard" in text


def test_the_guard_caps_every_model_service_this_computer_has(tmp_path):
    etc = tmp_path / "etc"
    etc.mkdir()
    for unit in ("bau-llm.service", "bau-colibri.service"):  # no bau-pictures here
        (etc / unit).write_text("[Service]\n")
    env = tmp_path / "colibri.env"
    env.write_text("COLI_CAP=32\n")
    ran = []
    out = ram.guard(etc, meminfo(tmp_path, total_gb=7.6), env,
                    run=lambda cmd, **kw: ran.append(cmd))
    assert out["capped"] == ["bau-llm.service", "bau-colibri.service"]
    text = (etc / "bau-llm.service.d" / ram.DROPIN).read_text()
    assert "MemoryHigh=60%" in text and "MemoryMax=70%" in text
    assert not (etc / "bau-pictures.service.d").exists()
    assert env.read_text() == "COLI_CAP=16\n" and out["colibri_experts"].startswith("lowered")
    assert ["systemctl", "daemon-reload"] in ran
    assert ["systemctl", "try-restart", "bau-llm.service"] in ran


def test_a_big_computer_keeps_colibris_experts(tmp_path):
    env = tmp_path / "colibri.env"
    env.write_text("COLI_CAP=32\n")
    ram.guard(tmp_path, meminfo(tmp_path, total_gb=31), env, run=lambda *a, **k: None)
    assert env.read_text() == "COLI_CAP=32\n"


def test_the_service_files_carry_the_same_caps_as_the_guard():
    unit = (ROOT / "image/live-build/config/includes.chroot/etc/systemd/system/"
            "bau-llm.service").read_text()
    colibri = (ROOT / "installer/bau-colibri-setup.sh").read_text()
    for text, name in ((unit, "bau-llm.service"), (colibri, "bau-colibri.service")):
        high, mx = ram.GUARD[name]
        assert re.search(rf"^MemoryHigh={high}$", text, re.M), name
        assert re.search(rf"^MemoryMax={mx}$", text, re.M), name
    assert "cap=16" in colibri and "12 * 1024 * 1024" in colibri
