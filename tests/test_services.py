"""Productized services (src/bau/services.py, docs/SERVICES.md): an order goes from the owner's
record to a PayPal invoice on his Accept, to the researcher once paid, to a report card he
delivers. PayPal is faked (tests/test_paypal.py's FakePayPal); the workstation is real."""

import json

import pytest
from test_paypal import FakePayPal

from bau import paypal as P
from bau import services as S
from bau import workstation as W

OWNER = "human:owner"
ABOUT = "Family bakery in Austin, TX, wants to know which cafes and offices to sell to"


@pytest.fixture
def pp(home, monkeypatch):
    fake = FakePayPal()
    real = P.PayPalClient
    monkeypatch.setattr(P, "PayPalClient",
                        lambda h=None: real(home, http=fake, creds=("cid", "sec"), env="sandbox"))
    return fake


@pytest.fixture
def home(tmp_path):
    return tmp_path


def test_only_the_owner_sets_a_price_and_orders_need_one(home):
    with pytest.raises(PermissionError):
        S.set_price(home, "quickstart", "149", "agent:jarvis")
    with pytest.raises(S.ServiceError, match="no price for quickstart"):
        S.order(home, "quickstart", "buyer@example.com", ABOUT, OWNER)
    assert S.set_price(home, "quickstart", "149", OWNER)["price_usd"] == "149.00"
    with pytest.raises(PermissionError):
        S.order(home, "quickstart", "buyer@example.com", ABOUT, "agent:jarvis")
    for email, about, why in (("nope", ABOUT, "email"), ("b@example.com", "x", "researched"),
                              ("b@example.com", "nude photo shoot market research", "adult")):
        with pytest.raises(S.ServiceError, match=why):
            S.order(home, "quickstart", email, about, OWNER)
    with pytest.raises(S.ServiceError, match="no offer"):
        S.set_price(home, "mystery", "10", OWNER)


def test_an_order_from_invoice_to_delivered(home, pp):
    from bau.assistant import Assistant
    S.set_price(home, "quickstart", "149", OWNER)
    o = S.order(home, "quickstart", "buyer@example.com", ABOUT, OWNER)
    assert o["status"] == "new" and not pp.invoices          # nothing sent before Accept
    j = Assistant(home)
    card = next(c for c in j.setup_waiting() if c["tool"] == "service_invoice")
    assert "$149.00" in card["summary"] and not card["voice"]  # a click, never by voice
    out = j.confirm(card["id"], True, OWNER)
    assert out["done"] and "Invoice sent" in out["result"]["said"]
    inv = next(iter(pp.invoices.values()))
    assert inv["status"] == "SENT" and inv["items"][0]["unit_amount"]["value"] == "149.00"
    assert S.waiting(home, "invoiced")[0]["pay_link"].startswith("https://")
    # again on the same order: never a second invoice
    S.send_invoice(home, o["id"], P.PayPalClient(home), OWNER)
    assert len(pp.invoices) == 1

    assert S.tick(home) == 0                                   # not paid yet: nothing moves
    inv["status"] = "PAID"                                     # the customer pays
    assert S.tick(home) == 2                                   # paid, then given to her
    o = S.orders(home)[0]
    assert o["status"] == "working" and o["task"].startswith("wt_")
    st = W._load(home)
    t = next(t for t in st["tasks"] if t["id"] == o["task"])
    assert t["role"] == "researcher" and t["kind"] == "research"
    assert ABOUT in t["objective"] and "name the source of every fact" in t["objective"]

    # the researcher finishes; her checked report comes back as the delivery card
    t.update(status="done", report="Five opportunities:\n1. Coffee shops near UT (source: ...)")
    (home / "workstation" / "state.json").write_text(json.dumps(st))
    assert S.tick(home) == 1
    o = S.orders(home)[0]
    assert o["status"] == "report_ready"
    assert "Five opportunities" in (home / o["report_file"]).read_text()
    cards = j.setup_waiting()
    assert not any(c["tool"] == "work_review" for c in cards)  # its own card, not two
    card = next(c for c in cards if c["tool"] == "service_deliver")
    assert "Five opportunities" in card["summary"] and "Checked" in card["summary"]
    out = j.confirm(card["id"], True, OWNER)
    assert "Send" in out["result"]["said"] and S.orders(home)[0]["status"] == "delivered"
    assert next(t for t in W._load(home)["tasks"] if t["id"] == o["task"])["seen"]["kept"]


def test_not_now_cancels_the_order_and_sends_nothing(home, pp):
    from bau.assistant import Assistant
    S.set_price(home, "quickstart", "149", OWNER)
    S.order(home, "quickstart", "buyer@example.com", ABOUT, OWNER)
    j = Assistant(home)
    card = next(c for c in j.setup_waiting() if c["tool"] == "service_invoice")
    j.confirm(card["id"], False, OWNER)
    assert S.orders(home)[0]["status"] == "cancelled" and not pp.invoices
    assert not any(c["tool"] == "service_invoice" for c in j.setup_waiting())


def test_a_report_is_delivered_only_when_ready_and_by_the_owner(home, pp):
    S.set_price(home, "quickstart", "149", OWNER)
    o = S.order(home, "quickstart", "buyer@example.com", ABOUT, OWNER)
    with pytest.raises(S.ServiceError, match="not ready"):
        S.deliver(home, o["id"], OWNER)
    with pytest.raises(PermissionError):
        S.deliver(home, o["id"], "agent:jarvis")
    with pytest.raises(S.ServiceError, match="not an order id"):
        S.deliver(home, "../../etc/passwd", OWNER)


def test_hold_and_the_station_move_nothing(home, pp, monkeypatch):
    from bau import station
    S.set_price(home, "quickstart", "149", OWNER)
    o = S.order(home, "quickstart", "buyer@example.com", ABOUT, OWNER)
    S.send_invoice(home, o["id"], P.PayPalClient(home), OWNER)
    next(iter(pp.invoices.values()))["status"] = "PAID"
    monkeypatch.setattr(station, "is_station", lambda: True)
    assert S.tick(home) == 0 and S.orders(home)[0]["status"] == "invoiced"


def test_the_three_launch_offers_go_through_the_same_order_path(home, pp):
    # The owner, 2026-12-14: lead recovery, receptionist and reputation first. Each is priced
    # by him only and its paid order hands the researcher that offer's own deliverables.
    for offer in ("lead_recovery", "receptionist", "reputation"):
        with pytest.raises(S.ServiceError, match=f"no price for {offer}"):
            S.order(home, offer, "buyer@example.com", ABOUT, OWNER)
        S.set_price(home, offer, "499", OWNER)
        o = S.order(home, offer, "buyer@example.com", ABOUT, OWNER)
        b = S.brief(o)
        assert S.OFFERS[offer]["name"] in b and S.OFFERS[offer]["delivers"][0] in b
    rep = next(o for o in S.waiting(home, "new") if o["offer"] == "reputation")
    assert "verified profile" in S.brief(rep)                 # the business posts its replies


def test_the_owner_sets_a_price_from_the_terminal_and_it_is_audited(tmp_path, monkeypatch,
                                                                     capsys):
    # The owner, 2026-12-20: `bau services offer lead_recovery --price 49` saved the price,
    # then failed because the audit chain refuses any field called "name".
    import argparse

    from bau import cli_ext
    monkeypatch.setenv("BAU_HOME", str(tmp_path))
    monkeypatch.setenv("BAU_AUDIT_KEY", str(tmp_path / "no-key"))
    monkeypatch.setattr(cli_ext, "_human", lambda: OWNER)
    a = argparse.Namespace(sv_cmd="offer", offer="lead_recovery", price="49")
    assert cli_ext.cmd_services(a) == cli_ext.EXIT_OK
    assert S.prices(tmp_path)["lead_recovery"] == "49.00"
    chain = (tmp_path / "audit" / "chain.jsonl").read_text()
    assert "services.price" in chain and "49.00" in chain and "Lead Recovery" not in chain
    capsys.readouterr()


def _working(home, about=ABOUT):
    """A paid order the approved researcher has on her desk."""
    from bau import agentfolders as AF
    AF.approve("researcher", OWNER, home)
    S.set_price(home, "quickstart", "149", OWNER)
    o = S.order(home, "quickstart", "buyer@example.com", about, OWNER)
    o["status"] = "paid"
    S._save(home, o)
    assert S.tick(home) == 1
    return S.orders(home)[0]


def _run(text=None):
    """An agent run: ``text`` is her finished report; None is a run that broke down."""
    from bau.agents import RunResult

    def runner(name, objective, mission_id, job):
        if text is None:
            raise RuntimeError("the model stopped answering")
        return RunResult("COMPLETED", text, 1, [], 0.0, 0, [text])
    return runner


def test_the_customer_gets_the_whole_report_however_long(home):
    o = _working(home)
    report = "The shop opens early and sells bread.\n" * 400 + "THE LAST LINE"
    W.run_shift(home, runner=_run(report), by=OWNER)
    S.tick(home)
    o = S.orders(home)[0]
    assert o["status"] == "report_ready"
    assert report in (home / o["report_file"]).read_text()
    from bau.assistant import Assistant
    card = next(c for c in Assistant(home).setup_waiting() if c["tool"] == "service_deliver")
    assert "only the start" in card["summary"]                 # he is told to open the file


def test_a_long_order_keeps_every_rule_on_her_desk(home):
    for offer in S.OFFERS:
        S.set_price(home, offer, "149", OWNER)
        o = S.order(home, offer, "buyer@example.com", "We sell fresh bread. " * 60, OWNER)
        t = W.assign(home, "researcher", S.brief(o), "process:autopilot", kind="research")
        assert t["objective"] == S.brief(o), offer             # not one word cut


def test_a_retry_that_works_finishes_the_same_order(home):
    first = _working(home)["task"]
    W.run_shift(home, runner=_run(None), by=OWNER)
    S.tick(home)
    o = S.orders(home)[0]
    assert o["status"] == "working" and o["task"] != first     # it follows her second try
    W.run_shift(home, runner=_run("Five opportunities found."), by=OWNER)
    S.tick(home)
    o = S.orders(home)[0]
    assert o["status"] == "report_ready"
    assert "Five opportunities" in (home / o["report_file"]).read_text()


def test_a_paid_order_that_stops_asks_the_owner_and_starts_again(home):
    from bau.assistant import Assistant
    _working(home)
    for _ in range(2):                                         # her try, then the one retry
        W.run_shift(home, runner=_run(None), by=OWNER)
        S.tick(home)
    o = S.orders(home)[0]
    assert o["status"] == "stopped" and "stopped answering" in o["note"]
    j = Assistant(home)
    card = next(c for c in j.setup_waiting() if c["tool"] == "service_again")
    assert "buyer@example.com" in card["summary"] and not card["voice"]
    with pytest.raises(PermissionError):
        S.again(home, o["id"], "agent:jarvis")
    j.confirm(card["id"], False, OWNER)                        # Not now: still his, not lost
    assert S.orders(home)[0]["status"] == "stopped"
    j2 = Assistant(home)
    card = next(c for c in j2.setup_waiting() if c["tool"] == "service_again")
    assert j2.confirm(card["id"], True, OWNER)["done"]
    S.tick(home)
    again = S.orders(home)[0]
    assert again["status"] == "working" and again["task"] != o["task"]


def test_a_paid_order_held_on_her_desk_says_why(home):
    S.set_price(home, "quickstart", "149", OWNER)
    o = S.order(home, "quickstart", "buyer@example.com", ABOUT, OWNER)
    o["status"] = "paid"
    S._save(home, o)
    S.tick(home)
    S.tick(home)
    assert "bau agents approve researcher" in S.orders(home)[0]["note"]
