"""Keep an 8 GB computer from freezing (the owner, 2026-12-30: "a way for Jarvis to work where
he don't crash that little 8 GB laptop").

Measured on the owner's laptop: a picture on the processor peaks at 3.7 GB (media/sdcpp.py), the
chat model holds about 3 GB, Colibri 6.5 GB at its default (installer/bau-colibri-setup.sh);
with Chrome and the desktop beside them, two at once is more than 8 GB, Linux runs out and the
whole screen stops. Two guards, both plain code:

* before a heavy job starts, ``room`` checks how much memory is really free (``MemAvailable``)
  and the job waits instead of starting;
* ``sudo bau ram guard`` caps each of BAU's model services at a share of this computer's
  memory (systemd's ``MemoryHigh=`` slows it, ``MemoryMax=`` stops only that service, read
  2026-12-30 at freedesktop.org/software/systemd/man/latest/systemd.resource-control.html:
  "a percentage value ... is taken relative to the installed physical memory"), so the model is
  stopped and restarted, never the desktop.
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

GB = 1024 ** 3
# A processor picture finished with 2.3 GB free on 2026-12-23 (slowly, the model read from its
# file); with less it would push the laptop into swapping.
PICTURE_NEED = int(2.3 * GB)
# Each model service: (MemoryHigh, MemoryMax) as a share of this computer's memory.
GUARD = {"bau-llm.service": ("60%", "70%"),
         "bau-colibri.service": ("70%", "80%"),
         "bau-pictures.service": ("40%", "50%")}
DROPIN = "bau-memory.conf"
COLIBRI_ENV = Path("/etc/bau/colibri.env")


def info(meminfo: Path = Path("/proc/meminfo")) -> dict[str, int]:
    """This computer's memory in bytes: total, available, swap total and free."""
    out = {}
    for line in meminfo.read_text().splitlines():
        key, _, rest = line.partition(":")
        if key in ("MemTotal", "MemAvailable", "SwapTotal", "SwapFree"):
            out[key] = int(rest.split()[0]) * 1024
    return out


def gb(n: int) -> str:
    return f"{n / GB:.1f} GB"


def room(need: int, what: str, meminfo: Path = Path("/proc/meminfo")) -> str | None:
    """None when ``need`` bytes are free; else why the job should wait, in plain words."""
    free = info(meminfo).get("MemAvailable", 0)
    if free >= need:
        return None
    return (f"not enough free memory for {what} now: {gb(free)} free, {gb(need)} needed. It "
            "waits so the computer does not freeze; close Chrome tabs or stop the chat model "
            "(sudo systemctl stop bau-llm) to make room")


def _unit_memory(unit: str, run: Any) -> int | None:
    p = run(["systemctl", "show", "-p", "ActiveState", "-p", "MemoryCurrent", unit],
            capture_output=True, text=True)
    vals = dict(x.split("=", 1) for x in (p.stdout or "").splitlines() if "=" in x)
    if vals.get("ActiveState") != "active":
        return None
    try:
        return int(vals.get("MemoryCurrent", ""))
    except ValueError:
        return None


def report(meminfo: Path = Path("/proc/meminfo"), run: Any = subprocess.run,
           etc: Path = Path("/etc/systemd/system")) -> dict[str, Any]:
    """What fills memory now, whether the guard is on, and what to do. Only looks."""
    m = info(meminfo)
    total, free = m.get("MemTotal", 0), m.get("MemAvailable", 0)
    services = {u: gb(n) for u in GUARD if (n := _unit_memory(u, run)) is not None}
    guarded = sorted(u for u in GUARD if (etc / f"{u}.d" / DROPIN).is_file())
    advice = []
    if "bau-llm.service" in services and "bau-colibri.service" in services:
        advice.append("two models run at once: keep one (sudo systemctl stop bau-llm)")
    if total and free < 0.15 * total:
        advice.append(f"only {gb(free)} free of {gb(total)}: close Chrome tabs, or stop a model")
    if not guarded:
        advice.append("turn the guard on once: sudo bau ram guard")
    if total and total < 12 * GB and colibri_cap() == 32:
        advice.append("Colibri keeps 32 experts (6.5 GB): sudo bau ram guard lowers it to 16")
    return {"total": gb(total), "free": gb(free),
            "swap": f"{gb(m.get('SwapTotal', 0) - m.get('SwapFree', 0))} of "
                    f"{gb(m.get('SwapTotal', 0))} used",
            "bau_models_running": services or "none", "guard_on_for": guarded or "none",
            "picture_can_start": free >= PICTURE_NEED, "do": advice or ["nothing: there is room"]}


def colibri_cap(env: Path = COLIBRI_ENV) -> int | None:
    try:
        for line in env.read_text().splitlines():
            if line.startswith("COLI_CAP="):
                return int(line.split("=", 1)[1])
    except (OSError, ValueError):
        pass
    return None


def dropin(unit: str) -> str:
    high, mx = GUARD[unit]
    return ("# BAU's memory guard (sudo bau ram guard, docs/RAM.md): past MemoryHigh this\n"
            "# model is slowed, past MemoryMax only it is stopped and restarted,\n"
            "# never the desktop.\n"
            f"[Service]\nMemoryHigh={high}\nMemoryMax={mx}\n")


def guard(etc: Path = Path("/etc/systemd/system"), meminfo: Path = Path("/proc/meminfo"),
          env: Path = COLIBRI_ENV, run: Any = subprocess.run) -> dict[str, Any]:
    """Root: write the cap for every BAU model service this computer has, and on a computer under
    12 GB lower Colibri's experts in memory from 32 to 16 (its own setting for a short laptop)."""
    done = []
    for unit in GUARD:
        if not (etc / unit).is_file():
            continue
        d = etc / f"{unit}.d"
        d.mkdir(parents=True, exist_ok=True)
        (d / DROPIN).write_text(dropin(unit))
        done.append(unit)
    lowered = False
    if info(meminfo).get("MemTotal", 0) < 12 * GB and colibri_cap(env) == 32:
        env.write_text(env.read_text().replace("COLI_CAP=32", "COLI_CAP=16"))
        lowered = True
    if done:
        run(["systemctl", "daemon-reload"], check=False)
        for unit in done:          # a running model takes its new cap when restarted
            run(["systemctl", "try-restart", unit], check=False)
    return {"capped": done or "no BAU model service on this computer",
            "colibri_experts": "lowered from 32 to 16" if lowered else "unchanged"}
