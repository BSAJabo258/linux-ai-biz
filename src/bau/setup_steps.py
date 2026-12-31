"""Setup steps that pop up for the owner (the owner's ask, 2026-11-02: "a pop-up menu for me
to click the accept button so that it can continue").

Each step knows how to tell whether it is already done on this computer. Jarvis shows every
step still waiting as a card with Accept; nothing runs without that click. A step that needs
the owner's password opens a terminal window running the exact command, so the owner sees it
and types the password there. Everything else happens on the card itself (the owner's ask,
2026-11-03: "only the very necessary clicks"): owner-only values (prices, explicit limits)
are typed by the owner in the card's boxes, never filled in. Done steps disappear the next
time Jarvis checks.
"""

from __future__ import annotations

import datetime as dt
import os
import shlex
import shutil
import subprocess
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from importlib import resources
from pathlib import Path

from .home import shipped_data

Probe = Callable[[str], object]
ROOM_FULL = 0.85        # "/" this full, with the big folders still on it: offer to make room
Terminal = Callable[[str, str], bool]


@dataclass(frozen=True)
class Step:
    id: str
    title: str
    why: str


STEPS = (
    Step("api_keys", "Use your API keys while online",
         "Your keys are on this computer, but the models they pay for aren't switched on, so "
         "Jarvis only uses the slower local model. Online he'll answer with them first and "
         "fall back to the local model; offline he uses the local one. A terminal opens. "
         "Note: NVIDIA's free API is a trial for testing; their terms say business use "
         "needs a paid subscription."),
    Step("laws", "Bring in the current rules",
         "Your computer still reads the rules copied at install time (YouTube and kids rules, "
         "no creator rules). This swaps in the current ones and keeps the old copy."),
    Step("nvidia", "Install NVIDIA's driver",
         "The graphics card does nothing until its driver runs: pictures and fast local "
         "models need it. A terminal opens; type your password, then restart when it says."),
    Step("pictures", "Set up pictures on this computer",
         "ComfyUI and the picture model (about 10 GB download, once). A terminal opens; type "
         "your password."),
    Step("pictures_cpu", "Set up pictures on the processor",
         "This computer has no NVIDIA card, so pictures are drawn by the processor: about 6 "
         "minutes each, the picture program starting for each picture and closing after it, "
         "so the chat model keeps its memory. It builds the free program and downloads the "
         "picture model and the age check (about 9 GB, once, checked file by file). Every "
         "picture still gets the age check. A terminal opens; type your password."),
    Step("pictures_start", "Start the picture maker",
         "Pictures are set up on this computer but not running, so nothing new can be drawn "
         "or posted. This starts it (no download). A terminal opens; type your password."),
    Step("room", "Make room for Jarvis",
         "The system part of the disk is nearly full, while /home has room to spare. This "
         "moves the big folders (local models, the picture maker, the CUDA engine) into "
         "/home and links them back, so everything keeps working. Your keys and data stay "
         "where they are. A terminal opens; type your password."),
    Step("search", "Set up private web search",
         "Jarvis's own search on this computer (SearXNG). A terminal opens; type your "
         "password."),
    Step("updates", "Turn on nightly updates",
         "BAU installs its newest tested version each night and goes back by itself if one "
         "fails. A terminal opens; type your password."),
    Step("autopilot", "Let Jarvis work on his own",
         "The autopilot: every 30 minutes Jarvis scans GitHub, inspects what he finds and "
         "votes on what to add, and asks you only about money, posting and legal. A "
         "terminal opens; type your password."),
    Step("scout_test", "Test the free tools Jarvis found",
         "Jarvis found projects worth using, but they stop here until their own tests have "
         "run on this computer, in a closed box with no internet and none of your files. A "
         "terminal opens and asks you y or n for each one. A tool that passes comes back to "
         "you as a card to decide."),
    Step("creator", "Create her profile",
         "Every Fanvue step waits for your creator's profile, and there is none on this "
         "computer yet. Accept puts the starter one in place: Aria Vale, a fictional adult "
         "(25) with AI disclosure on. Change her details any time in the file it names."),
    Step("fanvue_app", "Make your Fanvue app (once)",
         "The money starts on Fanvue, and Jarvis can't reach it yet. On fanvue.com, open the "
         "Developer Area and create an app; on its Authentication tab add the redirect "
         "http://127.0.0.1:3456/callback and turn on read:self, read:media, write:media, "
         "write:creator, write:post, read:insights, read:chat, write:chat, read:fan, "
         "read:creator, read:tracking_links and write:tracking_links. Then press Accept: a "
         "terminal asks for the app's Client ID and Client Secret (not shown as you paste), "
         "then Fanvue opens: "
         "sign in and press Allow."),
    Step("fanvue", "Connect Fanvue",
         "So Jarvis can put Aria's pictures on Fanvue, count what she earns, and let her "
         "answer fans in chat. Your app's keys are already on this computer: nothing to type. "
         "Fanvue opens in the browser: press Allow (sign in first if it asks). If you were "
         "connected before fan chat, this card comes back once for the chat permissions."),
    Step("autopost", "Let Jarvis post to Fanvue on his own",
         "Your switch: every 30 minutes the autopilot posts the next queued Fanvue post, up "
         "to your number a day, to the audience you pick. Every check (age, AI label, no "
         "minors) still runs on each post, and HOLD stops it. Not now keeps your Accept on "
         "every post. Turn it off any time: bau fanvue autopost off"),
    Step("automaton", "Start the automaton: make money or die",
         "Jarvis runs the Fanvue loop by himself: draws, captions, posts and counts the money, "
         "without asking you each time. Your numbers: how many days it gets to earn something, "
         "dollars it may spend, the share of what it really earns it may spend too (and the "
         "most), and how much it must earn before it asks to post more. Every content check "
         "still runs; HOLD or bau automaton stop ends it."),
    Step("grow", "It earned money: grow it",
         "The automaton has earned what you set. More posts a day of what is working? Type "
         "the new number; Not now keeps it as it is."),
    Step("boundaries", "Write your explicit limits",
         "What the explicit (Fanvue-only) content must never show, one limit per line. A "
         "safe starting list is filled in: change it, then Accept. Until then, Jarvis plans "
         "sfw content only."),
    Step("explicit", "Set up pictures for paid levels 2 and 3",
         "Chroma, the free picture model you chose for nude and xxx unlocks (about 23 GB "
         "download, once, checked file by file). It joins the picture maker on this computer; "
         "every picture still gets the age check and waits for your Accept. A terminal "
         "opens; type your password."),
    Step("video", "Set up short clips for paid levels 2 and 3",
         "Wan 2.2, a free video model, turns her approved pictures into short clips of her "
         "alone (about 18 GB download, once, checked file by file). Every frame gets the age "
         "check. A terminal opens; type your password."),
    Step("clip_price", "Set your clip price",
         "What a fan pays to unlock one of her clips. Filled in from Fanvue's own advice "
         "(source under the box). Change it, then Accept; no clip posts before that."),
    Step("prices", "Set your Fanvue prices",
         "Filled in from Fanvue's own advice (source under each box). Change any price, "
         "then Accept; nothing is set before that."),
)
BY_ID = {s.id: s for s in STEPS}


def script(name: str) -> Path:
    return Path(str(resources.files("bau") / "data" / "setup" / name))


def _answers(url: str) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=3) as r:
            return r.status == 200
    except OSError:
        return False


def pictures_installed(root: Path = Path("/")) -> bool:
    """Installed counts, not running: the owner's desktop, 2026-11-10, rebooted, ComfyUI could
    not start before CUDA was ready, and the card kept asking to download it all again."""
    return ((root / "etc/systemd/system/bau-pictures.service").is_file() and
            (root / "usr/local/comfyui/ComfyUI/models/checkpoints/sd_xl_base_1.0.safetensors")
            .is_file())


CPU_PICTURES_MIN_RAM = 15 * 1024**3   # a "16 GB" laptop reports a little under 16 GiB


def _probe(what: str) -> object:
    """Facts about this computer, read-only."""
    if what == "nvidia":
        from .machine import _nvidia_present
        return _nvidia_present(Path("/"))
    if what == "driver":
        return shutil.which("nvidia-smi") is not None and subprocess.run(
            ["nvidia-smi"], capture_output=True, check=False).returncode == 0
    if what == "pictures":
        return _answers("http://127.0.0.1:8188/system_stats") or pictures_installed()
    if what == "pictures_running":
        return _answers("http://127.0.0.1:8188/system_stats")
    if what == "pictures_installed":
        return pictures_installed()
    if what == "small_memory":
        from .machine import _memory
        total = _memory(Path("/"))["total"]
        return total is not None and total < CPU_PICTURES_MIN_RAM
    if what == "pictures_cpu":
        from .media import sdcpp
        return sdcpp.ready()
    if what == "search":
        return _answers("http://127.0.0.1:8888/")
    if what == "autopilot":
        return subprocess.run(["systemctl", "is-enabled", "--quiet", "bau-autopilot.timer"],
                              capture_output=True, check=False).returncode == 0
    if what == "room":   # True when "/" is nearly full and /home is a separate, bigger part
        import os
        try:
            root, home = os.stat("/"), os.stat("/home")
        except OSError:
            return False
        if root.st_dev == home.st_dev:
            return False
        used = shutil.disk_usage("/")
        big = [d for d in ("/var/lib/bau/models", "/usr/local/comfyui", "/opt/llama.cpp-cuda")
               if os.path.isdir(d) and not os.path.ismount(d)]
        return used.used / used.total > ROOM_FULL and bool(big)
    if what == "explicit":
        from .media import comfy
        return comfy.chroma_ready()
    if what == "video":
        from .media import comfy
        return comfy.wan_ready()
    if what == "update":
        from . import update
        return update.mode() or "off"
    raise ValueError(what)


def _screen(run: Callable[..., object] = subprocess.run) -> dict[str, str] | None:
    """Where a window can open. Jarvis as a service has no DISPLAY of its own (the owner's
    laptop, 2026-12-03: every password card said "no screen", again and again), but the
    owner may be signed in at this computer's own screen as the same account. Only that: an
    active, local (not remote) X11 session of this very user, read from loginctl."""
    if os.environ.get("DISPLAY"):
        return {}
    import getpass
    me = getpass.getuser()
    try:
        out = run(["loginctl", "list-sessions", "--no-legend"], capture_output=True,
                  text=True, timeout=10).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    for line in out.splitlines():
        sid = line.split()[0] if line.split() else ""
        try:
            got = run(["loginctl", "show-session", sid, "-p", "Name", "-p", "Type", "-p",
                       "Active", "-p", "Remote", "-p", "Display"], capture_output=True,
                      text=True, timeout=10).stdout
        except (OSError, subprocess.SubprocessError):
            continue
        f = dict(x.split("=", 1) for x in got.splitlines() if "=" in x)
        if (f.get("Name") == me and f.get("Type") == "x11" and f.get("Active") == "yes"
                and f.get("Remote") == "no" and f.get("Display", "").startswith(":")):
            env = {"DISPLAY": f["Display"]}
            auth = Path.home() / ".Xauthority"
            if auth.is_file():
                env["XAUTHORITY"] = str(auth)
            return env
    return None


def _no_new_privs() -> bool:
    """Is this process barred from gaining privileges (systemd's NoNewPrivileges=)?"""
    try:
        return any(line.split()[1:] == ["1"] for line in
                   Path("/proc/self/status").read_text().splitlines()
                   if line.startswith("NoNewPrivs:"))
    except OSError:
        return False


def _terminal(title: str, command: str, start: Callable[..., object] = subprocess.Popen,
              barred: Callable[[], bool] = _no_new_privs,
              call: Callable[..., object] = subprocess.run) -> bool:
    """A terminal window on the owner's screen running the command; False without one.

    Jarvis as a service runs with NoNewPrivileges=yes, and a window he starts inherits it:
    sudo in it refused to run (the owner's desktop, 2026-12-06: "The 'no new privileges' flag
    is set, which prevents sudo from running as root"). So there the owner's own user
    manager starts the window (systemd-run --user), as if he had opened it himself."""
    term = shutil.which("xfce4-terminal")
    screen = _screen()
    if not term or screen is None:
        return False
    wrapped = (f"{command}; echo; read -r -p 'Done. Press Enter to close this window. ' _")
    argv = [term, "--title", title, "-x", "bash", "-c", wrapped]
    env = {**os.environ, **screen}
    if barred():
        run = shutil.which("systemd-run")
        if not run:
            return False                  # sudo cannot work in our own child: say the command
        env.setdefault("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
        keep = {k: v for k, v in env.items()
                if k in ("DISPLAY", "XAUTHORITY", "PATH") or k.startswith("BAU_")}
        try:                              # returns once the window's unit has started
            r = call([run, "--user", "--quiet", "--collect",
                      *[f"--setenv={k}={v}" for k, v in sorted(keep.items())], "--", *argv],
                     env=env, capture_output=True, text=True, timeout=30,
                     stdin=subprocess.DEVNULL)
        except (OSError, subprocess.SubprocessError):
            return False
        return getattr(r, "returncode", 1) == 0
    start(argv, start_new_session=True, stdout=subprocess.DEVNULL,
          stderr=subprocess.DEVNULL, env=env)
    return True


def _profile(home: Path) -> Path | None:
    found = sorted((home / "creators").glob("*.yaml")) if (home / "creators").is_dir() else []
    return found[0] if found else None


def _done(step: str, home: Path, probe: Probe) -> bool | None:
    """True done, False waiting, None not for this computer."""
    from . import station
    if step not in ("updates", "laws") and station.is_station():
        return None                       # the laptop station: the desktop does the work
    if step == "api_keys":
        return None if not _unused_keys(home) else False
    if step == "laws":                    # an empty or missing copy reads the shipped rules
        regs = home / "regulations"
        if not regs.is_dir() or not any(regs.glob("*.yaml")):
            return True
        return (regs / "creator.yaml").exists()
    if step == "nvidia":
        return None if not probe("nvidia") else bool(probe("driver"))
    if step == "pictures":
        return None if not (probe("nvidia") and probe("driver")) else bool(probe("pictures"))
    if step == "pictures_cpu":            # no NVIDIA card: the processor engine (sdcpp.py)
        # Not offered under 16 GB: on the owner's 8 GB laptop its build and model conversion
        # froze the computer (7 tries left in /var/tmp, 2026-12-19); pictures go to the
        # rented graphics card instead (picstation, docs/PICTURES.md).
        if probe("nvidia") or probe("pictures") or probe("small_memory"):
            return None
        return bool(probe("pictures_cpu"))
    if step == "pictures_start":          # installed, but not answering (money.py's link)
        if not (probe("nvidia") and probe("driver")) or not probe("pictures_installed"):
            return None
        return bool(probe("pictures_running"))
    if step == "creator":                 # without it every Fanvue card stays hidden
        return _profile(home) is not None
    if step == "room":                    # shown only while "/" is nearly full
        return None if not probe("room") else False
    if step == "search":
        return bool(probe("search"))
    if step == "updates":
        return probe("update") == "auto"
    if step == "autopilot":
        return bool(probe("autopilot"))
    if step == "scout_test":              # shown only while a tested-nothing project waits
        from .scout.trial import waiting as untested
        return False if untested(home) else None
    if step == "fanvue_app":              # the money loop's first link (found 2026-11-10)
        from . import fanvue
        if _profile(home) is None:
            return None
        try:
            fanvue.app_credentials()
        except fanvue.FanvueError:
            return False
        return None                       # keys are here: the Connect Fanvue card takes over
    if step in ("automaton", "grow"):     # after Fanvue is connected and autopost is chosen
        from . import automaton, fanvue
        if (fanvue.TokenStore(home).store.state() != "present"
                or not (fanvue.autopost_choice(home) or {}).get("on")):
            return None
        if step == "automaton":
            return bool(automaton.load(home).get("started_at"))
        return None if not automaton.status(home).get("grow_ready") else False
    if step == "fanvue":                  # only once the app's keys are on this computer
        from . import fanvue
        try:
            fanvue.app_credentials()
        except fanvue.FanvueError:
            return None
        if fanvue.TokenStore(home).store.state() != "present":
            return False
        # A sign-in from before fan chat lacks its permissions: the card asks once more
        # (the owner, 2026-11-20: the keys are saved, so it must be one Accept and Allow).
        granted = set(str((fanvue.TokenStore(home).load() or {}).get("scope", "")).split())
        return all(x in granted for x in fanvue.CHAT_SCOPES)
    if step == "autopost":                # once Fanvue is connected, until he chooses
        from . import fanvue
        if fanvue.TokenStore(home).store.state() != "present":
            return None
        return fanvue.autopost_choice(home) is not None
    if step == "explicit":                # after pictures and the owner's explicit limits
        import yaml
        prof = _profile(home)
        limits = prof and (yaml.safe_load(prof.read_text()) or {}).get("explicit_boundaries")
        if not limits or _done("pictures", home, probe) is not True:
            return None
        return bool(probe("explicit"))
    if step == "video":                   # after the explicit pictures
        if _done("explicit", home, probe) is not True:
            return None
        return bool(probe("video"))
    if step == "clip_price":              # once clips can be made, until he sets it
        import yaml
        prof = _profile(home)
        prices = prof and (yaml.safe_load(prof.read_text()) or {}).get("prices")
        if not prices or _done("video", home, probe) is not True:
            return None
        return "clip" in prices
    if step in ("boundaries", "prices"):
        import yaml
        prof = _profile(home)
        if prof is None:
            return None
        key = "explicit_boundaries" if step == "boundaries" else "prices"
        return bool((yaml.safe_load(prof.read_text()) or {}).get(key))
    raise ValueError(step)


def _unused_keys(home: Path) -> list[str]:
    """Hosted models whose API key is on this computer but which are not approved yet."""
    import os

    from . import localonly
    from .registry import CapabilityRegistry, validate
    if localonly.mode(home) == "local-only":
        return []
    p = home / "registry" / "capabilities.yaml"
    if not p.exists():
        return []
    out = []
    for mid, rec in sorted(CapabilityRegistry(p).data.get("model", {}).items()):
        key = rec.get("api_key_env")
        if (key and os.environ.get(key) and rec.get("deployment") != "local"
                and rec.get("lane") != "content_only"
                and rec.get("status") not in ("APPROVED", "ACTIVE")
                # one the registry's own checks would refuse never gets a card
                and not validate("model", dict(rec, status="APPROVED"))):
            out.append(mid)
    return out


def waiting(home: Path, probe: Probe | None = None) -> list[Step]:
    probe = probe or _probe
    return [s for s in STEPS if _done(s.id, home, probe) is False]


def _command(step: str, home: Path) -> str:
    q = shlex.quote
    if step == "fanvue":
        return "bau fanvue login"
    if step == "fanvue_app":
        return "sudo bau keys set FANVUE_CLIENT_ID FANVUE_CLIENT_SECRET && bau fanvue login"
    if step == "nvidia":
        return "sudo bau-gpu-setup"
    if step == "pictures":
        return f"sudo bash {q(str(script('bau-pictures-setup.sh')))}"
    if step == "pictures_cpu":
        return f"sudo bash {q(str(script('bau-pictures-cpu-setup.sh')))}"
    if step == "pictures_start":
        return "sudo systemctl start bau-pictures.service"
    if step == "room":
        return f"sudo bash {q(str(script('bau-make-room.sh')))}"
    if step == "explicit":
        return f"sudo bash {q(str(script('bau-explicit-setup.sh')))}"
    if step == "video":
        return f"sudo bash {q(str(script('bau-video-setup.sh')))}"
    if step == "search":
        return f"sudo bash {q(str(script('bau-search-setup.sh')))}"
    if step == "scout_test":
        return "bau scout test"
    if step == "updates":
        return "sudo bau update auto"
    if step == "autopilot":
        return f"sudo bash {q(str(script('bau-autopilot-setup.sh')))}"
    raise ValueError(step)


# The owner's business choices; every other setup step is technical (docs/IPHONE.md).
CHOICES = frozenset({"autopost", "automaton", "grow", "prices", "clip_price", "boundaries",
                     "creator"})


def technical(tool: str, args: dict[str, object], home: Path) -> dict[str, object]:
    """Does this card belong in the Tech app, and which command does it stand for? Setup that
    needs a terminal, a sign-in at the computer or a repair; never a business decision."""
    if tool == "governor_finding":
        return {"tech": True, "command": None}
    step = str(args.get("step", ""))
    if tool != "setup_step" or step in CHOICES:
        return {"tech": False, "command": None}
    try:
        return {"tech": True, "command": _command(step, home)}
    except ValueError:                    # done by the card itself: laws, api_keys
        return {"tech": True, "command": None}


def _refresh_laws(home: Path) -> None:
    """The shipped rules replace the install-time copy; the old copy is kept beside it."""
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    for sub in ("regulations", "policies"):
        cur, src = home / sub, shipped_data() / sub
        if cur.exists():
            cur.rename(home / f"{sub}.before-{stamp}")
        shutil.copytree(src, cur)


# Filled-in boxes (the owner's choice, 2026-11-09: "fill them out"). Every value comes from
# Fanvue's own help pages, read 2026-11-09, and the source shows under the box. Nothing is
# set until the owner presses Accept, and every box can be changed first.
#   https://help.fanvue.com/en/articles/16233102-subscription-pricing-retention-guide
#     "$9.99-$15 performing best across the platform on average"; "If you're new, start on
#     the lower end and lean on PPV"; "Post daily, or at minimum every other day"
#   https://help.fanvue.com/en/articles/16237634-ppv-media-a-creator-s-strategy-guide
#     "$10-15 is a sensible floor for your cheapest PPV item"; "end it in .99"
SUB_GUIDE = "https://help.fanvue.com/en/articles/16233102-subscription-pricing-retention-guide"
PPV_GUIDE = "https://help.fanvue.com/en/articles/16237634-ppv-media-a-creator-s-strategy-guide"
SUGGESTED = {
    "subscription": (9.99, "Fanvue: $9.99 to $15 does best; new creators start at the "
                           "lower end. " + SUB_GUIDE),
    "nude": (10.99, "Fanvue: $10 to $15 is a sensible floor for the cheapest PPV, "
                    "ending in .99. " + PPV_GUIDE),
    "xxx": (14.99, "Fanvue: price by what's inside; the most explicit level gets the top "
                   "of the $10 to $15 floor. " + PPV_GUIDE),
    "clip": (14.99, "Fanvue: $10 to $15 is a sensible floor for the cheapest PPV, ending in "
                    ".99; Fanvue gives no separate advice for video. " + PPV_GUIDE),
    "per_day": (1, "Fanvue: post daily, or at least every other day. " + SUB_GUIDE),
    "audience": ("subscribers", "Keeps subscriber posts behind the subscription. Fanvue "
                                "gives no advice on this one: change it if you want free "
                                "followers to see them."),
    "limits": ("Adults only, consenting, fictional persona\n"
               "No real person's likeness\nNo non-consent or coercion\n"
               "No violence, blood or injury\nNo incest or family role-play\nNo animals\n"
               "No drugs or alcohol in sexual content",
               "A safe starting list in plain words. Add or remove lines; minors are "
               "always refused whatever this says."),
}


def _fill(field: dict[str, object]) -> dict[str, object]:
    value, why = SUGGESTED[str(field["name"])]
    return {**field, "value": value, "why": why}


def form(step: str) -> dict[str, object] | None:
    """The boxes on the card, filled in with SUGGESTED; the owner's Accept is the choice."""
    if step == "prices":
        from .virtual_creator import PRICE_LIMITS
        names = {"subscription": "Monthly subscription", "nude": "Level 2 (nude) unlock",
                 "xxx": "Level 3 (xxx) unlock", "clip": "Clip unlock"}
        return {"fields": [_fill({"name": k, "type": "number", "min": lo, "max": hi,
                                  "label": f"{names[k]} in dollars (${lo:.2f} to ${hi:.2f})"})
                           for k, (lo, hi) in PRICE_LIMITS.items()]}
    if step == "clip_price":
        from .virtual_creator import PRICE_LIMITS
        lo, hi = PRICE_LIMITS["clip"]
        return {"fields": [_fill({"name": "clip", "type": "number", "min": lo, "max": hi,
                                  "label": f"Clip unlock in dollars (${lo:.2f} to ${hi:.2f})"})]}
    if step == "autopost":
        from .fanvue import AUDIENCES, MAX_PER_DAY
        return {"fields": [
            _fill({"name": "audience", "label": "Who sees the posts?",
                   "options": [[k, v] for k, v in AUDIENCES.items()]}),
            _fill({"name": "per_day", "type": "number", "min": 1, "max": MAX_PER_DAY,
                   "label": f"Posts a day (1 to {MAX_PER_DAY})"})]}
    if step == "automaton":               # the owner's own numbers: no suggestions
        return {"fields": [
            {"name": "days", "type": "number", "min": 1, "max": 365,
             "label": "Days it gets to earn something, or it dies"},
            {"name": "budget", "type": "number", "min": 0,
             "label": "Dollars it may spend from its start (0: free tools only)"},
            {"name": "reinvest", "type": "number", "min": 0, "max": 100,
             "label": "Percent of what it really earns it may spend too"},
            {"name": "cap", "type": "number", "min": 0,
             "label": "Most dollars of its earnings it may spend"},
            {"name": "grow_at", "type": "number", "min": 0,
             "label": "Dollars earned before it asks to post more (0: never)"}]}
    if step == "grow":
        from .fanvue import MAX_PER_DAY
        return {"fields": [{"name": "per_day", "type": "number", "min": 1,
                            "max": MAX_PER_DAY, "label": f"Posts a day (up to {MAX_PER_DAY})"}]}
    if step == "boundaries":
        return {"fields": [_fill({"name": "limits", "type": "text",
                                  "label": "Your explicit limits, one per line"})]}
    return None


def approve_keys(home: Path, owner: str) -> tuple[list[str], dict[str, str]]:
    """The owner's Accept switches on the hosted models whose keys are here (what
    `bau set-status model ID APPROVED` does, with the owner as the reviewer)."""
    import yaml

    from .registry import CapabilityRegistry, validate
    if not owner.startswith("human:"):
        raise PermissionError("only the owner switches models on")
    reg = CapabilityRegistry(home / "registry" / "capabilities.yaml")
    done, refused = [], {}
    for mid in _unused_keys(home):
        new = dict(reg.data["model"][mid], status="APPROVED", reviewed_by=owner,
                   reviewed_at=dt.datetime.now(dt.UTC).isoformat())
        if errs := validate("model", new):
            refused[mid] = "; ".join(errs)
        else:
            reg.data["model"][mid] = new
            done.append(mid)
    reg.path.write_text(yaml.safe_dump(reg.data, sort_keys=True))
    return done, refused


def connect_in_jarvis(platform: str, home: Path, owner: str,
                      login: Callable[[Callable[[str], None]], object] | None = None,
                      wait: float = 15) -> dict[str, object]:
    """Connect a platform from Jarvis's own card with the SAME sign-in code the terminal runs
    (``bau fanvue login``), saving into the same shared store (credentials.py). Found
    2026-11-18: under the desktop's always-on Jarvis there is no screen for a terminal, so the
    card could only say "do it at the desktop". The sign-in waits in the background for
    Fanvue's answer; the page opens Fanvue's link. The answer comes back to this computer's
    127.0.0.1, so it is done in the desktop's own browser."""
    import queue
    import threading

    from .audit import AuditLog
    pre: dict[str, object] | None = None
    if login is None:
        if platform != "fanvue":
            raise ValueError(f"no in-Jarvis sign-in for {platform!r} yet")
        from . import fanvue
        try:
            client = fanvue.FanvueClient(home)
            fanvue.app_credentials()              # the app's keys first, with their fix
        except fanvue.FanvueError as e:
            return {"error": str(e)}

        from . import integrations as ig
        pre = ig.preflight("fanvue", home)        # before the browser: the 2026-11 failure
        rec = ig.Recorder("fanvue", home, via="jarvis")
        rec.stage("preflight", pre["ready"], checks=pre["checks"], next=pre["next"])
        if not pre["ready"]:
            return {"error": f"Not opening Fanvue yet. Do this first: {pre['next']}. "
                             "Details: bau connect doctor fanvue"}

        def login(open_browser: Callable[[str], None]) -> object:
            tok = fanvue.login(client, port=pre["port"], open_browser=open_browser,
                               rec=rec)
            try:                                  # consent is not proof: ask Fanvue
                me = client.me()
            except (fanvue.FanvueError, OSError) as e:
                ig.record_api_check("fanvue", home, False, error=str(e),
                                    http_status=ig.http_status_of(e), rec=rec)
                raise
            # the procedure first: once API_VERIFIED shows, what worked is already saved
            ig.save_known_good("fanvue", home, pre["redirect"], pre["port"],
                               tok.get("scope", ""), me.get("handle"), "jarvis")
            ig.record_api_check("fanvue", home, True, account=me.get("handle"), rec=rec)
            return tok
    port = pre["port"] if pre else {"fanvue": 3456, "tiktok": 3455}.get(platform, 0)
    links: queue.Queue[object] = queue.Queue()
    audit = AuditLog(home / "audit" / "chain.jsonl")

    def run_login() -> None:
        try:
            login(links.put)
            audit.append(f"{platform}.connected", owner, {"via": "jarvis card"})
        except Exception as e:  # noqa: BLE001 - said on the card or in the audit, never lost
            links.put(e)
            audit.append(f"{platform}.connect_failed", owner, {"why": str(e)[:300]})
    threading.Thread(target=run_login, daemon=True, name=f"connect-{platform}").start()
    try:
        got = links.get(timeout=wait)
    except queue.Empty:
        return {"error": f"{platform} did not give a sign-in link in time; try again"}
    if isinstance(got, Exception):
        return {"error": str(got)}
    return {"started": True, "open": got, "listener": f"http://127.0.0.1:{port}/",
            "said": (f"{platform.capitalize()} opened in a new tab: sign in and press Allow. "
                     "Do it in this computer's own browser - the answer comes back here. "
                     f"Check with: bau {platform} status")}


def run(step: str, home: Path, probe: Probe | None = None,
        terminal: Terminal | None = None, owner: str = "",
        values: dict[str, object] | None = None) -> dict[str, object]:
    """Only after the owner pressed Accept; `values` are what the owner typed on the card."""
    if step not in BY_ID:
        raise ValueError(f"no setup step {step!r}")
    if step == "laws":
        _refresh_laws(home)
        return {"done": True, "said": "The current rules are in; the old copy is kept."}
    if step == "api_keys":
        on, refused = approve_keys(home, owner)
        said = ("Switched on: " + ", ".join(on) + ". ") if on else ""
        said += "".join(f"Not switched on, {m}: {why}. " for m, why in refused.items())
        return {"done": bool(on), "switched_on": on, "refused": refused,
                "said": said.strip() or "Nothing to switch on."}
    if step == "autopost":
        from . import fanvue
        v = values or {}
        try:
            rec = fanvue.set_autopost(home, True, owner, str(v.get("audience", "")),
                                      int(float(v.get("per_day", 0))))
        except (ValueError, TypeError) as e:
            return {"error": str(e)}
        return {"done": True, "said": f"Autopost on: up to {rec['per_day']} a day to "
                                      f"{fanvue.AUDIENCES[rec['audience']].lower()}."}
    if step in ("automaton", "grow"):
        from . import automaton, fanvue
        v = values or {}
        try:
            if step == "grow":
                s = automaton.grow(home, owner, int(float(v.get("per_day", 0))))
                return {"done": True, "said": f"Growing: {s['per_day']} posts a day now."}
            choice = fanvue.autopost_choice(home) or {}
            s = automaton.start(home, owner, str(choice.get("audience", "")),
                                int(choice.get("per_day", 0)), float(v["budget"]),
                                int(float(v["days"])), reinvest_pct=float(v["reinvest"]),
                                reinvest_cap_usd=float(v["cap"]),
                                grow_at_usd=float(v["grow_at"]))
        except (KeyError, ValueError, TypeError, PermissionError) as e:
            return {"error": f"fill in every box: {e}" if isinstance(e, KeyError) else str(e)}
        return {"done": True, "said": f"The automaton is running: {s['die_after_days']} days "
                                      "to earn something. Tier: " + s["tier"] + "."}
    if step in ("prices", "boundaries", "clip_price"):
        from . import virtual_creator as V
        prof, values = _profile(home), values or {}
        if prof is None:
            return {"error": "no creator profile yet"}
        try:
            if step == "prices":
                V.set_prices(prof, {k: float(values[k]) for k in V.PRICE_LIMITS})
            elif step == "clip_price":         # his other prices stay as he set them
                import yaml
                have = (yaml.safe_load(prof.read_text()) or {}).get("prices") or {}
                V.set_prices(prof, {**have, "clip": float(values["clip"])})
            else:
                V.set_explicit_boundaries(prof, str(values.get("limits", "")).splitlines())
        except (KeyError, ValueError, TypeError, V.CreatorError) as e:
            return {"error": str(e)}
        return {"done": True, "said": "Saved in your creator profile."}
    if step == "creator":                 # what `bau creator init` does, from the card
        starter = shipped_data() / "virtual_creator_profile.example.yaml"
        import yaml
        dst = home / "creators" / (yaml.safe_load(starter.read_text())["id"] + ".yaml")
        if _profile(home) is not None or dst.exists():
            return {"done": True, "said": "Her profile is already here."}
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(starter, dst)
        return {"done": True, "said": f"Her profile is in place: {dst}. The Fanvue steps "
                                      "come next."}
    if step == "fanvue":                  # the terminal's own sign-in, run from the card
        return connect_in_jarvis("fanvue", home, owner)
    cmd = _command(step, home)
    if not (terminal or _terminal)(f"BAU setup: {BY_ID[step].title}", cmd):
        return {"error": ("No screen here to open a terminal on (nobody is signed in at this "
                          "computer's own screen). Sign in there, or type this in a terminal "
                          f"on it: {cmd}")}
    return {"started": True, "said": "A terminal window opened on this computer's screen. "
                                     "Follow it there; this card goes away once the step is "
                                     "done."}
