"""BAUBSA App Studio: custom iPhone apps as a service (`bau apps`, the owner's brief
2026-12-23: "Tell BAUBSA what you need your iPhone to do. We'll help turn your idea into an
application.").

  intake     a customer's idea becomes a project with the discovery answers (who uses it,
             the problem, what it must do) and the 15-step workflow from the brief;
  features   the project's modules from ``data/app_modules.yaml`` (what ios/Studio already
             has, and the Apple rules each one brings);
  estimate   hours as a low-high range: discovery, each module, testing (a share of the
             build) and release. Money only from the owner's own hourly rate: no price is
             ever made up here;
  proposal   a plain-words proposal in markdown for the owner to review and send himself;
  checklist  testing, privacy, security and release, before anything goes to a customer.

Nothing here sends, charges or submits anything. App Store approval is never promised: Apple
decides (docs/research/IOS-REQUIREMENTS.md).
"""

from __future__ import annotations

import datetime as dt
import json
import re
from pathlib import Path
from typing import Any

import yaml

from .home import atomic_write_json, shipped_data

ID = re.compile(r"^[a-z0-9][a-z0-9-]{1,40}$")

STEPS = ("idea", "requirements", "users", "problem", "features", "screens", "estimate",
         "proposal", "approved", "build", "demo", "testing", "release-approved",
         "delivered", "maintenance")

DISCOVERY = (
    ("idea", "In one or two sentences, what do you want your iPhone to do?"),
    ("users", "Who will use it: you, your staff, your customers, your family?"),
    ("problem", "What is hard or slow today without it?"),
    ("must", "The three things it must do on day one."),
    ("later", "Things that can wait for a later version."),
    ("data", "What information does it keep? Any personal, health, money or children's data?"),
    ("devices", "How many people and phones? iPhone only, or iPad too?"),
    ("connect", "Does it need to connect to anything (website, payments, calendar, a system)?"),
    ("offline", "Must it work with no internet?"),
    ("delivery", "Public on the App Store, only your staff, or only people you send a link?"),
    ("apple", "Do you have an Apple Developer account ($99/year), or should we explain it?"),
    ("deadline", "Is there a date it must be ready by, and why?"),
)

# Who each delivery choice suits and what it needs (Apple's pages, read 2026-12-23).
DELIVERY = {
    "app-store": "App Store: public; needs a paid Apple Developer account and App Review.",
    "unlisted": "Unlisted App Store link: only people with the link; needs App Review first.",
    "custom-app": "Custom app via Apple Business Manager: one organization's staff; chosen "
                  "before App Review approves the app.",
    "testflight": "TestFlight: testing only; each build lasts 90 days.",
}

CHOOSE = ("We choose together: App Store, an Unlisted link, a Custom app for your staff, or "
          "TestFlight for testing.")

DEMOS = {
    "command-center": ("Small Business Command Center", ["records", "reminders", "reports"]),
    "booking": ("Appointment and Booking Manager", ["records", "reminders", "calendar"]),
    "wellness": ("Personal Wellness Organizer", ["records", "reminders", "reports"]),
    "family": ("Family Life Organizer", ["records", "reminders"]),
    "contractor": ("Contractor Field Manager", ["records", "camera", "reports"]),
    "artist": ("Independent Artist Studio", ["records", "reminders", "reports"]),
    "assistant": ("Personal AI Assistant", ["ai_assistant", "profile"]),
    "student": ("Student Success Organizer", ["records", "reminders", "reports"]),
    "community": ("Local Community Hub", ["records", "reminders"]),
    "inventory": ("Mobile Inventory Manager", ["records", "camera", "reports"]),
}


class AppStudioError(ValueError):
    pass


def catalogue() -> dict[str, Any]:
    return yaml.safe_load((shipped_data() / "app_modules.yaml").read_text(encoding="utf-8"))


def _path(home: Path, pid: str) -> Path:
    return home / "apps" / "projects" / f"{pid}.json"


def load(home: Path, pid: str) -> dict[str, Any]:
    p = _path(home, pid)
    if not p.is_file():
        raise AppStudioError(f"no project {pid!r}; `bau apps list` shows them")
    return json.loads(p.read_text(encoding="utf-8"))


def _save(home: Path, proj: dict[str, Any]) -> dict[str, Any]:
    atomic_write_json(_path(home, proj["id"]), proj)
    return proj


def projects(home: Path) -> list[dict[str, Any]]:
    d = home / "apps" / "projects"
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(d.glob("*.json"))] \
        if d.is_dir() else []


def intake(home: Path, pid: str, customer: str, answers: dict[str, str],
           demo: str = "") -> dict[str, Any]:
    if not ID.match(pid):
        raise AppStudioError(f"id {pid!r}: lowercase letters, digits and dashes")
    if _path(home, pid).exists():
        raise AppStudioError(f"project {pid!r} exists")
    unknown = set(answers) - {k for k, _ in DISCOVERY}
    if unknown:
        raise AppStudioError(f"unknown answers {sorted(unknown)}")
    if not answers.get("idea", "").strip():
        raise AppStudioError("an idea is needed: what should the iPhone do?")
    if demo and demo not in DEMOS:
        raise AppStudioError(f"demo must be one of {', '.join(DEMOS)}")
    proj = {"id": pid, "customer": " ".join(customer.split())[:120],
            "created": dt.date.today().isoformat(), "answers": answers,
            "features": list(DEMOS[demo][1]) if demo else [], "step": "requirements",
            "history": [{"step": "idea", "on": dt.date.today().isoformat()}]}
    return _save(home, proj)


def missing_answers(proj: dict[str, Any]) -> list[str]:
    return [q for k, q in DISCOVERY if not str(proj["answers"].get(k, "")).strip()]


def set_features(home: Path, pid: str, features: list[str]) -> dict[str, Any]:
    mods = catalogue()["modules"]
    bad = [f for f in features if f not in mods]
    if bad:
        raise AppStudioError(f"unknown modules {bad}; `bau apps modules` lists them")
    proj = load(home, pid)
    proj["features"] = list(dict.fromkeys(features))
    return _save(home, proj)


def advance(home: Path, pid: str, step: str) -> dict[str, Any]:
    if step not in STEPS:
        raise AppStudioError(f"step must be one of {', '.join(STEPS)}")
    proj = load(home, pid)
    if step == "release-approved" and proj["step"] not in ("testing", "release-approved"):
        raise AppStudioError("release comes after testing: finish testing first")
    if step == "build" and proj["step"] not in ("approved", "build"):
        raise AppStudioError("building starts only after the customer approves the proposal")
    proj["step"] = step
    proj["history"].append({"step": step, "on": dt.date.today().isoformat()})
    return _save(home, proj)


def estimate(proj: dict[str, Any], rate: float | None = None) -> dict[str, Any]:
    cat = catalogue()
    mods, always = cat["modules"], cat["always"]
    lines = [{"item": always["discovery"]["name"], "low": always["discovery"]["low"],
              "high": always["discovery"]["high"]}]
    for f in proj["features"]:
        m = mods[f]
        lines.append({"item": m["name"], "low": m["low"], "high": m["high"],
                      "built": m.get("built", "no")})
    build_low = sum(x["low"] for x in lines[1:])
    build_high = sum(x["high"] for x in lines[1:])
    share = always["testing"]["share"]
    lines.append({"item": always["testing"]["name"], "low": round(build_low * share, 1),
                  "high": round(build_high * share, 1)})
    lines.append({"item": always["release"]["name"], "low": always["release"]["low"],
                  "high": always["release"]["high"]})
    low = round(sum(x["low"] for x in lines), 1)
    high = round(sum(x["high"] for x in lines), 1)
    apple = sorted({r for f in proj["features"] for r in mods[f].get("apple", [])})
    monthly = sorted({mods[f]["monthly"] for f in proj["features"] if mods[f].get("monthly")})
    out: dict[str, Any] = {"lines": lines, "hours_low": low, "hours_high": high,
                           "apple": apple, "ongoing": monthly}
    if rate is not None:
        if rate <= 0:
            raise AppStudioError("the hourly rate must be above 0")
        out["rate"] = rate
        out["price_low"] = round(low * rate, 2)
        out["price_high"] = round(high * rate, 2)
    return out


def proposal(proj: dict[str, Any], rate: float | None = None) -> str:
    e = estimate(proj, rate)
    a = proj["answers"]
    rows = "\n".join(f"| {x['item']} | {x['low']}–{x['high']} h |" for x in e["lines"])
    money = (f"**Estimate:** ${e['price_low']:,.0f} – ${e['price_high']:,.0f} "
             f"({e['hours_low']}–{e['hours_high']} hours at ${e['rate']:,.0f}/hour)."
             if "rate" in e else
             f"**Estimate:** {e['hours_low']}–{e['hours_high']} hours. The price follows "
             "once BAUBSA sets its rate for this work.")
    apple = "".join(f"\n- {r}" for r in e["apple"]) or "\n- none beyond the standard ones"
    ongoing = (f"\n\nOngoing costs to plan for: {', '.join(e['ongoing'])} (quoted separately)."
               if e["ongoing"] else "")
    open_q = missing_answers(proj)
    todo = ("\n\n## Still to answer\n" + "".join(f"\n- {q}" for q in open_q)) if open_q else ""
    return f"""# Proposal: {a.get('idea', proj['id'])}

Prepared by BAUBSA App Studio for {proj['customer']} on {dt.date.today().isoformat()}.

> Tell BAUBSA what you need your iPhone to do. We'll help turn your idea into an application.

## The problem
{a.get('problem', 'To be confirmed with you.')}

## Who uses it
{a.get('users', 'To be confirmed with you.')}

## What it does first
{a.get('must', 'To be confirmed with you.')}

## Work and time
| Part | Hours |
|---|---|
{rows}

{money}

Payment in milestones: discovery and design; a working demonstration; release.

## Apple's part
Delivering an iPhone app needs a paid Apple Developer account ($99 a year, Apple's price on
2026-12-23). Apple reviews App Store, Unlisted and Custom apps; BAUBSA can't promise approval.
Requirements this app brings:{apple}{ongoing}

## How you receive it
{DELIVERY.get(a.get('delivery', ''), CHOOSE)}

Optional monthly maintenance (updates for new iOS versions, fixes, small changes) is quoted
separately.{todo}
"""


CHECKLIST = {
    "testing": ["core tests pass (swift test)", "built for the iPhone with current Xcode in CI",
                "every screen tried on a real iPhone", "works with no internet if promised",
                "the customer tried the demonstration and listed defects", "defects fixed"],
    "privacy": ["App Privacy details filled for all data, ours and third parties'",
                "privacy policy URL live", "privacy manifest with reasons for required-reason APIs",
                "permission texts say plainly why (camera, microphone, notifications)",
                "accounts: delete-account inside the app"],
    "security": ["no keys or passwords in the code", "secrets in the Keychain only",
                 "https only", "files protected on the device",
                 "customer data not used for anything else"],
    "release": ["customer approved the release in writing", "customer's Apple account and access",
                "delivery method chosen (App Store, Unlisted, Custom app, TestFlight)",
                "screenshots and description truthful", "support contact and maintenance terms"],
}


def demo_projects_text() -> str:
    mods = catalogue()["modules"]
    return "\n".join(f"{k:<15} {name}  ({', '.join(mods[m]['name'] for m in feats)})"
                     for k, (name, feats) in DEMOS.items())
