"""Gumroad (docs/GUMROAD.md): the owner's products listed on his Accept, sales in the ledger
once. A fake Gumroad answers; never the real one."""

import json
import urllib.parse

import pytest

from bau import gumroad as G
from bau.economics import Ledger, received_usd

OWNER = "human:owner"


class FakeGumroad:
    """Answers like gumroad.com/api/ (read 2026-12-14)."""

    def __init__(self, sales_pages=None, warning="", fail_on=None, lose_answer=False):
        self.calls = []
        self.made = []                  # products Gumroad really created
        self.lose_answer = lose_answer  # create it, then the connection drops
        self.sales_pages = sales_pages or [{"success": True, "sales": []}]
        self.warning = warning
        self.fail_on = fail_on

    def request(self, method, url, headers, body=None, timeout=0):
        u = urllib.parse.urlparse(url)
        form = urllib.parse.parse_qsl(body.decode()) if body and "api.gumroad" in url else []
        self.calls.append((method, u.netloc + u.path, form, headers))
        if self.fail_on and self.fail_on in u.path:
            return 500, {}, b'{"success": false, "message": "down"}'
        if u.netloc.endswith("amazonaws.com"):
            return 200, {"etag": f'"e{len(self.calls)}"'}, b""
        assert headers["Authorization"] == "Bearer tok"
        route = (method, u.path)
        if route == ("GET", "/v2/user"):
            return self._ok({"user": {"name": "Owner", "id": "u1"}})
        if route == ("GET", "/v2/sales"):
            key = dict(urllib.parse.parse_qsl(u.query)).get("page_key", "")
            return self._ok(self.sales_pages[int(key or 0)])
        if route == ("POST", "/v2/files/presign"):
            return self._ok({"upload_id": "up1", "key": "k1", "file_url": "s3://x",
                             "parts": [{"part_number": 1,
                                        "presigned_url": "https://b.s3.amazonaws.com/p1"}]})
        if route == ("POST", "/v2/files/complete"):
            return self._ok({"file_url": "https://b.s3.amazonaws.com/attachments/f.pdf"})
        if route == ("GET", "/v2/products"):
            return self._ok({"products": self.made})
        if route == ("POST", "/v2/products"):
            f = dict(form)
            out = {"product": {"id": "P1", "short_url": "https://gum.co/p1", "name": f["name"],
                               "price": int(f["price"]), "published": not self.warning}}
            self.made.append(out["product"])
            if self.lose_answer:
                self.lose_answer = False
                raise TimeoutError("The read operation timed out")
            return self._ok({**out, **({"warning": self.warning} if self.warning else {})})
        if route == ("PUT", "/v2/products/P1/enable"):
            return self._ok({"product": {"id": "P1", "published": True,
                                         "short_url": "https://gum.co/p1"}})
        return 404, {}, b'{"success": false, "message": "not found"}'

    @staticmethod
    def _ok(d):
        return 200, {}, json.dumps({"success": True, **d}).encode()

    def paths(self, method):
        return [p for m, p, _, _ in self.calls if m == method]


def doc(tmp_path, name="followup.pdf"):
    f = tmp_path / name
    f.write_bytes(b"%PDF-1.4 checklist")
    return f


def test_a_product_goes_up_only_on_the_owners_accept_and_never_twice(tmp_path):
    with pytest.raises(PermissionError):
        G.add(tmp_path, "Missed-call follow-up scripts", doc(tmp_path), "19",
              "Ten scripts.", "jarvis")
    r = G.add(tmp_path, "Missed-call follow-up scripts", doc(tmp_path), "19",
              "Ten scripts for calling back.", OWNER)
    assert r["status"] == "ready" and r["price_cents"] == 1900
    assert [w["id"] for w in G.waiting(tmp_path)] == [r["id"]]
    assert "10% + $0.50" in G.card_text(r)
    fake = FakeGumroad()
    with pytest.raises(PermissionError):
        G.publish(tmp_path, r["id"], G.GumroadClient(fake, "tok"), "jarvis")
    assert fake.calls == []
    out = G.publish(tmp_path, r["id"], G.GumroadClient(fake, "tok"), OWNER)
    assert out["status"] == "listed" and out["url"] == "https://gum.co/p1"
    form = dict(next(f for m, p, f, _ in fake.calls if p.endswith("/v2/products")))
    assert form["price"] == "1900" and form["native_type"] == "digital"
    assert form["files[][url]"].endswith("attachments/f.pdf")
    complete = next(f for m, p, f, _ in fake.calls if p.endswith("/files/complete"))
    assert ("parts[][part_number]", "1") in complete
    assert G.waiting(tmp_path) == []
    G.publish(tmp_path, r["id"], G.GumroadClient(fake, "tok"), OWNER)       # a second Accept
    assert fake.paths("POST").count("api.gumroad.com/v2/products") == 1


def test_a_draft_gumroad_would_not_publish_comes_back_and_is_enabled_not_recreated(tmp_path):
    r = G.add(tmp_path, "Review reply templates", doc(tmp_path), "12", "Twenty replies.", OWNER)
    fake = FakeGumroad(warning="no payout method is set up")
    out = G.publish(tmp_path, r["id"], G.GumroadClient(fake, "tok"), OWNER)
    assert out["status"] == "draft" and "payout" in G.card_text(out)
    assert [w["id"] for w in G.waiting(tmp_path)] == [r["id"]]
    fake.warning = ""
    out = G.publish(tmp_path, r["id"], G.GumroadClient(fake, "tok"), OWNER)
    assert out["status"] == "listed"
    assert fake.paths("POST").count("api.gumroad.com/v2/products") == 1
    assert fake.paths("PUT")[-1].endswith("/v2/products/P1/enable")


def test_an_uploaded_file_is_kept_when_creating_the_product_fails(tmp_path):
    r = G.add(tmp_path, "Customer questions worksheet", doc(tmp_path), "9", "One page.", OWNER)
    fake = FakeGumroad(fail_on="/v2/products")
    with pytest.raises(G.GumroadError):
        G.publish(tmp_path, r["id"], G.GumroadClient(fake, "tok"), OWNER)
    fake.fail_on = None
    G.publish(tmp_path, r["id"], G.GumroadClient(fake, "tok"), OWNER)
    assert fake.paths("POST").count("api.gumroad.com/v2/files/presign") == 1


@pytest.mark.parametrize("name,description", [
    ("Chatbot access for your shop", "Monthly."),
    ("Roofer email list", "500 contacts."),
    ("Done-for-you review replies", "We write them."),
    ("Follow-up scripts", "Guaranteed to double your leads."),
    ("Spicy pack", "Nude pictures."),
])
def test_what_gumroad_prohibits_is_refused(tmp_path, name, description):
    with pytest.raises(G.GumroadError, match="prohibited"):
        G.add(tmp_path, name, doc(tmp_path), "5", description, OWNER)


def test_documents_only_never_the_creators_pictures(tmp_path):
    with pytest.raises(G.GumroadError, match="documents only"):
        G.add(tmp_path, "Pack", doc(tmp_path, "a.png"), "5", "Pictures.", OWNER)
    media = tmp_path / "artifacts" / "media"
    media.mkdir(parents=True)
    with pytest.raises(G.GumroadError, match="never sold"):
        G.add(tmp_path, "Pack", doc(media, "a.pdf"), "5", "A file.", OWNER)


def test_connected_only_after_real_answers(tmp_path):
    assert G.status(tmp_path)["connected"] is False
    assert G.sync_if_due(tmp_path, G.GumroadClient(FakeGumroad(), "tok")) is None
    bad = G.check(tmp_path, G.GumroadClient(FakeGumroad(fail_on="/v2/sales"), "tok"))
    assert bad["connected"] is False and "500" in bad["error"]
    ok = G.check(tmp_path, G.GumroadClient(FakeGumroad(), "tok"))
    assert ok["connected"] is True and ok["account"] == "Owner"


def sale(sid, **kw):
    return {"id": sid, "created_at": "2026-12-14T10:00:00Z", "price": 1900,
            "gumroad_fee": 240, "currency": "usd", "paid": True, **kw}


def test_each_sale_and_refund_goes_into_the_ledger_once(tmp_path):
    pages = [{"success": True, "next_page_key": "1",
              "sales": [sale("s1", processor_fee_cents=85), sale("eur", currency="eur")]},
             {"success": True, "sales": [sale("s2", paid=False)]}]
    client = G.GumroadClient(FakeGumroad(pages), "tok")
    out = G.sync_sales(tmp_path, client)
    assert out == {**out, "new_rows": 1, "not_usd": 1, "not_paid_yet": 1}
    rows = Ledger(tmp_path).revenue.all()
    assert [(r["factory"], r["customer_ref"]) for r in rows] == [("gumroad", "s1")]
    assert round(received_usd(rows[0]), 2) == 15.75            # 19.00 - 2.40 - 0.85
    assert G.sync_sales(tmp_path, client)["new_rows"] == 0      # once
    pages[0]["sales"][0]["buyer_presentment"] = {"currency": "usd", "refunded_cents": 900}
    assert G.sync_sales(tmp_path, client)["new_rows"] == 1
    pages[0]["sales"][0]["chargedback"] = True                  # the rest comes back too
    G.sync_sales(tmp_path, client)
    G.sync_sales(tmp_path, client)
    rows = Ledger(tmp_path).revenue.all()
    assert [(r["gross_usd"], r["refund"]) for r in rows] == [(19.0, False), (9.0, True),
                                                             (10.0, True)]


def test_a_lost_answer_after_gumroad_made_it_never_lists_it_twice(tmp_path):
    # The laptop's hotspot drops often (2026-12-20): Gumroad may create the product and the
    # answer never arrive. The next Accept finds it instead of creating a second one.
    r = G.add(tmp_path, "Missed-call follow-up scripts", doc(tmp_path), "19", "Ten.", OWNER)
    fake = FakeGumroad(lose_answer=True)
    with pytest.raises(TimeoutError):
        G.publish(tmp_path, r["id"], G.GumroadClient(fake, "tok"), OWNER)
    assert [w["status"] for w in G.waiting(tmp_path)] == ["creating"]      # asked again
    out = G.publish(tmp_path, r["id"], G.GumroadClient(fake, "tok"), OWNER)
    assert out["status"] == "listed" and out["product_id"] == "P1"
    assert fake.paths("POST").count("api.gumroad.com/v2/products") == 1 and len(fake.made) == 1


def test_a_file_changed_after_the_owner_added_it_is_not_uploaded(tmp_path):
    f = doc(tmp_path)
    r = G.add(tmp_path, "Review reply templates", f, "12", "Twenty replies.", OWNER)
    f.write_bytes(b"%PDF-1.4 something else")
    fake = FakeGumroad()
    with pytest.raises(G.GumroadError, match="changed or is gone"):
        G.publish(tmp_path, r["id"], G.GumroadClient(fake, "tok"), OWNER)
    assert fake.calls == []


def test_a_sync_cut_short_never_counts_a_sale_twice(tmp_path, monkeypatch):
    pages = [{"success": True, "sales": [sale("s1"), sale("s2")]}]
    client = G.GumroadClient(FakeGumroad(pages), "tok")
    real, n = Ledger.sale, []

    def crash_on_second(self, *a, **kw):
        n.append(1)
        if len(n) == 2:
            raise OSError("power cut")
        return real(self, *a, **kw)
    monkeypatch.setattr(Ledger, "sale", crash_on_second)
    with pytest.raises(OSError):
        G.sync_sales(tmp_path, client)
    monkeypatch.setattr(Ledger, "sale", real)
    G.status(tmp_path)
    (tmp_path / "gumroad" / "check.json").write_text('{"connected": true}')
    G.sync_if_due(tmp_path, client)                     # due: the cut-short sync left no time
    refs = [r["customer_ref"] for r in Ledger(tmp_path).revenue.all()]
    assert sorted(refs) == ["s1", "s2"]


def test_the_card_in_jarvis_lists_it_on_a_click_and_not_now_asks_later(tmp_path, monkeypatch):
    from bau.assistant import Assistant
    fake = FakeGumroad()
    monkeypatch.setattr(G, "Http", lambda: fake)
    monkeypatch.setattr(G, "access_token", lambda: "tok")
    a = G.add(tmp_path, "Follow-up scripts", doc(tmp_path), "19", "Ten scripts.", OWNER)
    b = G.add(tmp_path, "Reply templates", doc(tmp_path, "r.pdf"), "9", "Twenty.", OWNER)
    j = Assistant(tmp_path)
    cards = {c["summary"].split(",")[0]: c for c in j.setup_waiting()
             if c["tool"] == "gumroad_publish"}
    assert set(cards) == {"Digital product: Follow-up scripts",
                          "Digital product: Reply templates"}
    card = cards["Digital product: Follow-up scripts"]
    assert not card["voice"] and fake.calls == []                 # a click, nothing sent yet
    out = j.confirm(card["id"], True, OWNER)
    assert out["done"] and "Listed on Gumroad" in out["result"]["said"], out
    j.confirm(cards["Digital product: Reply templates"]["id"], False, OWNER)
    assert not any(c["tool"] == "gumroad_publish" for c in j.setup_waiting())
    assert {r["id"]: r["status"] for r in G.products(tmp_path)} == {a["id"]: "listed",
                                                                    b["id"]: "ready"}
