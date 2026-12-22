"""Setup steps pop up for the owner (the owner's ask, 2026-11-02: "a pop-up menu for me to
click the accept button so that it can continue"). Every setup step still waiting on this
computer appears in Jarvis by itself as a card with Accept; Accept runs it (a terminal window
for anything that needs the owner's password), and a step that is done disappears. Nothing
runs without the owner's click; owner-only values (prices) are typed by the owner, never
filled in. Fakes only. Written before the code."""

from pathlib import Path

import pytest
import yaml

from bau import setup_steps as S


class Box:
    """This computer: which services answer, what the card and the files say."""

    def __init__(self, tmp, nvidia=True, driver=False, pictures=False, search=False,
                 update="off", laws_new=False, profile_prices=None, autopilot=False):
        self.home = tmp / "home"
        (self.home / "regulations").mkdir(parents=True)
        (self.home / "regulations" / ("creator.yaml" if laws_new else "ai.yaml")).write_text(
            "[]\n")
        (self.home / "creators").mkdir()
        prof = {"id": "aria"} | ({"prices": profile_prices} if profile_prices else {})
        if profile_prices:
            prof["explicit_boundaries"] = ["no real people"]
        (self.home / "creators" / "aria.yaml").write_text(yaml.safe_dump(prof))
        self.facts = {"nvidia": nvidia, "driver": driver, "pictures": pictures,
                      "search": search, "update": update, "autopilot": autopilot,
                      "room": False, "explicit": False, "video": False,
                      "pictures_installed": pictures, "pictures_running": pictures,
                      "pictures_cpu": False, "small_memory": False}
        self.opened = []

    def probe(self, what):
        return self.facts[what]

    def terminal(self, title, command):
        self.opened.append((title, command))
        return True


@pytest.fixture(autouse=True)
def no_fanvue_keys(monkeypatch):
    """This computer's own /etc/bau/platforms.env must not decide what a test sees."""
    from bau import fanvue
    monkeypatch.setattr(fanvue, "_env_file", lambda path: {})
    monkeypatch.delenv("FANVUE_CLIENT_ID", raising=False)
    monkeypatch.delenv("FANVUE_CLIENT_SECRET", raising=False)


def fanvue_done(home, monkeypatch, automaton=True):
    """Fanvue's app keys here, logged in, autopost chosen and (optionally) the automaton on."""
    import json
    monkeypatch.setenv("FANVUE_CLIENT_ID", "id")
    monkeypatch.setenv("FANVUE_CLIENT_SECRET", "secret")
    (home / "secrets").mkdir(exist_ok=True)
    from bau.fanvue import SCOPES
    (home / "secrets" / "fanvue.json").write_text(json.dumps(
        {"access_token": "a", "refresh_token": "r", "expires_at": 9e12, "scope": SCOPES}))
    (home / "fanvue").mkdir(exist_ok=True)
    (home / "fanvue" / "autopost.json").write_text(json.dumps(
        {"on": True, "audience": "subscribers", "per_day": 2, "by": "human:owner"}))
    if automaton:
        (home / "automaton").mkdir(exist_ok=True)
        (home / "automaton" / "state.json").write_text(json.dumps(
            {"on": True, "started_at": "2026-11-10T00:00:00+00:00", "budget_usd": 0}))


@pytest.fixture
def box(tmp_path):
    return Box(tmp_path)


def ids(box):
    return [s.id for s in S.waiting(box.home, probe=box.probe)]


def test_everything_still_waiting_is_listed_in_order(box):
    assert ids(box) == ["laws", "nvidia", "search", "updates", "autopilot", "fanvue_app",
                        "boundaries", "prices"]


def test_done_steps_disappear(tmp_path, monkeypatch):
    b = Box(tmp_path, driver=True, pictures=True, search=True, update="auto",
            laws_new=True, autopilot=True,
            profile_prices={"subscription": 9.99, "nude": 14.99, "xxx": 29.99,
                            "clip": 19.99})
    b.facts["explicit"] = True                       # Chroma is in place too
    b.facts["video"] = True                          # and Wan 2.2 for clips
    fanvue_done(b.home, monkeypatch)
    assert ids(b) == []


def test_clips_are_offered_only_after_the_explicit_pictures(tmp_path, monkeypatch):
    b = Box(tmp_path, driver=True, pictures=True, search=True, update="auto",
            laws_new=True, autopilot=True,
            profile_prices={"subscription": 9.99, "nude": 14.99, "xxx": 29.99})
    fanvue_done(b.home, monkeypatch)
    assert "explicit" in ids(b) and "video" not in ids(b)     # Chroma first
    b.facts["explicit"] = True
    assert ids(b) == ["video"]
    assert "bau-video-setup.sh" in S._command("video", b.home)
    b.facts["video"] = True                                   # clips can be made: his price
    assert ids(b) == ["clip_price"]
    assert S.form("clip_price")["fields"][0]["value"] == 14.99         # Fanvue's advice
    out = S.run("clip_price", b.home, values={"clip": "24.99"})
    assert out["done"] and ids(b) == []
    prices = yaml.safe_load((b.home / "creators" / "aria.yaml").read_text())["prices"]
    assert prices == {"subscription": 9.99, "nude": 14.99, "xxx": 29.99, "clip": 24.99}


def test_pictures_wait_for_nvidias_driver_and_need_a_card(tmp_path):
    assert "pictures" not in ids(Box(tmp_path / "a", driver=False))
    assert "pictures" in ids(Box(tmp_path / "b", driver=True))
    no_card = Box(tmp_path / "c", nvidia=False)
    assert "nvidia" not in ids(no_card) and "pictures" not in ids(no_card)


def test_accept_opens_a_terminal_for_password_steps(box):
    out = S.run("nvidia", box.home, probe=box.probe, terminal=box.terminal)
    assert out["started"] and box.opened
    title, cmd = box.opened[0]
    assert "sudo bau-gpu-setup" in cmd
    out = S.run("search", box.home, probe=box.probe, terminal=box.terminal)
    assert "sudo bash" in box.opened[-1][1] and "bau-search-setup.sh" in box.opened[-1][1]


def test_without_a_screen_the_card_says_where_to_type_it(box, monkeypatch):
    """Jarvis for good is a service with no screen, and the laptop's tunnel key has no shell:
    with nobody signed in at the computer's own screen, the card gives the exact command."""
    monkeypatch.delenv("DISPLAY", raising=False)
    monkeypatch.setattr(S, "_screen", lambda: None)
    out = S.run("nvidia", box.home, probe=box.probe)
    cmd = S._command("nvidia", box.home)
    assert out["error"].endswith(f"type this in a terminal on it: {cmd}")
    assert "sudo bau-gpu-setup" in cmd


class Sessions:
    """Plays loginctl: list-sessions, then show-session per id."""

    def __init__(self, **sessions):
        self.sessions, self.calls = sessions, []

    def __call__(self, cmd, **kw):
        import subprocess
        self.calls.append(cmd)
        if cmd[1] == "list-sessions":
            out = "".join(f"{sid} 1000 x seat0 1 user - no -\n" for sid in self.sessions)
        else:
            out = "".join(f"{k}={v}\n" for k, v in self.sessions[cmd[2]].items())
        return subprocess.CompletedProcess(cmd, 0, out, "")


def test_a_service_opens_the_window_on_the_owners_own_screen(monkeypatch):
    # The owner's laptop, 2026-12-03: Jarvis runs as a service (no DISPLAY) while he is
    # signed in at its screen as the same account; every password card said "no screen".
    import getpass
    monkeypatch.delenv("DISPLAY", raising=False)
    me = getpass.getuser()
    own = {"Name": me, "Type": "x11", "Active": "yes", "Remote": "no", "Display": ":0"}
    assert S._screen(Sessions(**{"2": own}))["DISPLAY"] == ":0"


@pytest.mark.parametrize("change", [{"Name": "someone-else"}, {"Remote": "yes"},
                                    {"Active": "no"}, {"Type": "tty"}, {"Display": ""}])
def test_never_another_users_remote_or_idle_screen(monkeypatch, change):
    import getpass
    monkeypatch.delenv("DISPLAY", raising=False)
    own = {"Name": getpass.getuser(), "Type": "x11", "Active": "yes", "Remote": "no",
           "Display": ":0"}
    assert S._screen(Sessions(**{"2": {**own, **change}})) is None


def test_a_screen_of_its_own_is_used_as_it_is(monkeypatch):
    monkeypatch.setenv("DISPLAY", ":1")
    assert S._screen(Sessions()) == {}


def test_the_shipped_setup_scripts_are_the_installers_own():
    root = Path(__file__).resolve().parents[1]
    for name in ("bau-pictures-setup.sh", "bau-search-setup.sh", "bau-video-setup.sh",
                 "bau-pictures-cpu-setup.sh"):
        assert (root / "src/bau/data/setup" / name).read_text() == \
            (root / "installer" / name).read_text()
        assert S.script(name).exists()


def test_prices_are_set_on_the_card_only_by_the_owners_accept(box):
    fields = S.form("prices")["fields"]
    assert [f["name"] for f in fields] == ["subscription", "nude", "xxx", "clip"]
    assert all("options" not in f for f in fields)            # typed boxes, filled in, changeable
    out = S.run("prices", box.home, values={"subscription": "9.99", "nude": "14.99",
                                            "xxx": "29.99", "clip": "19.99"})
    assert out["done"] and not box.opened                        # no terminal needed
    prof = yaml.safe_load((box.home / "creators" / "aria.yaml").read_text())
    assert prof["prices"] == {"subscription": 9.99, "nude": 14.99, "xxx": 29.99, "clip": 19.99}
    assert "prices" not in ids(box)


def test_prices_outside_fanvues_limits_or_missing_are_refused(box):
    assert "error" in S.run("prices", box.home, values={"subscription": "1", "nude": "5",
                                                        "xxx": "5"})
    assert "error" in S.run("prices", box.home, values={"subscription": "9.99"})
    assert "prices" in ids(box)


def test_explicit_limits_are_the_owners_words_and_never_about_minors(box):
    assert S.form("boundaries")["fields"][0]["type"] == "text"
    assert "error" in S.run("boundaries", box.home, values={"limits": "  \n "})
    assert "error" in S.run("boundaries", box.home,
                            values={"limits": "nothing with a teen"})
    out = S.run("boundaries", box.home, values={"limits": "no real people\nno violence\n"})
    assert out["done"]
    prof = yaml.safe_load((box.home / "creators" / "aria.yaml").read_text())
    assert prof["explicit_boundaries"] == ["no real people", "no violence"]
    assert "boundaries" not in ids(box)


def test_api_keys_switch_on_with_accept_and_the_owner_as_reviewer(box, monkeypatch):
    reg = box.home / "registry" / "capabilities.yaml"
    reg.parent.mkdir()
    rec = {"model_id": "glm", "name": "GLM", "version": "1", "provider": "zai",
           "source": "z.ai", "license": "terms", "commercial_use": True,
           "deployment": "hosted", "trust_level": "OFFICIAL", "privacy": "hosted",
           "api_key_env": "ZAI_KEY", "status": "REGISTERED"}
    bad = dict(rec, model_id="odd", trust_level="UNKNOWN", api_key_env="ZAI_KEY")
    reg.write_text(yaml.safe_dump({"model": {"glm": rec, "odd": bad}}))
    monkeypatch.setenv("ZAI_KEY", "x")
    assert "api_keys" in ids(box)
    with pytest.raises(PermissionError):
        S.run("api_keys", box.home, owner="process:bau")
    out = S.run("api_keys", box.home, owner="human:owner")
    assert out["switched_on"] == ["glm"] and not box.opened
    assert "api_keys" not in ids(box)        # "odd" fails the registry's checks: no card
    saved = yaml.safe_load(reg.read_text())["model"]["glm"]
    assert saved["status"] == "APPROVED" and saved["reviewed_by"] == "human:owner"
    assert yaml.safe_load(reg.read_text())["model"]["odd"]["status"] == "REGISTERED"


def test_laws_refresh_runs_here_and_keeps_the_old_copy(box):
    (box.home / "regulations" / "old.yaml").write_text("[]\n")
    out = S.run("laws", box.home, probe=box.probe, terminal=box.terminal)
    assert out["done"] and not box.opened
    assert (box.home / "regulations" / "creator.yaml").exists()
    assert not (box.home / "regulations" / "old.yaml").exists()
    kept = list(box.home.glob("regulations.before-*"))
    assert kept and (kept[0] / "old.yaml").exists()


def test_no_screen_means_the_exact_command_instead(box):
    out = S.run("updates", box.home, probe=box.probe, terminal=lambda t, c: False)
    assert "sudo bau update auto" in out["error"]


def test_unknown_step_is_refused(box):
    with pytest.raises(ValueError):
        S.run("rm -rf", box.home, probe=box.probe, terminal=box.terminal)


# ------------------------------------------------------------------ in Jarvis
def test_jarvis_pops_every_waiting_step_up_once_and_accept_runs_it(tmp_path, monkeypatch):
    from bau.assistant import Assistant
    b = Box(tmp_path)
    monkeypatch.setattr(S, "_probe", b.probe)
    monkeypatch.setattr(S, "_terminal", b.terminal)
    j = Assistant(b.home)
    first = [p for p in j.setup_waiting() if p["tool"] != "agent_approve"]
    assert [p["tool"] for p in first] == ["setup_step"] * 8
    assert "Accept" in first[0]["summary"] or first[0]["summary"]
    again = j.setup_waiting()                          # not stacked twice
    assert len([p for p in j.pending.values() if p.tool == "setup_step"]) == 8
    assert {p["id"] for p in again if p["tool"] != "agent_approve"} == {p["id"] for p in first}
    nvidia = next(p for p in first if "NVIDIA" in p["summary"])
    with pytest.raises(PermissionError):
        j.confirm(nvidia["id"], True, "jarvis")          # only the owner accepts
    out = j.confirm(nvidia["id"], True, "human:owner")
    assert out["done"] and "sudo bau-gpu-setup" in b.opened[-1][1]
    # its terminal is running: no second NVIDIA card on the next check (it would nag)
    assert not any("NVIDIA" in p["summary"] for p in j.setup_waiting())
    j.setup_started["nvidia"] -= 46 * 60                  # still not done much later: back
    assert any("NVIDIA" in p["summary"] for p in j.setup_waiting())
    prices = next(p for p in first if "prices" in p["summary"])
    assert prices["form"]["fields"][0]["type"] == "number"
    out = j.confirm(prices["id"], True, "human:owner", {"subscription": "abc"})
    assert out["retry"]                                  # still waiting until typed right
    out = j.confirm(prices["id"], True, "human:owner",
                    {"subscription": "9.99", "nude": "20", "xxx": "40", "clip": "25"})
    assert out["done"]


def test_the_model_cannot_stage_or_run_setup_steps(tmp_path):
    from bau.assistant import Assistant
    j = Assistant(tmp_path / "home")
    assert "setup_step" not in j.tools                   # owner-only, never in the model's list
    assert "setup_step" in j.owner_tools


def test_the_page_shows_them_when_jarvis_opens():
    text = (Path(__file__).resolve().parents[1] / "src/bau/ui/jarvis_server.py").read_text()
    assert "setup_waiting()" in text
    page = (Path(__file__).resolve().parents[1] / "src/bau/ui/jarvis.html").read_text()
    assert ('/^(setup_step|autopilot_answer|fanvue_review|fan_reply|fanvue_drop|'
            'governor_finding|clip_post|clip_batch|agent_approve|work_review|work_hold|upgrade_decide)$/'
            '.test(showing.tool) ? "Accept"') in page
    # typed boxes on cards come filled in from Fanvue's advice, and the greeting never takes
    # the keyboard from them
    assert "if (f.value !== undefined) { box.value = f.value; box.oninput(); }" in page
    assert 'el(f.type === "number" ? "input" : "textarea", "typed")' in page
    assert 'if (!$("confirm").classList.contains("show")) $("text").focus();' in page


def test_the_autopilot_setup_script_carries_the_installers_units():
    root = Path(__file__).resolve().parents[1]
    text = S.script("bau-autopilot-setup.sh").read_text()
    for unit in ("bau-autopilot.service", "bau-autopilot.timer"):
        body = (root / "installer/payload/systemd" / unit).read_text()
        assert f"/etc/systemd/system/{unit} <<'UNIT'\n{body}UNIT\n" in text
    assert "bau-autopilot.timer" in (root / "installer/payload/install.sh").read_text()


def test_not_now_keeps_a_setup_card_down_instead_of_popping_straight_back(tmp_path, monkeypatch):
    # Found by the screen audit (2026-11-08): the declined card was back seconds later.
    from bau.assistant import SETUP_SNOOZE_S, Assistant
    b = Box(tmp_path)
    monkeypatch.setattr(S, "_probe", b.probe)
    j = Assistant(b.home)
    nvidia = next(p for p in j.setup_waiting() if "NVIDIA" in p["summary"])
    j.confirm(nvidia["id"], False, "human:owner")
    assert not any("NVIDIA" in p["summary"] for p in j.setup_waiting())
    j.setup_snoozed["nvidia"] -= SETUP_SNOOZE_S + 1        # hours later, still not done: back
    assert any("NVIDIA" in p["summary"] for p in j.setup_waiting())


def test_the_cards_come_filled_in_from_fanvues_own_advice():
    # the owner, 2026-11-09: "fill them out"; Accept is still the choice
    from bau import virtual_creator as V
    from bau.fanvue import AUDIENCES, MAX_PER_DAY
    prices = {f["name"]: f for f in S.form("prices")["fields"]}
    assert {k: f["value"] for k, f in prices.items()} == {
        "subscription": 9.99, "nude": 10.99, "xxx": 14.99, "clip": 14.99}
    assert not V.price_problems({k: f["value"] for k, f in prices.items()})  # Fanvue limits
    assert all("help.fanvue.com" in f["why"] for f in prices.values())       # the source is shown
    auto = {f["name"]: f for f in S.form("autopost")["fields"]}
    assert auto["audience"]["value"] in AUDIENCES and 1 <= auto["per_day"]["value"] <= MAX_PER_DAY
    limits = S.form("boundaries")["fields"][0]["value"].splitlines()
    assert not any(V.MINOR_REFERENCE.search(x) for x in limits)   # the save would refuse them


def test_accepting_the_filled_in_prices_and_limits_saves_them(tmp_path):
    import shutil
    home = tmp_path / "home"
    (home / "creators").mkdir(parents=True)
    shutil.copy(Path(S.__file__).parent / "data/virtual_creator_profile.example.yaml",
                home / "creators/aria.yaml")
    vals = {f["name"]: str(f["value"]) for f in S.form("prices")["fields"]}
    assert S.run("prices", home, values=vals)["done"]
    lim = {"limits": S.form("boundaries")["fields"][0]["value"]}
    assert S.run("boundaries", home, values=lim)["done"]
    text = (home / "creators/aria.yaml").read_text()
    assert "subscription: 9.99" in text and "No real person's likeness" in text


def test_installed_pictures_never_ask_to_be_downloaded_again(tmp_path):
    # The owner's desktop, 2026-11-10: after a reboot ComfyUI could not start (CUDA was not
    # ready yet), so "is it answering?" said no and the card asked to download it all again.
    from bau.setup_steps import pictures_installed
    assert not pictures_installed(tmp_path)
    unit = tmp_path / "etc/systemd/system/bau-pictures.service"
    model = tmp_path / "usr/local/comfyui/ComfyUI/models/checkpoints/sd_xl_base_1.0.safetensors"
    unit.parent.mkdir(parents=True)
    unit.write_text("[Unit]\n")
    assert not pictures_installed(tmp_path)                 # the service without its model
    model.parent.mkdir(parents=True)
    model.write_bytes(b"x")
    assert pictures_installed(tmp_path)


def test_the_picture_service_loads_cuda_before_it_starts():
    from pathlib import Path
    text = (Path(__file__).resolve().parents[1] / "installer" / "bau-pictures-setup.sh").read_text()
    assert 'PRE="ExecStartPre=+$(command -v nvidia-modprobe) -u -c=0"' in text
    assert "WorkingDirectory=${SRC}\n${PRE}\nExecStart=" in text


# ------------------------------------------------------------------ the money loop's cards
def test_without_fanvue_app_keys_a_card_says_how_and_types_them_in(box):
    assert "fanvue_app" in ids(box) and "fanvue" not in ids(box)
    S.run("fanvue_app", box.home, probe=box.probe, terminal=box.terminal)
    cmd = box.opened[-1][1]
    assert cmd == ("sudo bau keys set FANVUE_CLIENT_ID FANVUE_CLIENT_SECRET && "
                   "bau fanvue login")
    assert "127.0.0.1:3456/callback" in S.BY_ID["fanvue_app"].why


def test_once_fanvue_and_autopost_are_on_the_automaton_card_starts_it(box, monkeypatch):
    fanvue_done(box.home, monkeypatch, automaton=False)
    assert "automaton" in ids(box) and "fanvue_app" not in ids(box)
    assert all("value" not in f for f in S.form("automaton")["fields"])   # his numbers only
    out = S.run("automaton", box.home, owner="human:owner", values={"days": "5"})
    assert "fill in every box" in out["error"]
    with pytest.raises(PermissionError):
        from bau import automaton
        automaton.start(box.home, "jarvis", "subscribers", 2)
    out = S.run("automaton", box.home, owner="human:owner",
                values={"days": "30", "budget": "0", "reinvest": "50", "cap": "20",
                        "grow_at": "100"})
    assert out["done"] and "30 days" in out["said"]
    assert "automaton" not in ids(box) and "grow" not in ids(box)


# The owner, 2026-11-20: the automaton card "errors and doesn't submit". Its dollar boxes have a
# lowest value but no highest, and Accept's check read the highest: every Accept failed. The
# test above called the step directly; this one goes through Jarvis's Accept, as the page does.
def test_the_automaton_card_is_accepted_through_jarvis_as_the_page_sends_it(box, monkeypatch):
    from bau.assistant import Assistant
    fanvue_done(box.home, monkeypatch, automaton=False)
    monkeypatch.setattr(S, "_probe", box.probe)
    monkeypatch.setattr(S, "_terminal", box.terminal)
    j = Assistant(box.home)
    card = next(p for p in j.setup_waiting() if "Start the automaton" in p["summary"])
    typed = {"days": "30", "budget": "0", "reinvest": "0", "cap": "0", "grow_at": "0"}
    out = j.confirm(card["id"], True, "human:owner", {**typed, "budget": "inf"})
    assert out["retry"] and "Dollars it may spend" in out["error"]   # not a real amount
    out = j.confirm(card["id"], True, "human:owner", {**typed, "budget": "-5"})
    assert out["retry"]                                              # below its lowest
    out = j.confirm(card["id"], True, "human:owner", typed)
    assert out["done"], out
    from bau import automaton
    assert automaton.load(box.home)["die_after_days"] == 30


def test_on_the_laptop_station_only_updates_and_laws_can_wait(box, monkeypatch, tmp_path):
    # The desktop does the work: search, autopilot, pictures and Fanvue cards are its jobs.
    from bau import station
    fanvue_done(box.home, monkeypatch, automaton=False)
    assert len(ids(box)) > 2
    mark = tmp_path / "station"
    mark.write_text("on=x\n")
    monkeypatch.setattr(station, "STATION_MARK", mark)
    assert ids(box) == ["laws", "updates"]
    box.facts["update"] = "auto"
    assert ids(box) == ["laws"]



def test_a_sign_in_from_before_fan_chat_brings_the_connect_card_back(box, monkeypatch):
    # The owner, 2026-11-20: "the secret is already logged in, and the ID is already saved",
    # so the chat permissions must be one Accept on the card and Allow on Fanvue.
    import json
    fanvue_done(box.home, monkeypatch)
    assert "fanvue" not in ids(box)
    f = box.home / "secrets" / "fanvue.json"
    tok = json.loads(f.read_text())
    tok["scope"] = "openid offline_access offline read:self write:post read:insights"
    f.write_text(json.dumps(tok))
    assert "fanvue" in ids(box)
    assert "nothing to type" in S.BY_ID["fanvue"].why


def test_no_profile_gets_a_card_and_accept_puts_the_starter_in_place(tmp_path):
    """Found 2026-11-21: without a profile every Fanvue card stayed hidden, with no card."""
    b = Box(tmp_path)
    (b.home / "creators" / "aria.yaml").unlink()
    assert "creator" in ids(b) and "fanvue_app" not in ids(b)
    out = S.run("creator", b.home, probe=b.probe, terminal=b.terminal, owner="human:owner")
    assert out["done"] and (b.home / "creators" / "aria.yaml").is_file() and not b.opened
    assert "creator" not in ids(b) and "fanvue_app" in ids(b)


def test_pictures_installed_but_stopped_get_a_start_card(tmp_path):
    b = Box(tmp_path, driver=True, pictures=True)
    assert "pictures_start" not in ids(b)                    # running
    b.facts["pictures_running"] = False
    assert "pictures" not in ids(b) and "pictures_start" in ids(b)
    S.run("pictures_start", b.home, probe=b.probe, terminal=b.terminal, owner="human:owner")
    assert b.opened[-1][1] == "sudo systemctl start bau-pictures.service"
    assert "pictures_start" not in ids(Box(tmp_path / "x", driver=False, pictures=True))


def test_without_an_nvidia_card_the_processor_pictures_card_shows(tmp_path):
    # The owner's laptop (Intel graphics only, 2026-12-03): pictures on the processor instead.
    laptop = Box(tmp_path / "a", nvidia=False)
    assert "pictures_cpu" in ids(laptop) and "pictures" not in ids(laptop)
    S.run("pictures_cpu", laptop.home, probe=laptop.probe, terminal=laptop.terminal,
          owner="human:owner")
    assert laptop.opened[-1][1].startswith("sudo bash ")
    assert laptop.opened[-1][1].endswith("bau-pictures-cpu-setup.sh")
    laptop.facts["pictures_cpu"] = True                         # installed: the card goes
    assert "pictures_cpu" not in ids(laptop)
    assert "pictures_cpu" not in ids(Box(tmp_path / "b", nvidia=True, driver=True))


def test_under_16_gb_the_processor_pictures_card_is_not_offered(tmp_path):
    # The owner's 8 GB laptop froze running it (2026-12-19): never offer it there.
    laptop = Box(tmp_path / "a", nvidia=False)
    laptop.facts["small_memory"] = True
    assert "pictures_cpu" not in ids(laptop)


def test_under_the_service_the_window_is_started_by_the_owners_session(monkeypatch):
    # The owner's desktop (2026-12-06): Jarvis's service has NoNewPrivileges=yes and the
    # window he opened inherited it, so sudo in it refused to run.
    import subprocess
    monkeypatch.setattr(S, "_screen", lambda: {"DISPLAY": ":0"})
    monkeypatch.setattr(S.shutil, "which", lambda n: f"/usr/bin/{n}")
    monkeypatch.setenv("BAU_HOME", "/var/lib/bau")
    started, called = [], []

    def call(argv, **kw):
        called.append(argv)
        return subprocess.CompletedProcess(argv, 0, "", "")
    assert S._terminal("t", "sudo bau update now", start=lambda a, **k: started.append(a),
                       barred=lambda: True, call=call)
    (argv,) = called
    assert not started                                   # never our own child
    assert argv[:3] == ["/usr/bin/systemd-run", "--user", "--quiet"]
    assert "--setenv=DISPLAY=:0" in argv and "--setenv=BAU_HOME=/var/lib/bau" in argv
    assert argv[argv.index("--") + 1] == "/usr/bin/xfce4-terminal"
    failed = S._terminal("t", "x", start=lambda a, **k: None, barred=lambda: True,
                         call=lambda a, **k: subprocess.CompletedProcess(a, 1, "", "no bus"))
    assert failed is False                               # the card gives the command instead


def test_outside_the_service_the_window_opens_as_before(monkeypatch):
    monkeypatch.setattr(S, "_screen", lambda: {"DISPLAY": ":0"})
    monkeypatch.setattr(S.shutil, "which", lambda n: f"/usr/bin/{n}")
    started = []
    assert S._terminal("t", "x", start=lambda a, **k: started.append(a), barred=lambda: False,
                       call=lambda *a, **k: 1 / 0)
    assert started[0][0] == "/usr/bin/xfce4-terminal"


def test_no_new_privileges_is_read_from_the_process():
    import subprocess
    import sys
    if not S.shutil.which("setpriv"):
        pytest.skip("no setpriv here")
    code = "from bau.setup_steps import _no_new_privs as f; print(f())"
    out = subprocess.run(["setpriv", "--no-new-privs", sys.executable, "-c", code],
                         capture_output=True, text=True).stdout.strip()
    assert out == "True"
