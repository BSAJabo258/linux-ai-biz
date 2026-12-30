"""Jarvis and the owner's Android tablet over USB (the owner's ask, 2026-12-18).

When the tablet is plugged in with USB debugging on, Jarvis can look at it and do a few
safe things with it through ``adb`` (Android Debug Bridge, installed on the laptop:
``adb version`` printed "Android Debug Bridge version 1.0.41, Version 34.0.5-debian",
2026-12-18). The tablet itself decides who may: Android shows "Allow USB debugging?" with
the laptop's key the first time, and only an allowed computer is listed as ``device``.

What each kind of step may do (assistant.py's three kinds):

* read:    status (model, Android version, battery, free space, screen, the app in front,
           the versions of the owner's apps), a screenshot kept on the laptop only, and the
           error lines one app logged.
* act:     open or stop an app that is installed, and copy one app's data to the laptop
           (works only for a debuggable build: Android's ``run-as`` refuses the others).
* link:    while BAU Watch is on a plugged-in tablet, map its port 8722 to the laptop's SSH
           port (``adb reverse tcp:8722 tcp:22``), so BAU Watch reaches Jarvis through the
           cable with the same sign-in and pinned host key as over Wi-Fi (the owner's ask,
           2026-12-18). Jarvis does it by itself every 20 s while he runs (``watch``); the
           mapping ends when the cable comes out. Any app on the tablet could reach that port,
           as any device on the Wi-Fi can reach port 22: SSH still asks for the tablet's key.
* confirm: install or update an APK from the laptop's own folders. The owner sees the
           file, its size and its SHA-256 on the card first. Never a downgrade (no ``-d``)
           and never "grant every permission" (no ``-g``).

Never, by design: uninstalling, wiping or resetting the tablet, ``adb root``, a raw shell
command, tapping or typing on the screen, or sending a screenshot to a model.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

# (returncode, text) for one adb call; tests pass a fake.
Runner = Callable[[list[str], int], tuple[int, str]]

# The owner's apps whose versions status reports (package -> name the owner uses).
WATCH = "bau.watch"               # BAU Watch's applicationId (android/app/build.gradle.kts)
COACH = "bau.coach"               # Career Coach's (android/coach/build.gradle.kts)
APPS = {"com.bau.bc16": "BC-16 (DJ Beat Creator)", WATCH: "BAU Watch", COACH: "Career Coach"}
DESK_EVERY = 3600                  # seconds between fresh desk files for the coach
WATCH_PORT = 8722                  # Tunnel.USB_PORT in android/tunnel
SSH_PORT = 22
LINK_EVERY = 20
PACKAGE = re.compile(r"^[A-Za-z][\w]*(\.[A-Za-z][\w]*)+$")
KEEP_SHOTS = 20


def run_adb(args: list[str], timeout: int = 30) -> tuple[int, str]:
    if not shutil.which("adb"):
        return 127, "adb is not installed on this computer (sudo apt install adb)"
    try:
        r = subprocess.run(["adb", *args], capture_output=True, timeout=timeout, check=False)
    except subprocess.TimeoutExpired:
        return 124, f"adb {' '.join(args[:3])} took longer than {timeout} s"
    out = r.stdout.decode("utf-8", "replace") + r.stderr.decode("utf-8", "replace")
    return r.returncode, out


def run_adb_bytes(args: list[str], timeout: int = 60) -> tuple[int, bytes]:
    if not shutil.which("adb"):
        return 127, b""
    try:
        r = subprocess.run(["adb", *args], capture_output=True, timeout=timeout, check=False)
    except subprocess.TimeoutExpired:
        return 124, b""
    return r.returncode, r.stdout


def parse_devices(text: str) -> list[dict[str, str]]:
    """``adb devices -l`` -> [{serial, state, model}]; state is device, unauthorized, offline."""
    out = []
    for line in text.splitlines()[1:]:
        parts = line.split()
        if len(parts) < 2 or line.startswith("*"):
            continue
        model = next((p.split(":", 1)[1] for p in parts[2:] if p.startswith("model:")), "")
        out.append({"serial": parts[0], "state": parts[1], "model": model.replace("_", " ")})
    return out


class Tablet:
    """One plugged-in tablet. ``serial`` may be left out when exactly one is allowed."""

    def __init__(self, home: Path, run: Runner = run_adb,
                 run_bytes: Callable[[list[str], int], tuple[int, bytes]] = run_adb_bytes):
        self.home = home
        self.run = run
        self.run_bytes = run_bytes

    # ------------------------------------------------------------ which tablet
    def devices(self) -> list[dict[str, str]]:
        code, text = self.run(["devices", "-l"], 15)
        return parse_devices(text) if code == 0 else []

    def pick(self, serial: str = "") -> str:
        """The serial to use, or ValueError saying plainly what the owner can do."""
        devs = self.devices()
        ready = [d for d in devs if d["state"] == "device"]
        if serial:
            if any(d["serial"] == serial for d in ready):
                return serial
            raise ValueError(f"Tablet {serial} is not connected and allowed.")
        if not ready:
            if any(d["state"] == "unauthorized" for d in devs):
                raise ValueError("The tablet is plugged in but has not allowed this computer: "
                                 "on the tablet, press Allow on 'Allow USB debugging?'.")
            raise ValueError("No tablet is connected. Plug it in with USB debugging on "
                             "(Settings > Developer options > USB debugging).")
        if len(ready) > 1:
            raise ValueError("More than one tablet is connected; say which: "
                             + ", ".join(f"{d['serial']} ({d['model']})" for d in ready))
        return ready[0]["serial"]

    def _sh(self, serial: str, cmd: list[str], timeout: int = 20) -> str:
        code, out = self.run(["-s", serial, "shell", *cmd], timeout)
        return out.strip() if code == 0 else ""

    # ------------------------------------------------------------ read
    def status(self, serial: str = "") -> dict[str, Any]:
        s = self.pick(serial)
        bat = self._sh(s, ["dumpsys", "battery"])
        level = re.search(r"level: (\d+)", bat)
        plugged = any(re.search(rf"{k} powered: true", bat) for k in ("AC", "USB", "Wireless"))
        df = self._sh(s, ["df", "-k", "/data"]).splitlines()
        free_gb = None
        if len(df) > 1 and len(df[1].split()) >= 4 and df[1].split()[3].isdigit():
            free_gb = round(int(df[1].split()[3]) / 1048576, 1)
        power = self._sh(s, ["dumpsys", "power"])
        awake = re.search(r"mWakefulness=(\w+)", power)
        act = self._sh(s, ["dumpsys", "activity", "activities"])
        front = re.search(r"(?:topResumedActivity|mResumedActivity)[^\n]*? ([\w.]+)/", act)
        apps = {}
        for pkg, name in APPS.items():
            info = self._sh(s, ["dumpsys", "package", pkg])
            ver = re.search(r"versionName=(\S+)", info)
            if ver:
                apps[name] = ver.group(1)
        dev = next((d for d in self.devices() if d["serial"] == s), {})
        return {"serial": s, "model": dev.get("model", ""),
                "android": self._sh(s, ["getprop", "ro.build.version.release"]),
                "battery_percent": int(level.group(1)) if level else None,
                "charging": plugged, "free_space_gb": free_gb,
                "screen": (awake.group(1).lower() if awake else "unknown"),
                "app_in_front": front.group(1) if front else "", "owner_apps": apps}

    def screenshot(self, serial: str = "") -> dict[str, Any]:
        """Saves a PNG under BAU_HOME/tablet/shots (last 20 kept). Never sent to a model."""
        s = self.pick(serial)
        code, png = self.run_bytes(["-s", s, "exec-out", "screencap", "-p"], 30)
        if code != 0 or not png.startswith(b"\x89PNG"):
            return {"error": "The tablet did not return a screenshot (is the screen locked?)."}
        d = self.home / "tablet" / "shots"
        d.mkdir(parents=True, exist_ok=True)
        path = d / f"tablet-{time.strftime('%Y%m%d-%H%M%S')}.png"
        path.write_bytes(png)
        for old in sorted(d.glob("tablet-*.png"))[:-KEEP_SHOTS]:
            old.unlink()
        return {"saved": str(path), "bytes": len(png),
                "note": "kept on this computer only; open it to see the tablet's screen"}

    def app_errors(self, package: str, serial: str = "", lines: int = 30) -> dict[str, Any]:
        """The error lines one app logged since the tablet's log was last cleared."""
        s = self.pick(serial)
        _check_package(package)
        pid = self._sh(s, ["pidof", package])
        code, log = self.run(["-s", s, "logcat", "-d", "-v", "brief", "*:E"], 30)
        if code != 0:
            return {"error": "Could not read the tablet's log."}
        mine = [ln for ln in log.splitlines()
                if (pid and f"({pid.split()[0]:>5})" in ln) or package in ln]
        return {"package": package, "running": bool(pid), "errors": mine[-lines:],
                "count": len(mine)}

    # ------------------------------------------------------------ act
    def open_app(self, package: str, serial: str = "") -> dict[str, Any]:
        s = self.pick(serial)
        _check_package(package)
        if not self._sh(s, ["pm", "path", package]):
            return {"error": f"{package} is not installed on the tablet."}
        code, out = self.run(["-s", s, "shell", "monkey", "-p", package, "-c",
                              "android.intent.category.LAUNCHER", "1"], 20)
        ok = code == 0 and "No activities found" not in out and "aborted" not in out
        return {"opened": package} if ok else {"error": f"Android would not open {package}."}

    def stop_app(self, package: str, serial: str = "") -> dict[str, Any]:
        s = self.pick(serial)
        _check_package(package)
        code, _ = self.run(["-s", s, "shell", "am", "force-stop", package], 20)
        return {"stopped": package} if code == 0 else {"error": f"Could not stop {package}."}

    def backup_app(self, package: str, serial: str = "") -> dict[str, Any]:
        """Copies one app's private data to BAU_HOME/tablet/backups as a .tar."""
        s = self.pick(serial)
        _check_package(package)
        code, data = self.run_bytes(["-s", s, "exec-out", "run-as", package, "tar", "cf",
                                     "-", "."], 600)
        if code != 0 or len(data) < 1024:
            return {"error": f"Android refused to copy {package}'s data: only a debuggable "
                             "(test) build allows it."}
        d = self.home / "tablet" / "backups"
        d.mkdir(parents=True, exist_ok=True)
        path = d / f"{package}-{time.strftime('%Y%m%d-%H%M%S')}.tar"
        path.write_bytes(data)
        return {"saved": str(path), "megabytes": round(len(data) / 1e6, 1)}

    # ------------------------------------------------------------ the business file
    DESK_ON_TABLET = "/sdcard/Download/bau-desk.json"

    def push_desk(self, serial: str = "") -> dict[str, Any]:
        """The department desk (src/bau/desk.py) as a file in the tablet's Download folder,
        where Career Coach's Business tab picks it up: its own model then works from it with
        no network. Only what the desk holds: public business pages, offers, campaigns,
        products; never a customer's email."""
        s = self.pick(serial)
        from .desk import desk
        d = {"kind": "bau-desk", "exported_at": time.strftime("%Y-%m-%dT%H:%M:%SZ",
                                                              time.gmtime()),
             "desk": desk(self.home)}
        path = self.home / "tablet" / "desk.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch(mode=0o600)
        path.write_text(json.dumps(d, default=str))
        code, out = self.run(["-s", s, "push", str(path), self.DESK_ON_TABLET], 60)
        if code != 0:
            return {"error": "adb could not copy the file: " + out.strip()[-200:]}
        return {"copied": self.DESK_ON_TABLET, "departments": len(d["desk"]),
                "next": "In Career Coach: Setup, then Pick the business file, then Download, "
                        "then bau-desk.json."}

    # ------------------------------------------------------------ link
    def linked(self, serial: str) -> bool:
        code, out = self.run(["-s", serial, "reverse", "--list"], 15)
        return code == 0 and f"tcp:{WATCH_PORT} tcp:{SSH_PORT}" in out

    def link_watch(self, serial: str = "") -> dict[str, Any]:
        """BAU Watch reaches Jarvis through the cable (see the top of this file)."""
        s = self.pick(serial)
        if not self._sh(s, ["pm", "path", WATCH]):
            return {"error": "BAU Watch is not installed on the tablet."}
        if self.linked(s):
            return {"linked": s, "already": True}
        code, out = self.run(["-s", s, "reverse", f"tcp:{WATCH_PORT}", f"tcp:{SSH_PORT}"], 15)
        if code != 0:
            return {"error": "adb could not link the cable: " + out.strip()[-200:]}
        return {"linked": s, "next": "In BAU Watch the status line says 'live · USB cable'."}

    def auto_link(self) -> list[str]:
        """Each allowed tablet with BAU Watch that is not linked yet; the ones it linked."""
        done = []
        for d in self.devices():
            s = d["serial"]
            if d["state"] == "device" and not self.linked(s) and \
                    "linked" in self.link_watch(s):
                done.append(s)
        return done

    def auto_desk(self, now: float | None = None) -> list[str]:
        """Each allowed tablet with Career Coach gets a fresh desk file, at most once an hour;
        the ones it copied to."""
        path = self.home / "tablet" / "desk.json"
        if path.exists() and (now or time.time()) - path.stat().st_mtime < DESK_EVERY:
            return []
        done = []
        for d in self.devices():
            s = d["serial"]
            if d["state"] == "device" and self._sh(s, ["pm", "path", COACH]) and \
                    "copied" in self.push_desk(s):
                done.append(s)
        return done

    # ------------------------------------------------------------ confirm
    def apk_folders(self) -> list[Path]:
        return [self.home / "tablet" / "apks", Path.home() / "apks"]

    def apk_card(self, apk: str, serial: str = "") -> dict[str, Any]:
        """What the owner reads before an install. ValueError when it cannot be installed."""
        p = self._apk(apk)
        s = self.pick(serial)
        dev = next((d for d in self.devices() if d["serial"] == s), {})
        digest = hashlib.sha256(p.read_bytes()).hexdigest()
        return {"summary": f"Install {p.name} ({round(p.stat().st_size / 1e6, 1)} MB) on the "
                           f"tablet {dev.get('model') or s}? It replaces the app's older "
                           f"version and keeps its data. SHA-256 {digest}.",
                "preview": str(p)}

    def install(self, apk: str, serial: str = "") -> dict[str, Any]:
        p = self._apk(apk)
        s = self.pick(serial)
        code, out = self.run(["-s", s, "install", "-r", str(p)], 300)
        if code == 0 and "Success" in out:
            return {"installed": p.name}
        reason = re.search(r"Failure \[([^\]]+)\]", out)
        return {"error": "The tablet refused the install: "
                         + (reason.group(1) if reason else out.strip()[-200:])}

    def _apk(self, apk: str) -> Path:
        p = Path(apk).expanduser().resolve()
        if p.suffix != ".apk" or not p.is_file():
            raise ValueError(f"{apk} is not an APK file on this computer.")
        if not any(p.is_relative_to(f.resolve()) for f in self.apk_folders()):
            raise ValueError("Only APKs in " + " or ".join(str(f) for f in self.apk_folders())
                             + " can be installed.")
        return p


def _check_package(package: str) -> None:
    if not PACKAGE.match(package or ""):
        raise ValueError(f"{package!r} is not an Android app name (like com.bau.bc16).")


def watch(home: Path, tablet: Tablet | None = None, every: float = LINK_EVERY,
          sleep: Callable[[float], None] = time.sleep, rounds: int | None = None) -> None:
    """While Jarvis runs: link BAU Watch through the cable whenever a tablet is plugged in,
    and give Career Coach a fresh desk file at most once an hour. Quiet when adb is missing
    or nothing is plugged in; one audit row per new link or copy."""
    from .audit import AuditLog
    t = tablet or Tablet(home)
    n = 0
    while rounds is None or n < rounds:
        n += 1
        try:
            for serial in t.auto_link():
                AuditLog(home / "audit" / "chain.jsonl").append(
                    "tablet.watch_linked", "process:jarvis", {"serial": serial})
            for serial in t.auto_desk():
                AuditLog(home / "audit" / "chain.jsonl").append(
                    "tablet.desk_copied", "process:jarvis", {"serial": serial})
        except Exception:  # a cable pulled mid-call must never stop Jarvis
            pass
        sleep(every)
