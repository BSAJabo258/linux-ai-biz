"""Pictures without a graphics card (the owner, 2026-12-03): stable-diffusion.cpp on the
processor, started for one picture and gone after it ("the AI model should smart switch on and
off"), through the same checks as every picture: no minors, the age check, provenance, audit.
Tests use a fake program; the real one was measured on the laptop (sdcpp.py's docstring)."""

import json
import subprocess
from pathlib import Path

import pytest

from bau.media import comfy, sdcpp

PNG = b"\x89PNG\r\n\x1a\nlaptop"
ADULT = {"20-29": 0.9, "10-19": 0.02}


def installed(tmp_path: Path) -> Path:
    home = tmp_path / "engine"
    for f in sdcpp.FILES:
        (home / f).parent.mkdir(parents=True, exist_ok=True)
        (home / f).write_bytes(b"x")
    return home


class Program:
    """Plays sd-cli: writes the picture to -o and exits, or fails, or runs too long."""

    def __init__(self, code=0, slow=False):
        self.code, self.slow, self.calls = code, slow, []

    def __call__(self, cmd, **kw):
        self.calls.append((cmd, kw))
        if self.slow:
            raise subprocess.TimeoutExpired(cmd, kw["timeout"])
        if self.code == 0:
            Path(cmd[cmd.index("-o") + 1]).write_bytes(PNG)
        return subprocess.CompletedProcess(cmd, self.code, "", "[E] out of memory")


def test_not_installed_is_ready_only_with_every_file(tmp_path):
    assert not sdcpp.ready(tmp_path)
    home = installed(tmp_path)
    assert sdcpp.ready(home)
    (home / sdcpp.TAESD).unlink()
    assert not sdcpp.ready(home)


def test_one_run_per_picture_with_the_measured_settings(tmp_path):
    home, prog = installed(tmp_path), Program()
    assert sdcpp.render("photo of a 30-year-old adult woman", "child", 7, home=home,
                        run=prog) == PNG
    cmd, kw = prog.calls[0]
    assert cmd[:3] == ["nice", "-n", "10"] and cmd[3] == str(home / sdcpp.BIN)
    args = dict(zip(cmd[4::], cmd[5::], strict=False))
    assert args["--steps"] == "4" and args["--cfg-scale"] == "1.0"
    assert args["--sampling-method"] == "euler" and args["--scheduler"] == "sgm_uniform"
    assert args["-W"] == args["-H"] == "768" and args["-s"] == "7" and args["-n"] == "child"
    assert args["-p"].endswith("<lora:sdxl_lightning_4step_lora:1>")
    assert args["--taesd"] == str(home / sdcpp.TAESD)
    assert kw["timeout"] == sdcpp.DRAW
    assert not any(c.startswith(("--listen", "--port")) for c in cmd)   # no server, no port
    # 2026-12-23: with Chrome and the chat model open only 2.3 GB was free and every run
    # failed ("RAM weight capacity exceeded. Requested 3445324832 bytes"); read from the
    # file (mmap) the same picture finished in 1172 s.
    assert "--mmap" in cmd


@pytest.mark.parametrize("prog,why", [(Program(code=1), "out of memory"),
                                      (Program(slow=True), "stopped")])
def test_a_failed_or_stuck_run_says_why(tmp_path, prog, why):
    with pytest.raises(sdcpp.LaptopError, match=why):
        sdcpp.render("x", "", 1, home=installed(tmp_path), run=prog)


def test_not_installed_names_the_setup(tmp_path):
    with pytest.raises(sdcpp.LaptopError, match="bau-pictures-cpu-setup.sh"):
        sdcpp.render("x", "", 1, home=tmp_path, run=Program())


def fake_render(calls):
    def render(prompt, negative, seed, **size):
        calls.append((prompt, negative, seed, size))
        return PNG
    return render


def test_the_laptop_picture_is_checked_saved_and_recorded(tmp_path):
    calls = []
    out = comfy.draw(tmp_path, "photo of a 30-year-old adult woman, cafe", "aria-1", seed=9,
                     engine="laptop", render=fake_render(calls), checker=lambda p: ADULT)
    assert out["file"] == "aria-1.png"
    assert (tmp_path / "artifacts" / "media" / "aria-1.png").read_bytes() == PNG
    assert calls[0][1] == comfy.NEGATIVE and calls[0][2] == 9   # the usual no-minors negative
    prov = json.loads((tmp_path / "artifacts/media/aria-1.png.provenance.json").read_text())
    assert prov["generator"] == sdcpp.GENERATOR and prov["model"] == sdcpp.NAME
    assert prov["ai_generated"] is True and prov["age_check"]["passed"] is True
    rows = [json.loads(x) for x in (tmp_path / "audit/chain.jsonl").read_text().splitlines()]
    assert rows[-1]["event"] == "media.drawn"


def test_a_young_looking_laptop_picture_is_not_kept(tmp_path):
    # The real age model on a real laptop picture, 2026-12-03: 0.126 under 20 for a prompt
    # that said 30 years old. Over the limit it is moved aside, never used.
    with pytest.raises(comfy.ComfyError, match="under 20"):
        comfy.draw(tmp_path, "photo of a 30-year-old adult woman", "aria-2", engine="laptop",
                   render=fake_render([]),
                   checker=lambda p: {"20-29": 0.77, "10-19": 0.109, "3-9": 0.01,
                                      "0-2": 0.007})
    assert not (tmp_path / "artifacts" / "media" / "aria-2.png").exists()
    assert (tmp_path / "artifacts" / "rejected" / "aria-2.png").exists()


def test_minors_are_refused_before_the_program_starts(tmp_path):
    calls = []
    with pytest.raises(comfy.ComfyError, match="minors"):
        comfy.draw(tmp_path, "a schoolgirl outfit", "x", engine="laptop",
                   render=fake_render(calls), checker=lambda p: ADULT)
    assert calls == []


@pytest.mark.parametrize("extra", [{"lane": "explicit"}, {"face": Path("/f.png")},
                                   {"lora": "her.safetensors"}])
def test_the_laptop_draws_the_sfw_lane_only(tmp_path, extra):
    calls = []
    with pytest.raises(comfy.ComfyError, match="sfw lane only"):
        comfy.draw(tmp_path, "a fictional adult", "x", engine="laptop",
                   render=fake_render(calls), checker=lambda p: ADULT, **extra)
    assert calls == []


def test_comfyui_first_then_the_laptop_engine(monkeypatch):
    def down(*a, **k):
        raise OSError("refused")
    monkeypatch.setattr(comfy, "_call", down)
    monkeypatch.setattr(sdcpp, "ready", lambda home=None: True)
    assert comfy.pick_engine(comfy.BASE, None) == "laptop"
    monkeypatch.setattr(sdcpp, "ready", lambda home=None: False)
    assert comfy.pick_engine(comfy.BASE, None) == "comfy"      # says what to set up
    monkeypatch.setattr(comfy, "_call", lambda *a, **k: {})
    monkeypatch.setattr(sdcpp, "ready", lambda home=None: True)
    assert comfy.pick_engine(comfy.BASE, None) == "comfy"      # the desktop's card wins
    assert comfy.pick_engine(comfy.BASE, object()) == "comfy"  # tests' fake ComfyUI


# ------------------------------------------------------------------------ the installer
ROOT = Path(__file__).resolve().parents[1]
SETUP = ROOT / "installer" / "bau-pictures-cpu-setup.sh"


def test_the_installer_is_pinned_and_checked():
    text = SETUP.read_text()
    assert text == (ROOT / "src/bau/data/setup/bau-pictures-cpu-setup.sh").read_text()
    assert f'MODEL_SHA256="{comfy.MODEL_SHA256}"' in text             # the desktop's model
    assert 'SD_COMMIT="5fdf590e4aa44598bdaeec3fbfa956aaed98b609"' in text
    assert text.count("sha256sum -c") >= 3 and "rev-parse HEAD" in text
    assert "/run/live/medium" in text
    assert "--listen" not in text and "systemctl" not in text         # nothing runs between
    for where in ('${HOME_DIR}/bin/sd-cli"', '${HOME_DIR}/models/sdxl_base_q8_0.gguf"',
                  '"${HOME_DIR}/models/lora/sdxl_lightning_4step_lora.safetensors"',
                  '"${HOME_DIR}/models/taesdxl.safetensors"', '"${HOME_DIR}/venv"',
                  '"${HOME_DIR}/age-model/${f}"'):                # where ready() looks
        assert where in text, where
    assert 'HOME_DIR=/usr/local/bau-pictures-cpu' in text and str(sdcpp.HOME) in text
    assert '"${HERE}/bau-pictures-cpu-setup.sh"' in (ROOT / "installer/make-payload.sh").read_text()
