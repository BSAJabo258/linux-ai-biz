"""The tablet over USB (src/bau/tablet.py) with a fake adb: no device, no network."""

from __future__ import annotations

from pathlib import Path

import pytest

from bau.tablet import Tablet, parse_devices

DEVICES = ("List of devices attached\n"
           "TAB1 device usb:1-1 product:x model:Tab_9185W device:y transport_id:1\n")
SHELL = {
    "dumpsys battery": "  AC powered: false\n  USB powered: true\n  level: 94\n",
    "df -k /data": ("Filesystem 1K-blocks Used Available Use% Mounted\n"
                    "/dev/dm 100 50 10171187 1% /data"),
    "dumpsys power": "mWakefulness=Awake\n",
    "dumpsys activity activities": ("  topResumedActivity=ActivityRecord"
                                    "{1 u0 com.bau.bc16/.Main t9}"),
    "dumpsys package com.bau.bc16": "    versionName=2.18.1-beta\n",
    "getprop ro.build.version.release": "15",
    "pm path com.bau.bc16": "package:/data/app/base.apk",
    "pidof com.bau.bc16": "4321",
}


class FakeAdb:
    def __init__(self, devices: str = DEVICES, install: str = "Success"):
        self.calls: list[list[str]] = []
        self.devices, self.install_out = devices, install

    def run(self, args: list[str], timeout: int) -> tuple[int, str]:
        self.calls.append(args)
        if args[:1] == ["devices"]:
            return 0, self.devices
        if args[2:3] == ["shell"]:
            cmd = " ".join(args[3:])
            if cmd.startswith("monkey"):
                return 0, "Events injected: 1"
            if cmd.startswith("am force-stop"):
                return 0, ""
            return (0, SHELL[cmd]) if cmd in SHELL else (1, "")
        if args[2:3] == ["logcat"]:
            return 0, ("E/chromium( 4321): Uncaught TypeError\n"
                       "E/other  ( 999): not ours\n")
        if args[2:3] == ["install"]:
            return 0, self.install_out
        return 1, ""

    def run_bytes(self, args: list[str], timeout: int) -> tuple[int, bytes]:
        self.calls.append(args)
        if "screencap" in args:
            return 0, b"\x89PNG" + b"0" * 100
        if "run-as" in args:
            return 0, b"t" * 4096
        return 1, b""


def tab(tmp_path: Path, adb: FakeAdb | None = None) -> tuple[Tablet, FakeAdb]:
    adb = adb or FakeAdb()
    return Tablet(tmp_path, adb.run, adb.run_bytes), adb


def test_parse_devices_states():
    d = parse_devices("List of devices attached\nA device model:X_1\nB unauthorized usb:2\n")
    assert d == [{"serial": "A", "state": "device", "model": "X 1"},
                 {"serial": "B", "state": "unauthorized", "model": ""}]


def test_status_reads_the_tablet(tmp_path):
    t, _ = tab(tmp_path)
    s = t.status()
    assert s["battery_percent"] == 94 and s["charging"] and s["free_space_gb"] == 9.7
    assert s["screen"] == "awake" and s["app_in_front"] == "com.bau.bc16"
    assert s["owner_apps"] == {"BC-16 (DJ Beat Creator)": "2.18.1-beta"}
    assert s["android"] == "15" and s["model"] == "Tab 9185W"


@pytest.mark.parametrize("devices,words", [
    ("List of devices attached\n", "No tablet is connected"),
    ("List of devices attached\nA unauthorized usb:1\n", "press Allow"),
    ("List of devices attached\nA device model:x\nB device model:y\n", "say which"),
])
def test_no_single_allowed_tablet_is_said_plainly(tmp_path, devices, words):
    t, _ = tab(tmp_path, FakeAdb(devices))
    with pytest.raises(ValueError, match=words):
        t.status()


def test_screenshot_stays_on_this_computer_and_old_ones_go(tmp_path):
    t, _ = tab(tmp_path)
    shots = tmp_path / "tablet" / "shots"
    shots.mkdir(parents=True)
    for i in range(25):
        (shots / f"tablet-2026010{i:02d}.png").write_bytes(b"x")
    out = t.screenshot()
    assert Path(out["saved"]).read_bytes().startswith(b"\x89PNG")
    assert len(list(shots.glob("tablet-*.png"))) == 20


def test_app_errors_only_that_app(tmp_path):
    t, _ = tab(tmp_path)
    out = t.app_errors("com.bau.bc16")
    assert out["running"] and out["errors"] == ["E/chromium( 4321): Uncaught TypeError"]


def test_open_and_stop_only_real_app_names(tmp_path):
    t, adb = tab(tmp_path)
    assert t.open_app("com.bau.bc16") == {"opened": "com.bau.bc16"}
    assert t.stop_app("com.bau.bc16") == {"stopped": "com.bau.bc16"}
    assert "error" in t.open_app("com.not.installed")
    for bad in ("rm -rf /", "com.bau.bc16; reboot", ""):
        with pytest.raises(ValueError):
            t.open_app(bad)
    flat = [" ".join(c) for c in adb.calls]
    assert not any("reboot" in c or "rm " in c for c in flat)


def test_backup_writes_a_tar_here(tmp_path):
    t, _ = tab(tmp_path)
    out = t.backup_app("com.bau.bc16")
    assert Path(out["saved"]).stat().st_size == 4096


def test_install_only_from_the_apk_folders_and_never_downgrade(tmp_path):
    t, adb = tab(tmp_path)
    folder = tmp_path / "tablet" / "apks"
    folder.mkdir(parents=True)
    apk = folder / "BC16.apk"
    apk.write_bytes(b"PK" + b"0" * 2000)
    card = t.apk_card(str(apk))
    assert "SHA-256" in card["summary"] and "BC16.apk" in card["summary"]
    assert t.install(str(apk)) == {"installed": "BC16.apk"}
    inst = [c for c in adb.calls if "install" in c][0]
    assert "-r" in inst and "-d" not in inst and "-g" not in inst
    outside = tmp_path / "elsewhere.apk"
    outside.write_bytes(b"PK")
    with pytest.raises(ValueError, match="Only APKs in"):
        t.apk_card(str(outside))
    with pytest.raises(ValueError, match="not an APK"):
        t.install(str(folder / "missing.apk"))


def test_install_refusal_is_reported(tmp_path):
    t, _ = tab(tmp_path, FakeAdb(install="Failure [INSTALL_FAILED_VERSION_DOWNGRADE]"))
    folder = tmp_path / "tablet" / "apks"
    folder.mkdir(parents=True)
    (folder / "a.apk").write_bytes(b"PK")
    assert t.install(str(folder / "a.apk"))["error"].endswith("INSTALL_FAILED_VERSION_DOWNGRADE")


def test_jarvis_tools_kinds_and_card(tmp_path, monkeypatch):
    """read tools look, act tools change little, the install is only staged for the owner."""
    from bau import assistant
    names = {"tablet_status": "read", "tablet_screenshot": "read", "tablet_app_errors": "read",
             "tablet_open_app": "act", "tablet_stop_app": "act", "tablet_backup_app": "act",
             "tablet_install_apk": "confirm"}
    j = assistant.Assistant.__new__(assistant.Assistant)
    j.home = tmp_path
    tools = {t.name: t for t in assistant.Assistant._tools(j) if t.name in names}
    assert {n: t.kind for n, t in tools.items()} == names
    assert tools["tablet_install_apk"].stage is not None
    adb = FakeAdb()
    monkeypatch.setattr("bau.tablet.run_adb", adb.run)
    monkeypatch.setattr("bau.tablet.Tablet.__init__.__defaults__", (adb.run, adb.run_bytes))
    assert j.t_tablet_status()["battery_percent"] == 94
    with pytest.raises(ValueError):
        j._tablet_card(str(tmp_path / "x.apk"))


# ---------------------------------------------------------------- BAU Watch through the cable
class LinkAdb(FakeAdb):
    """adb reverse as the real one answers: --list prints the mappings, one per line."""

    def __init__(self, watch: bool = True, refuse: bool = False, **kw):
        super().__init__(**kw)
        self.watch, self.refuse, self.rev = watch, refuse, []

    def run(self, args, timeout):
        if args[2:3] == ["reverse"]:
            self.calls.append(args)
            if args[3:] == ["--list"]:
                return 0, "".join(f"UsbFfs {a} {b}\n" for a, b in self.rev)
            if self.refuse:
                return 1, "error: closed"
            self.rev.append((args[3], args[4]))
            return 0, ""
        if args[3:] == ["pm", "path", "bau.watch"]:
            self.calls.append(args)
            return (0, "package:/data/app/watch.apk") if self.watch else (1, "")
        return super().run(args, timeout)


def test_bau_watch_is_linked_to_the_laptops_ssh_port_once(tmp_path):
    adb = LinkAdb()
    t, _ = tab(tmp_path, adb)
    out = t.link_watch()
    assert out["linked"] == "TAB1" and "USB cable" in out["next"]
    assert adb.rev == [("tcp:8722", "tcp:22")]      # Tunnel.USB_PORT -> the laptop's sshd
    assert t.link_watch().get("already") and len(adb.rev) == 1


def test_no_link_without_bau_watch_or_when_adb_refuses(tmp_path):
    t, adb = tab(tmp_path, LinkAdb(watch=False))
    assert "not installed" in t.link_watch()["error"] and adb.rev == []
    t, _ = tab(tmp_path, LinkAdb(refuse=True))
    assert "could not link" in t.link_watch()["error"]


def test_jarvis_links_each_plugged_in_tablet_by_himself_and_audits_it(tmp_path):
    import json

    from bau import tablet as T
    adb = LinkAdb(devices=DEVICES + "TAB2 unauthorized usb:1-2\n")
    t, _ = tab(tmp_path, adb)
    T.watch(tmp_path, t, sleep=lambda s: None, rounds=3)
    assert adb.rev == [("tcp:8722", "tcp:22")]      # once, for the allowed tablet only
    rows = [json.loads(x) for x in (tmp_path / "audit" / "chain.jsonl").read_text()
            .splitlines()]
    assert [(r["event"], r["data"]) for r in rows] == [("tablet.watch_linked",
                                                        {"serial": "TAB1"})]
    # nothing plugged in, or adb gone mid-call: quiet, and Jarvis keeps running
    T.watch(tmp_path, tab(tmp_path, LinkAdb(devices="List of devices attached\n"))[0],
            sleep=lambda s: None, rounds=1)

    class Broken:
        def auto_link(self):
            raise OSError("cable pulled")
    T.watch(tmp_path, Broken(), sleep=lambda s: None, rounds=1)


def test_status_names_bau_watch_by_its_real_app_id(tmp_path):
    from bau import tablet as T
    assert T.WATCH == "bau.watch" and T.APPS[T.WATCH] == "BAU Watch"
    gradle = Path(__file__).resolve().parents[1] / "android" / "app" / "build.gradle.kts"
    assert f'applicationId = "{T.WATCH}"' in gradle.read_text()
    tunnel = (Path(__file__).resolve().parents[1] / "android" / "tunnel" / "src" / "main" /
              "java" / "bau" / "watch" / "Tunnel.java").read_text()
    assert f"USB_PORT = {T.WATCH_PORT};" in tunnel   # the app and Jarvis agree on the port


class DeskAdb(FakeAdb):
    """A tablet with Career Coach installed; pushes recorded, or refused."""

    def __init__(self, refuse: bool = False, coach: bool = True):
        super().__init__()
        self.pushed: list[tuple[str, str]] = []
        self.refuse, self.coach = refuse, coach

    def run(self, args, timeout):
        if args[2:3] == ["push"]:
            if self.refuse:
                return 1, "adb: error: failed to copy"
            self.pushed.append((args[3], args[4]))
            return 0, "1 file pushed"
        if args[3:] == ["pm", "path", "bau.coach"]:
            return (0, "package:/data/app/coach.apk") if self.coach else (1, "")
        return super().run(args, timeout)


def test_the_desk_goes_to_the_tablets_download_folder_for_the_coach(tmp_path):
    import json
    import stat
    t, adb = tab(tmp_path, DeskAdb())
    out = t.push_desk()
    assert out["copied"] == "/sdcard/Download/bau-desk.json" and out["departments"] == 7
    local = tmp_path / "tablet" / "desk.json"
    assert adb.pushed == [(str(local), "/sdcard/Download/bau-desk.json")]
    assert stat.S_IMODE(local.stat().st_mode) == 0o600
    d = json.loads(local.read_text())
    assert d["kind"] == "bau-desk" and "sales" in d["desk"]    # what Business.Desk reads
    assert "could not copy" in tab(tmp_path, DeskAdb(refuse=True))[0].push_desk()["error"]


def test_jarvis_refreshes_the_coachs_desk_at_most_hourly_and_only_with_the_coach(tmp_path):
    import time

    from bau import tablet as T
    t, adb = tab(tmp_path, DeskAdb())
    assert t.auto_desk() == ["TAB1"] and len(adb.pushed) == 1
    assert t.auto_desk() == [] and len(adb.pushed) == 1             # within the hour
    assert t.auto_desk(now=time.time() + T.DESK_EVERY + 1) == ["TAB1"]
    t2, adb2 = tab(tmp_path / "other", DeskAdb(coach=False))
    assert t2.auto_desk() == [] and adb2.pushed == []
