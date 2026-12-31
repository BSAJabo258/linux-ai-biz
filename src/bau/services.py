"""Productized services (`bau services`, the owner's plan 2026-11-29, docs/SERVICES.md): the
first revenue channel after the Fanvue creator, built on what BAU already has.

One order, start to finish:
  order      the owner records a customer's order (`bau services order`): who, which offer,
             what the customer wants researched
  invoice    a click-only card; Accept sends a PayPal invoice for the owner's price (PayPal
             emails the customer the pay link). Not now cancels the order. Nothing is sent
             before that click
  paid       each autopilot run asks PayPal for the invoice's status; once PAID, the
             researcher gets the job in her workstation inbox (the productivity manager and
             every gateway check apply as for any task)
  stopped    her work failed and so did its one retry: a card asks the owner, and Accept gives
             it to her again. A paid order never waits in silence
  report     her finished report is saved whole and put on a card; the owner reads it, and Accept
             marks the order delivered (the owner sends the file: BAU has no sending account
             yet). Not now keeps it open

Prices are the owner's only (`bau services offer`, at a terminal). The money itself reaches
the books through PayPal's settled-payment sync (docs/PAYPAL.md), once.
"""

from __future__ import annotations

import datetime as dt
import json
import re
import secrets
from pathlib import Path
from typing import Any

from .home import atomic_write_json, bau_home

# What each offer delivers (the owner's plan, 2026-11-29). The price is never here: the owner
# sets it with `bau services offer`.
OFFERS: dict[str, dict[str, Any]] = {
    "quickstart": {
        "name": "Business Intelligence QuickStart",
        "delivers": [
            "competitor research",
            "five qualified business opportunities, each with its source",
            "business contact research from permitted public sources only",
            "an opportunity report",
            "recommended next actions",
        ],
    },
    # The first three businesses to launch (the owner, 2026-12-14: "set up, give Jarvis a job,
    # start selling"). Each first sale is a one-time package the researcher delivers from
    # public pages through this same order path; monthly service waits for its own tools.
    "lead_recovery": {
        "name": "Lead Recovery Audit",
        "delivers": [
            "every public way a customer can reach the business (website forms, phone, "
            "booking, chat, social pages), each with its link",
            "gaps where an inquiry or estimate request can go unanswered, each with the page "
            "that shows it",
            "a follow-up plan with ready templates the business sends itself: what, when and "
            "through which channel",
            "the consent and opt-out rules each follow-up channel needs (email, text, calls), "
            "with official sources",
            "recommended next actions",
        ],
    },
    "receptionist": {
        "name": "Receptionist Knowledge Pack",
        "delivers": [
            "the questions customers ask most, from the business's own pages and public "
            "reviews, each with its source",
            "an answer to each from the business's own published information, marked where "
            "the business must confirm it",
            "lead qualification questions and where each kind of inquiry should go",
            "a knowledge base the business can load into its own website chat or answering "
            "service",
            "recommended next actions",
        ],
    },
    "reputation": {
        "name": "Reputation Report and Response Drafts",
        "delivers": [
            "the business's public reviews on the main sites it is listed on, summarised by "
            "theme, with links",
            "a drafted reply to each unanswered recent review, for the business to post from "
            "its own verified profile",
            "nearby competitors' review standing for comparison, with links",
            "a review-request plan that follows each site's own rules (no paid, rewarded or "
            "filtered reviews)",
            "recommended next actions",
        ],
    },
}
PAID = {"PAID", "MARKED_AS_PAID"}
EMAIL = re.compile(r"^[^@\s]{1,64}@[A-Za-z0-9.-]{1,253}\.[A-Za-z]{2,}$")
ROLE = "researcher"
STOPPED = {"failed", "blocked", "refused", "expired", "declined"}   # work that will not finish


class ServiceError(ValueError):
    pass


def _dir(home: Path) -> Path:
    return home / "services"


def _now() -> str:
    return dt.datetime.now(dt.UTC).isoformat(timespec="seconds")


def _human(by: str) -> None:
    if not by.startswith("human:"):
        raise PermissionError("only the owner does this")


# ------------------------------------------------------------------ offers (owner's prices)


def prices(home: Path) -> dict[str, str]:
    try:
        return json.loads((_dir(home) / "prices.json").read_text())
    except (OSError, ValueError):
        return {}


def set_price(home: Path, offer: str, price: str, by: str) -> dict[str, Any]:
    _human(by)
    if offer not in OFFERS:
        raise ServiceError(f"no offer {offer!r}; have {', '.join(OFFERS)}")
    from .paypal import money
    p = prices(home)
    p[offer] = money(price)
    _dir(home).mkdir(parents=True, exist_ok=True)
    atomic_write_json(_dir(home) / "prices.json", p)
    return {"offer": offer, "name": OFFERS[offer]["name"], "price_usd": p[offer]}


# ------------------------------------------------------------------ orders


def _orders(home: Path) -> Path:
    return _dir(home) / "orders"


def orders(home: Path) -> list[dict[str, Any]]:
    d = _orders(home)
    return [json.loads(p.read_text()) for p in sorted(d.glob("so_*.json"))] if d.exists() else []


def _get(home: Path, order_id: str) -> dict[str, Any]:
    if not re.fullmatch(r"so_[0-9a-f]{8}", order_id or ""):
        raise ServiceError(f"not an order id: {order_id!r}")
    p = _orders(home) / f"{order_id}.json"
    if not p.exists():
        raise ServiceError(f"no order {order_id}")
    return json.loads(p.read_text())


def _save(home: Path, o: dict[str, Any]) -> dict[str, Any]:
    o["updated_at"] = _now()
    _orders(home).mkdir(parents=True, exist_ok=True)
    atomic_write_json(_orders(home) / f"{o['id']}.json", o)
    return o


def order(home: Path, offer: str, email: str, about: str, by: str) -> dict[str, Any]:
    """The owner records an order. Nothing is sent: an invoice card waits for his Accept."""
    _human(by)
    if offer not in OFFERS:
        raise ServiceError(f"no offer {offer!r}; have {', '.join(OFFERS)}")
    price = prices(home).get(offer)
    if not price:
        raise ServiceError(f"no price for {offer} yet: bau services offer {offer} --price ...")
    if not EMAIL.match(email or ""):
        raise ServiceError(f"not an email address: {email!r}")
    about = " ".join((about or "").split())
    if len(about) < 10:
        raise ServiceError("say what the customer wants researched (their business, market)")
    from .paypal import ADULT
    if ADULT.search(about):
        raise ServiceError("BAU's services do not research adult content")
    return _save(home, {"id": "so_" + secrets.token_hex(4), "offer": offer,
                        "name": OFFERS[offer]["name"], "price_usd": price, "email": email,
                        "about": about[:1000], "status": "new", "created_at": _now(),
                        "by": by, "invoice_id": "", "pay_link": "", "task": "",
                        "report_file": ""})


def waiting(home: Path, status: str) -> list[dict[str, Any]]:
    return [o for o in orders(home) if o["status"] == status]


def send_invoice(home: Path, order_id: str, client: Any, by: str) -> dict[str, Any]:
    """The owner's Accept: one PayPal invoice for the order, sent once."""
    _human(by)
    o = _get(home, order_id)
    if o["status"] != "new":
        return o                                     # already sent: never a second invoice
    if not o["invoice_id"]:                          # a retry reuses the draft: one invoice
        inv = client.create_invoice(o["email"], [{"name": o["name"], "price": o["price_usd"]}],
                                    note=f"{o['name']}: {o['about'][:300]}",
                                    number=client.next_invoice_number())
        o["invoice_id"] = inv["id"]
        _save(home, o)
    o["pay_link"] = client.send_invoice(o["invoice_id"])
    o["status"] = "invoiced"
    return _save(home, o)


def cancel(home: Path, order_id: str, by: str) -> dict[str, Any]:
    _human(by)
    o = _get(home, order_id)
    if o["status"] == "new":
        o["status"] = "cancelled"
    return _save(home, o)


def brief(o: dict[str, Any]) -> str:
    """The researcher's job for one paid order."""
    items = "; ".join(OFFERS[o["offer"]]["delivers"])
    return (f"Paid customer order {o['id']}: {o['name']}. The customer's business and what "
            f"they want: {o['about']}. Deliver: {items}. Use public, permitted sources "
            "only and name the source of every fact; no personal data beyond business "
            "contact details a company publishes itself; no promises of results.")


def _latest(tasks: list[dict[str, Any]], task_id: str) -> dict[str, Any] | None:
    """The order's work as it stands: her retry or continuation when there is one."""
    t = next((t for t in tasks if t["id"] == task_id), None)
    while t and (nxt := next((n for n in tasks if n.get("follows") == t["id"]), None)):
        t = nxt
    return t


def _text(home: Path, t: dict[str, Any]) -> str:
    """Her whole report: the task itself keeps only the start of a long one."""
    if t.get("report_file"):
        return (home / t["report_file"]).read_text()
    return t.get("report") or t.get("result") or ""


def again(home: Path, order_id: str, by: str) -> dict[str, Any]:
    """The owner's Accept on a stopped order: the next autopilot run gives it to her again."""
    _human(by)
    o = _get(home, order_id)
    if o["status"] != "stopped":
        raise ServiceError(f"order {order_id} is {o['status']}, not stopped")
    o.update(status="paid", task="", note="")
    return _save(home, o)


def tick(home: Path | None = None, client: Any = None) -> int:
    """The autopilot's turn: invoices paid become the researcher's job; finished jobs become
    the owner's delivery card. Returns how many orders moved."""
    from .governor import hold_reason
    from .station import is_station
    home = home or bau_home()
    if is_station() or hold_reason(home) is not None:
        return 0
    moved = 0
    if waiting(home, "invoiced"):
        if client is None:
            from .paypal import PayPalClient
            client = PayPalClient(home)
        for o in waiting(home, "invoiced"):
            if client.invoice(o["invoice_id"]).get("status") in PAID:
                o["status"] = "paid"
                _save(home, o)
                moved += 1
    from . import workstation as W
    for o in waiting(home, "paid"):
        try:
            t = W.assign(home, ROLE, brief(o), "process:autopilot", kind="research",
                         source_note=f"service order {o['id']}")
        except (KeyError, ValueError, PermissionError) as e:
            o["note"] = f"waiting: {e}"[:200]        # e.g. the researcher is not approved yet
            _save(home, o)
            continue
        o.update(status="working", task=t["id"], note="")
        _save(home, o)
        moved += 1
    working = waiting(home, "working")
    st = W.refresh(home) if working else {"tasks": []}     # a failed job's retry is made here
    for o in working:
        t = _latest(st["tasks"], o["task"])
        if t is None or t["status"] in STOPPED:
            o.update(status="stopped", note=str((t or {}).get("result") or (
                (t or {}).get("manager") or {}).get("reason") or "her work was lost")[:200])
            _save(home, o)
            moved += 1
            continue
        if t["status"] not in ("done", "review"):
            held = str((t.get("manager") or {}).get("reason", "")) \
                if t["status"] == "waiting_owner" else ""
            note = f"waiting: {held}"[:200] if held else ""
            if (t["id"], note) != (o["task"], o.get("note")):
                o.update(task=t["id"], note=note)
                _save(home, o)
            continue
        f = _dir(home) / "reports" / f"{o['id']}.md"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(f"# {o['name']}\n\n{_text(home, t)}\n")
        o.update(status="report_ready", task=t["id"], note="",
                 report_file=str(f.relative_to(home)),
                 checked=t["status"] == "done")
        _save(home, o)
        moved += 1
    return moved


def deliver(home: Path, order_id: str, by: str) -> dict[str, Any]:
    """The owner read the report and sends it to the customer: the order is delivered."""
    _human(by)
    o = _get(home, order_id)
    if o["status"] != "report_ready":
        raise ServiceError(f"order {order_id} is {o['status']}, not ready to deliver")
    if o.get("task"):
        from . import workstation as W
        try:
            W.mark_seen(home, o["task"], by, True)
        except KeyError:
            pass
    o.update(status="delivered", delivered_at=_now())
    return _save(home, o)
