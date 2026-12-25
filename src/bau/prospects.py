"""The prospect list (`bau prospects`, the owner, 2026-12-14: "research legitimate prospective
customers ... create a prospect tracking database", docs/SERVICES.md).

One record per business that could buy one of the services (`services.OFFERS`): its name, the
public page that shows the problem, which offer fits and why, and how far the owner got with
it (found -> contacted -> replied -> won or lost).

Only the owner writes here. The researcher's standing job lists businesses in her report, one
line each (``PROSPECT: name | https://page | offer | the problem``); the owner reads the
report and brings the lines in with ``bau prospects import`` (her newest such report, or one
task by its id). Her run read web pages, so the
gateway lets it only read (``untrusted_read``): a person always stands between what she found
and this list.

No email addresses or phone numbers are kept, only the business's public page: automatically
collected addresses are a harvested list, which the commercial email gate refuses
(``comms/email.py`` rule 20). Contacting a prospect is the owner's own step, through that gate.
"""

from __future__ import annotations

import datetime as dt
import ipaddress
import json
import re
import secrets
import urllib.parse
from pathlib import Path
from typing import Any

from .home import atomic_write_json

STATUSES = ("found", "contacted", "replied", "won", "lost")
LINE = re.compile(r"^\W*PROSPECT:\s*(?P<name>[^|\n]+?)\s*\|\s*(?P<url>\S+)\s*\|"
                  r"\s*(?P<offer>[\w-]+)\s*\|\s*(?P<problem>[^\n]+?)\s*$", re.M | re.I)
CONTACT = re.compile(r"@|\+?\d[\d ().-]{7,}\d")     # an address or a phone number


class ProspectError(ValueError):
    pass


def _path(home: Path) -> Path:
    return home / "prospects" / "prospects.json"


def _now() -> str:
    return dt.datetime.now(dt.UTC).isoformat(timespec="seconds")


def _human(by: str) -> None:
    if not by.startswith("human:"):
        raise PermissionError("only the owner keeps the prospect list")


def load(home: Path) -> list[dict[str, Any]]:
    try:
        return json.loads(_path(home).read_text())
    except (OSError, ValueError):
        return []


def _save(home: Path, rows: list[dict[str, Any]]) -> None:
    _path(home).parent.mkdir(parents=True, exist_ok=True)
    atomic_write_json(_path(home), rows)


def _page(url: str) -> str:
    """A public https page: no addresses on this computer or the home network."""
    u = urllib.parse.urlsplit(url.strip())
    host = (u.hostname or "").lower()
    if u.scheme != "https" or not host or "." not in host or u.username or u.password:
        raise ProspectError(f"not a public https page: {url!r}")
    try:
        ipaddress.ip_address(host.strip("[]"))
        is_ip = True
    except ValueError:
        is_ip = False
    if is_ip:
        raise ProspectError(f"a business page, not an IP address: {url!r}")
    if host == "localhost" or host.endswith((".local", ".lan", ".internal")):
        raise ProspectError(f"not a public page: {url!r}")
    return urllib.parse.urlunsplit(("https", host, u.path or "/", u.query, ""))


def _key(url: str) -> str:
    u = urllib.parse.urlsplit(url)
    return (u.hostname or "").removeprefix("www.")


EXTRA = ("trade", "city", "score", "breakdown", "signals", "evidence")
FOLLOW_DAYS = (3, 5)          # first follow-up 3 days after contact, the second 5 days later


def add(home: Path, name: str, url: str, offer: str, problem: str, by: str,
        source: str = "", extra: dict[str, Any] | None = None) -> dict[str, Any]:
    _human(by)
    from .paypal import ADULT
    from .services import OFFERS
    name, problem = " ".join(name.split()), " ".join(problem.split())
    if offer not in OFFERS:
        raise ProspectError(f"no offer {offer!r}; have {', '.join(OFFERS)}")
    if not 2 <= len(name) <= 120:
        raise ProspectError("the business's name, 2 to 120 characters")
    if len(problem) < 10:
        raise ProspectError("say the problem the page shows (at least 10 characters)")
    if CONTACT.search(name + " " + problem):
        raise ProspectError("no email addresses or phone numbers: keep the public page only")
    if ADULT.search(name + " " + problem):
        raise ProspectError("BAU's services do not take adult businesses")
    page = _page(url)
    rows = load(home)
    if any(_key(r["url"]) == _key(page) for r in rows):
        raise ProspectError(f"already on the list: {_key(page)}")
    row = {"id": "pr_" + secrets.token_hex(4), "name": name[:120], "url": page,
           "offer": offer, "problem": problem[:500], "status": "found", "note": "",
           "source": source[:120], "by": by, "added_at": _now(), "updated_at": _now()}
    for k, v in (extra or {}).items():     # what the hunt saw and how it scored (bau hunt)
        if k in EXTRA:
            if k == "signals" and any(CONTACT.search(f"{x.get('said', '')} {x.get('quote', '')}")
                                      for x in v):
                raise ProspectError("no email addresses or phone numbers in the evidence")
            row[k] = v
    _save(home, rows + [row])
    return row


def set_status(home: Path, pid: str, status: str, by: str, note: str = "") -> dict[str, Any]:
    _human(by)
    if status not in STATUSES:
        raise ProspectError(f"status is one of {', '.join(STATUSES)}")
    if CONTACT.search(note):
        raise ProspectError("no email addresses or phone numbers in the note")
    rows = load(home)
    row = next((r for r in rows if r["id"] == pid), None)
    if row is None:
        raise ProspectError(f"no prospect {pid}")
    again = status == "contacted" and row["status"] == "contacted"
    row.update(status=status, note=" ".join(note.split())[:300] or row["note"],
               updated_at=_now())
    # When to write again: contacted once, then up to two follow-ups; a reply, a win or a
    # loss ends the reminders.
    n = row.get("follow_ups", 0) + (1 if again else 0)
    if status == "contacted" and n < len(FOLLOW_DAYS):
        row["follow_ups"] = n
        row["follow_up_at"] = (dt.datetime.now(dt.UTC)
                               + dt.timedelta(days=FOLLOW_DAYS[n])).isoformat(timespec="seconds")
    else:
        row["follow_ups"] = n
        row["follow_up_at"] = None
    _save(home, rows)
    return row


def set_pitch(home: Path, pid: str, text: str, how: str, by: str) -> dict[str, Any]:
    """The message the owner may send, kept with the prospect (bau hunt pitch)."""
    _human(by)
    if CONTACT.search(text):
        raise ProspectError("no email addresses or phone numbers in the message")
    rows = load(home)
    row = next((r for r in rows if r["id"] == pid), None)
    if row is None:
        raise ProspectError(f"no prospect {pid}")
    row.update(pitch=text[:2000], pitch_how=how[:40], updated_at=_now())
    _save(home, rows)
    return row


def due(home: Path, now: dt.datetime | None = None) -> list[dict[str, Any]]:
    """Contacted prospects whose follow-up day has come."""
    now = now or dt.datetime.now(dt.UTC)
    return [r for r in load(home) if r["status"] == "contacted" and r.get("follow_up_at")
            and dt.datetime.fromisoformat(r["follow_up_at"]) <= now]


def import_report(home: Path, text: str, by: str, source: str = "") -> dict[str, Any]:
    """The owner brings in the PROSPECT lines of a report he read. Each line is checked like
    one typed by hand; a bad line is skipped with its reason, never changed."""
    _human(by)
    added, skipped = [], []
    for m in LINE.finditer(text or ""):
        try:
            added.append(add(home, m["name"], m["url"], m["offer"].lower(), m["problem"], by,
                             source))
        except ProspectError as e:
            skipped.append({"line": m.group(0).strip()[:160], "why": str(e)})
    return {"added": added, "skipped": skipped}


def import_task(home: Path, by: str, task_id: str = "") -> dict[str, Any]:
    """A finished task's PROSPECT lines; without an id, the researcher's newest finished
    report that has any."""
    from . import workstation as W
    tasks = W._load(home)["tasks"]
    if task_id:
        t = next((t for t in tasks if t["id"] == task_id), None)
        if t is None:
            raise ProspectError(f"no workstation task {task_id}")
    else:
        t = next((t for t in reversed(tasks) if t.get("role") == "researcher"
                  and t["status"] in ("done", "review")
                  and LINE.search(t.get("report") or t.get("result") or "")), None)
        if t is None:
            raise ProspectError("no finished researcher report with PROSPECT lines yet")
    if t["status"] not in ("done", "review"):
        raise ProspectError(f"task {t['id']} is {t['status']}: not finished yet")
    return import_report(home, t.get("report") or t.get("result") or "", by,
                         source=f"task {t['id']}")


def counts(home: Path) -> dict[str, int]:
    rows = load(home)
    return {s: sum(r["status"] == s for r in rows) for s in STATUSES}
