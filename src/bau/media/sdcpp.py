"""Pictures without a graphics card: stable-diffusion.cpp on the processor (docs/PICTURES.md).

The owner's ask (2026-12-03): pictures on the laptop, which has no NVIDIA card (Intel UHD 620),
so ComfyUI cannot draw there. And "the AI model should smart switch on and off": the picture
program is started for one picture and exits when it is saved, so its memory goes back to the
chat model at once; nothing stays loaded between pictures and no port is opened.

stable-diffusion.cpp (github.com/leejet/stable-diffusion.cpp, MIT, commit 5fdf590e, read
2026-12-03): one program, ``sd-cli``, with these options (``sd-cli --help`` at that commit):
-m model, --lora-model-dir, -p prompt (a ``<lora:NAME:WEIGHT>`` tag in the prompt loads a LoRA
from that folder), -n negative prompt, --steps, --cfg-scale, --sampling-method, --scheduler,
-W/-H, --taesd (tiny decoder), -t threads, -s seed, -o output file. The installer
(installer/bau-pictures-cpu-setup.sh) builds it and converts SDXL base 1.0 (the same file and
SHA-256 as ComfyUI's, comfy.MODEL) to 8-bit GGUF with its own ``-M convert --type q8_0``.

The speed-up, both pinned by SHA-256 in the installer:
  ByteDance/SDXL-Lightning  sdxl_lightning_4step_lora.safetensors (CreativeML Open RAIL++-M,
      the same licence family as SDXL; 4 steps, cfg 1, euler, sgm_uniform per its model card)
  madebyollin/taesdxl  diffusion_pytorch_model.safetensors (MIT; a small decoder)

Measured on the laptop (i7-8565U, 4 cores, 7.4 GiB, 2026-12-03), one 768x768 picture with the
chat model still running: full decoder 727 s (sampling 344 s, decode 349 s); tiny decoder
386 s (sampling 328 s, decode 25 s), peak memory 3.7 GB, the two pictures alike to the eye.
The Intel graphics chip (Vulkan) failed: the chat model holds its memory (0.7 GB free).

At cfg 1 stable-diffusion.cpp does not encode the negative prompt (src/api/
generation_program.cpp line 314 at 5fdf590e: encode_negative only when txt_cfg != 1), so
comfy.NEGATIVE has no effect here; the prompt check and the age check are what protect it. In
BAU's own end-to-end run (2026-12-03, her profile prompt, 25) the age model gave 0.101 and the
picture was rejected; two other test pictures gave 0.126 and 0.097.

Every picture still goes through comfy.draw's checks: nothing about minors in the prompt, the
age model before it is kept (its Python and files in this engine's own folder), the
provenance record and the audit row. This engine draws the sfw lane only, without the face
lock (IP-Adapter is not wired here yet).
"""

from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path
from typing import Any

HOME = Path("/usr/local/bau-pictures-cpu")
BIN = Path("bin/sd-cli")
MODEL = Path("models/sdxl_base_q8_0.gguf")
LORA_DIR = Path("models/lora")
LORA = "sdxl_lightning_4step_lora"
TAESD = Path("models/taesdxl.safetensors")
AGE_PYTHON = Path("venv/bin/python")
AGE_DIR = Path("age-model")
FILES = (BIN, MODEL, LORA_DIR / f"{LORA}.safetensors", TAESD, AGE_PYTHON,
         AGE_DIR / "model.safetensors")
NAME = "SDXL base 1.0 (q8_0) + SDXL-Lightning 4-step + TAESD-XL"
GENERATOR = "stable-diffusion.cpp (local, processor)"
STEPS, CFG, SAMPLER, SCHEDULER = 4, 1.0, "euler", "sgm_uniform"
SIZE = 768                  # measured above; 1024 is about 1.8 times the work
DRAW = 1800.0               # seconds for one picture: about 4.7 times the measured 386 s


class LaptopError(RuntimeError):
    pass


def ready(home: Path | None = None) -> bool:
    """Every file the engine needs is installed. Ready is all there is: it runs per picture."""
    home = home or HOME
    return all((home / f).is_file() for f in FILES)


def command(prompt: str, negative: str, seed: int, width: int, height: int, out: Path,
            home: Path = HOME) -> list[str]:
    return [str(home / BIN), "-m", str(home / MODEL), "--lora-model-dir", str(home / LORA_DIR),
            "-p", f"{prompt} <lora:{LORA}:1>", "-n", negative,
            "--steps", str(STEPS), "--cfg-scale", str(CFG), "--sampling-method", SAMPLER,
            "--scheduler", SCHEDULER, "-W", str(width), "-H", str(height),
            "--taesd", str(home / TAESD), "-t", "4", "-s", str(seed), "-o", str(out),
            # The model read from its file, not copied into memory: on 2026-12-23 only 2.3 GB
            # was free beside Chrome and the chat model, and every run failed with "RAM weight
            # capacity exceeded" (3.45 GB asked); with --mmap the same picture took 1172 s.
            "--mmap"]


def render(prompt: str, negative: str, seed: int, width: int = SIZE, height: int = SIZE,
           home: Path | None = None, run: Any = subprocess.run, timeout: float = DRAW) -> bytes:
    """Draw one picture and return its PNG bytes. The program starts, draws and exits: the
    picture model is in memory only while it draws (the owner's "switch on and off")."""
    home = home or HOME
    if not ready(home):
        raise LaptopError("pictures on the processor are not installed: "
                          "sudo bash bau-pictures-cpu-setup.sh")
    from .. import ram
    full = ram.room(ram.PICTURE_NEED, "a picture")   # never start one into a full memory
    if full:
        raise LaptopError(full)
    with tempfile.TemporaryDirectory(prefix="bau-draw-") as tmp:
        out = Path(tmp) / "out.png"
        try:
            done = run(["nice", "-n", "10", *command(prompt, negative, seed, width, height, out,
                                                      home)],
                       capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired as e:   # run() kills the program; its memory is freed
            raise LaptopError(f"no picture after {int(timeout)} s; it was stopped") from e
        if done.returncode != 0 or not out.is_file():
            why = (done.stderr or done.stdout or "").strip().splitlines()
            raise LaptopError("the picture program failed: " + (why[-1] if why else
                                                                 f"exit {done.returncode}"))
        return out.read_bytes()
