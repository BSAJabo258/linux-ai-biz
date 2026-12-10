"""Local pictures for the creator (the owner's choice, 2026-11-01: make them on his own
computer, the desktop's RTX 3060). ComfyUI runs on 127.0.0.1:8188; BAU sends it a picture job,
waits, saves the picture in the media folder with a provenance record, and audits it. Only a
model server on this computer, never anything about minors, an AI record on every file.
Tests use a fake ComfyUI. Written before the code."""

import json
import re
from pathlib import Path

import pytest

from bau.media import comfy

PNG = b"\x89PNG\r\n\x1a\nfake"


class FakeComfy:
    """Answers like ComfyUI's /prompt, /history/{id}, /view, /queue and /interrupt (server.py,
    read 2026-11-01 and 2026-11-20). ``ahead``: polls our job waits in line before it is drawn;
    ``others``: someone else's job, drawing first."""

    def __init__(self, polls_before_done=1, ahead=0, others=()):
        self.jobs, self.left, self.ahead = [], polls_before_done, ahead
        self.running, self.pending, self.calls = list(others), [], []

    def __call__(self, req, timeout=0):
        url = req.full_url
        body = json.loads(req.data) if req.data else None
        if url.endswith("/queue") and body is None:
            if self.ahead:
                self.ahead -= 1
            elif "p1" in self.pending:                     # its turn: drawn now
                self.pending.remove("p1")
                self.running = ["p1"]
            return _Resp({"queue_running": [[0, pid, {}, {}, []] for pid in self.running],
                          "queue_pending": [[1, pid, {}, {}, []] for pid in self.pending]})
        if url.endswith("/queue"):                         # POST {"delete": [...]}
            self.calls.append(("delete", body["delete"]))
            self.pending = [p for p in self.pending if p not in body["delete"]]
            return _Resp({})
        if url.endswith("/interrupt"):
            self.calls.append(("interrupt", body.get("prompt_id")))
            self.running = [p for p in self.running if p != body.get("prompt_id")]
            return _Resp({})
        if url.endswith("/prompt"):
            self.pending.append("p1")
            body = json.loads(req.data)
            self.jobs.append(body["prompt"])
            return _Resp({"prompt_id": "p1", "number": 0, "node_errors": {}})
        if "/history/p1" in url:
            if self.ahead or "p1" in self.pending:
                return _Resp({})
            if self.left:
                self.left -= 1
                return _Resp({})
            return _Resp({"p1": {"status": {"completed": True, "status_str": "success"},
                                 "outputs": {"7": {"images": [{"filename": "bau_00001_.png",
                                                               "subfolder": "",
                                                               "type": "output"}]}}}})
        if "/view?" in url:
            assert "filename=bau_00001_.png" in url and "type=output" in url
            return _Resp(PNG, raw=True)
        raise AssertionError(url)


class _Resp:
    def __init__(self, data, raw=False):
        self.data = data if raw else json.dumps(data).encode()

    def read(self):
        return self.data

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_a_picture_is_drawn_saved_and_recorded(tmp_path):
    fake = FakeComfy()
    out = comfy.draw(tmp_path, "Aria Vale, a fictional adult, autumn cafe, warm light",
                     "aria-mon", seed=7, opener=fake, wait=0,
                     checker=lambda p: {"20-29": 0.9, "10-19": 0.02})   # see test_agecheck
    pic = tmp_path / "artifacts" / "media" / "aria-mon.png"
    assert out["file"] == "aria-mon.png" and pic.read_bytes() == PNG
    prov = json.loads((tmp_path / "artifacts" / "media" / "aria-mon.png.provenance.json")
                      .read_text())
    assert prov["ai_generated"] is True and prov["model"] == comfy.MODEL and prov["seed"] == 7
    graph = fake.jobs[0]
    kinds = {n["class_type"] for n in graph.values()}
    assert kinds == {"CheckpointLoaderSimple", "CLIPTextEncode", "EmptyLatentImage",
                     "KSampler", "VAEDecode", "SaveImage"}
    assert any(n["inputs"].get("text", "").startswith("Aria Vale") for n in graph.values())
    events = [json.loads(x)["event"] for x in
              (tmp_path / "audit" / "chain.jsonl").read_text().splitlines()]
    assert "media.drawn" in events


@pytest.mark.parametrize("prompt", ["a 15-year-old girl at the beach", "schoolgirl outfit"])
def test_nothing_about_minors_is_ever_drawn(tmp_path, prompt):
    fake = FakeComfy()
    with pytest.raises(comfy.ComfyError, match="minors"):
        comfy.draw(tmp_path, prompt, "x", opener=fake, wait=0)
    assert not fake.jobs                                     # never sent to the model


@pytest.mark.parametrize("base", ["http://192.168.1.20:8188", "https://example.com"])
def test_only_a_model_server_on_this_computer(tmp_path, base):
    with pytest.raises(comfy.ComfyError, match="this computer"):
        comfy.draw(tmp_path, "a fictional adult", "x", base=base, opener=FakeComfy(), wait=0)


@pytest.mark.parametrize("name", ["../x", "a/b", ""])
def test_the_file_name_stays_in_the_media_folder(tmp_path, name):
    with pytest.raises(comfy.ComfyError):
        comfy.draw(tmp_path, "a fictional adult", name, opener=FakeComfy(), wait=0)


def test_a_failed_job_says_why(tmp_path):
    class Broken(FakeComfy):
        def __call__(self, req, timeout=0):
            if req.full_url.endswith("/prompt"):
                return _Resp({"error": {"message": "ckpt not found"},
                              "node_errors": {"1": "missing"}})
            return super().__call__(req, timeout)
    with pytest.raises(comfy.ComfyError, match="ckpt not found"):
        comfy.draw(tmp_path, "a fictional adult", "x", opener=Broken(), wait=0)


# Real run in the sandbox (2026-11-01): the creator batch's instruction-style prompt ("keep the
# same identity in every asset") drew a character sheet with colour swatches and a face that
# read young. A picture model gets short visual facts instead, clearly adult and photographic.
def test_the_picture_prompt_is_short_visual_facts_and_clearly_adult():
    profile = {"age": 25, "appearance": ["oval face", "long dark auburn hair"],
               "style": "modern editorial fashion with warm natural light"}
    p = comfy.creator_prompt(profile, "cozy autumn cafe", "portrait")
    assert p.startswith("photo of a 25-year-old adult woman")
    assert "long dark auburn hair" in p and "cozy autumn cafe" in p
    assert "every asset" not in p and "Tier" not in p
    for word in ("childlike", "cartoon", "character sheet", "color swatches"):
        assert word in comfy.NEGATIVE
    with pytest.raises(comfy.ComfyError, match="21"):
        comfy.creator_prompt({**profile, "age": 19}, "x", "portrait")


# ------------------------------------------------------------------ the desktop installer
SETUP = (Path(__file__).resolve().parents[1] / "installer" / "bau-pictures-setup.sh")


def test_pictures_installer_is_pinned_private_and_refuses_the_live_stick():
    text = SETUP.read_text()
    assert re.search(r'COMFY_COMMIT="[0-9a-f]{40}"', text) and "rev-parse" in text
    assert f'MODEL_SHA256="{comfy.MODEL_SHA256}"' in text and "sha256sum" in text
    assert "--listen 127.0.0.1" in text and "0.0.0.0" not in text
    assert "download.pytorch.org/whl/cu126" in text                # driver 550: CUDA 12.x
    assert "/run/live/medium" in text                               # not into RAM
    assert "NoNewPrivileges=yes" in text and "ProtectSystem=strict" in text
    assert "User=comfyui" in text                                   # never root


def test_pictures_installer_ships_on_the_stick():
    mk = (SETUP.parent / "make-payload.sh").read_text()
    assert '"${HERE}/bau-pictures-setup.sh"' in mk


def test_creator_draw_makes_one_picture_per_post(tmp_path, monkeypatch, capsys):
    from bau.cli import main
    monkeypatch.setenv("BAU_HOME", str(tmp_path))
    assert main(["creator", "init"]) == 0
    drawn = []
    monkeypatch.setattr(comfy, "draw", lambda home, prompt, name, **k: drawn.append(
        (prompt, name)) or {"file": f"{name}.png", "seed": 1, "bytes": 3})
    assert main(["creator", "draw", str(tmp_path / "creators" / "aria.yaml"),
                 "cozy autumn cafe", "--count", "3"]) == 0
    assert len(drawn) == 3 and all(p.startswith("photo of a 25-year-old adult woman")
                                   for p, _ in drawn)
    assert [n.rsplit("-", 1)[1] for _, n in drawn] == ["1", "2", "3"]
    assert drawn[0][1].startswith("aria-")


def test_the_explicit_lane_draws_with_chromas_own_workflow_and_still_checks_age(tmp_path):
    fake = FakeComfy()
    comfy.draw(tmp_path, "Aria Vale, a fictional adult, artistic nude", "aria-n", seed=3,
               opener=fake, wait=0, lane="explicit",
               checker=lambda p: {"20-29": 0.9, "10-19": 0.02})
    g = fake.jobs[0]
    by = {n["class_type"]: n["inputs"] for n in g.values()}
    assert by["UNETLoader"] == {"unet_name": comfy.CHROMA, "weight_dtype": "fp8_e4m3fn"}
    assert by["CLIPLoader"]["type"] == "chroma" and by["CFGGuider"]["cfg"] == 3.8
    assert by["BetaSamplingScheduler"] == {"model": ["2", 0], "steps": 26, "alpha": 0.45,
                                           "beta": 0.45}
    prov = json.loads((tmp_path / "artifacts/media/aria-n.png.provenance.json").read_text())
    assert prov["lane"] == "explicit" and prov["model"] == comfy.CHROMA
    with pytest.raises(comfy.ComfyError, match="under 20"):           # the age check still rules
        comfy.draw(tmp_path, "Aria Vale, adult", "aria-y", opener=FakeComfy(), wait=0,
                   lane="explicit", checker=lambda p: {"10-19": 0.5, "20-29": 0.5})


def test_explicit_setup_is_pinned_needs_the_picture_maker_and_room():
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    text = (root / "installer/bau-explicit-setup.sh").read_text()
    assert text == (root / "src/bau/data/setup/bau-explicit-setup.sh").read_text()
    for sha in ("d446d9695d08276f61e53653e025289dd96f7a489c27982a1fa54ecabc06642a",
                "a498f0485dc9536735258018417c3fd7758dc3bccc0a645feaa472b34955557a",
                "afc8e28272cd15db3919bacdb6918ce9c1ed22e96cb12c4d5ed0fba823529e38"):
        assert sha in text
    assert "sha256sum -c" in text and "bau-pictures-setup.sh" in text and "Make room" in text
    assert "/resolve/main/" not in text                    # every file at a pinned revision


def test_pictures_setup_brings_cuda_and_stops_a_crash_loop():
    # The owner's RTX 3060 (2026-11-09): driver 550 worked for nvidia-smi and Vulkan, but
    # libcuda1 was missing, so torch said "Found no NVIDIA driver" and the service restarted
    # 3761 times. Setup now installs libcuda1, checks torch sees CUDA, and the unit backs off.
    text = SETUP.read_text()
    assert "apt-get install -y libcuda1" in text
    assert "torch.cuda.is_available()" in text
    assert "StartLimitBurst=5" in text and "RestartSec=30" in text


def test_the_age_check_runs_on_the_processor_never_the_full_graphics_card():
    from pathlib import Path
    text = (Path(__file__).resolve().parents[1] / "src/bau/media/agecheck_run.py").read_text()
    assert 'os.environ["CUDA_VISIBLE_DEVICES"] = ""' in text and 'device="cpu"' in text
    assert text.index("CUDA_VISIBLE_DEVICES") < text.index("from transformers import")


# The owner's desktop, 2026-11-20: Chroma took 9 to 33 minutes a picture; draw gave up after 15
# minutes counted from sending, and left the job running for nobody. The line grew to 15 jobs.
NEVER = 10 ** 9


def _draw(tmp_path, fake, monkeypatch, **kw):
    monkeypatch.setattr(comfy.time, "sleep", lambda s: None)
    return comfy.draw(tmp_path, "a fictional adult, cafe", "pic", opener=fake, wait=60,
                      checker=lambda p: {"20-29": 0.9}, **kw)


def test_time_waiting_in_line_does_not_count_as_drawing_time(tmp_path, monkeypatch):
    fake = FakeComfy(polls_before_done=3, ahead=40, others=["someone-elses"])   # 40 min in line
    assert _draw(tmp_path, fake, monkeypatch, max_wait=600)["file"] == "pic.png"
    assert fake.calls == []                                     # nothing taken back


def test_a_picture_that_waits_too_long_in_line_leaves_the_line(tmp_path, monkeypatch):
    fake = FakeComfy(ahead=NEVER, others=["someone-elses"])
    with pytest.raises(comfy.ComfyError, match="taken out of the line"):
        _draw(tmp_path, fake, monkeypatch, max_line=3600)
    assert fake.calls == [("delete", ["p1"])] and fake.pending == []
    assert fake.running == ["someone-elses"]                    # never someone else's job


def test_a_picture_that_draws_too_long_is_stopped_not_left_running(tmp_path, monkeypatch):
    fake = FakeComfy(polls_before_done=NEVER)
    with pytest.raises(comfy.ComfyError, match="the job was stopped"):
        _draw(tmp_path, fake, monkeypatch, max_wait=900)
    assert fake.calls == [("interrupt", "p1")] and fake.running == []


def test_chroma_gets_its_measured_time_and_sfw_keeps_fifteen_minutes(tmp_path, monkeypatch):
    assert comfy.DRAW_EXPLICIT >= 33 * 60 and comfy.DRAW_SFW == 900
    fake = FakeComfy(polls_before_done=33)                      # 33 minutes of drawing
    assert _draw(tmp_path, fake, monkeypatch, lane="explicit")["file"] == "pic.png"
    assert fake.calls == []


def test_stopping_the_wait_takes_the_job_back(tmp_path, monkeypatch):
    fake = FakeComfy(ahead=NEVER)

    def stop(_s):
        raise KeyboardInterrupt
    monkeypatch.setattr(comfy.time, "sleep", stop)
    with pytest.raises(KeyboardInterrupt):
        comfy.draw(tmp_path, "a fictional adult, cafe", "pic", opener=fake, wait=60)
    assert fake.calls == [("delete", ["p1"])]


def _rented_gpu(monkeypatch, models, nodes=("IPAdapterUnifiedLoader",)):
    """A ComfyUI on a rented GPU behind the tunnel: nothing installed under COMFY_APP here."""
    monkeypatch.setattr(comfy, "COMFY_APP", Path("/nonexistent/comfyui"))
    monkeypatch.setattr(comfy, "CHROMA_FILES", Path("/nonexistent/chroma"))
    monkeypatch.setattr(comfy, "FACE_FILES", tuple(Path("/nonexistent") / f.name
                                                   for f in comfy.FACE_FILES))
    monkeypatch.setattr(comfy, "WAN_FILES", tuple(Path("/nonexistent") / f.name
                                                  for f in comfy.WAN_FILES))
    asked = []

    def call(opener, url, body=None, raw=False, timeout=60):
        asked.append(url)
        assert url.startswith(comfy.BASE + "/")          # only the tunnel's local end
        part = url[len(comfy.BASE) + 1:]
        if part.startswith("models/"):
            return models.get(part.split("/", 1)[1], [])
        if part.startswith("object_info/"):
            node = part.split("/", 1)[1]
            return {node: {}} if node in nodes else {}
        raise OSError("not served")
    monkeypatch.setattr(comfy, "_call", call)
    return asked


def test_models_on_the_rented_gpu_count_as_installed(monkeypatch):
    asked = _rented_gpu(monkeypatch, {
        "diffusion_models": [comfy.CHROMA, comfy.WAN],
        "text_encoders": [comfy.CHROMA_T5, comfy.WAN_TEXT],
        "vae": [comfy.CHROMA_VAE, comfy.WAN_VAE],
        "ipadapter": [comfy.FACE_FILES[1].name],
        "clip_vision": [comfy.FACE_FILES[2].name]})
    assert comfy.chroma_ready() and comfy.wan_ready() and comfy.face_ready()
    assert asked and comfy._generator() == "ComfyUI (rented GPU, SSH tunnel)"


def test_a_missing_file_or_node_on_the_rented_gpu_is_not_installed(monkeypatch):
    _rented_gpu(monkeypatch, {"diffusion_models": [comfy.CHROMA, comfy.WAN],
                              "text_encoders": [comfy.CHROMA_T5],
                              "vae": [comfy.CHROMA_VAE],
                              "ipadapter": [comfy.FACE_FILES[1].name],
                              "clip_vision": [comfy.FACE_FILES[2].name]}, nodes=())
    assert comfy.chroma_ready()
    assert not comfy.wan_ready()          # its text encoder is missing
    assert not comfy.face_ready()         # the face nodes are not there


def test_no_comfyui_answering_means_nothing_is_installed(monkeypatch):
    _rented_gpu(monkeypatch, {})
    monkeypatch.setattr(comfy, "_call", lambda *a, **k: (_ for _ in ()).throw(OSError("refused")))
    assert not (comfy.chroma_ready() or comfy.wan_ready() or comfy.face_ready())


def test_with_a_rented_gpu_the_age_check_still_runs_on_this_computer(monkeypatch, tmp_path):
    monkeypatch.setattr(comfy, "AGE_PYTHON", tmp_path / "no-desktop-python")
    python, model = comfy._age_paths()
    assert python == comfy.sdcpp.HOME / comfy.sdcpp.AGE_PYTHON
    assert model == comfy.sdcpp.HOME / comfy.sdcpp.AGE_DIR
    desktop = tmp_path / "python"
    desktop.write_text("")
    monkeypatch.setattr(comfy, "AGE_PYTHON", desktop)
    assert comfy._age_paths() == (desktop, comfy.AGE_DIR)
