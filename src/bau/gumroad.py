"""Gumroad: digital products (`bau gumroad`, the owner's ask 2026-12-14: "build the digital
products channel next").

The owner sells finished files (checklists, templates, workbooks) on his own Gumroad account.
BAU lists a product he added, with his price, only on his Accept, and puts each sale into the
ledger once.

Facts read on gumroad.com on 2026-12-14 (https://gumroad.com/api/, /prohibited, /pricing);
checked again 2026-12-20 against the API page's own source (github.com/antiwork/gumroad, MIT,
app/javascript/components/ApiDocumentation/Endpoints: Products, Files, Sales) and /prohibited
(revised 2026-09-16) and /pricing:
- Auth: register an OAuth application (gumroad.com/settings/advanced, application form); on
  the application page "Generate access token" gives the token used with the API. Sent here as
  `Authorization: Bearer` (the page shows it for custom HTML pages; its curl examples send
  `access_token=` in the form). Scopes include account, edit_products and view_sales.
- Errors: 400, 401 (no valid token), 402 (valid parameters, request failed), 404, 429 (wait
  Retry-After seconds), 5xx; the body is {"success": false, "message": ...}. 1500 requests a
  minute per token.
- GET /v2/user: the account (name, id, url).
- POST /v2/products: "published immediately unless you pass draft=true or published=false. If
  publishing is blocked (for example, your email address is not confirmed or no payout method
  is set up), the product is saved as a draft and the response includes a warning"; publish it
  later with PUT /v2/products/:id/enable. native_type "digital" (default); name and price (in
  cents) required; description is HTML; files as files[][url]. Needs edit_products or account.
- Files: POST /v2/files/presign (filename, file_size, at most 20 GB) answers upload_id, key,
  file_url and parts (part_number, presigned_url; 100 MB a part, each URL expires after 900
  seconds); PUT each part's bytes to its URL and keep the ETag header; POST /v2/files/complete
  (upload_id, key, parts[][part_number], parts[][etag]) answers file_url. "Don't retry this
  call. The upload_id works only once": a lost answer means a fresh presign. The attach step
  "rejects URLs that don't start with your seller prefix".
- GET /v2/sales: "all of the successful sales", after / before (YYYY-MM-DD), page_key, up to
  100 a page, next_page_key. A sale: id, created_at, product_id, product_name, price (cents),
  gumroad_fee (cents), processor_fee_cents (PayPal and Stripe Connect sales), currency,
  paid ("Whether payment was collected"), partially_refunded, chargedback, disputed,
  dispute_won, and buyer_presentment.refunded_cents (buyer currency). Needs view_sales.
- Prohibited (last revised September 16, 2026): among 56 items, AI services ("selling access
  to AI tools, chatbots, image or content generation services ... fulfilled outside of
  Gumroad"), bulk marketing tools and mailing lists, consulting firms, deceptive marketing,
  services ("get rich quick" schemes, business opportunities ...) and sexually oriented or
  pornographic content. So the business's services are paid through PayPal, never here, and
  the creator's content stays on Fanvue.
- Fees: 10% + $0.50 a sale through the seller's profile or direct links, 30% when a new
  customer buys through Gumroad's Discover marketplace; no monthly charge; Gumroad is the
  merchant of record and handles sales tax.

Not said on those pages (unknown, so BAU does not guess): whether a fully refunded sale stays
in /v2/sales, and the minimum price. BAU counts a sale once when it is paid and in US dollars,
a refund or lost chargeback once as it appears, and leaves every other currency for the owner
to read on Gumroad.

BAU's rules on top: only the owner adds a product and sets its price; a product goes up only on
his Accept on its card in Jarvis (click only); documents only, never pictures or video; no
adult words, no AI service, no service or consulting, no mailing list, no promise of results.
What goes up is the file as the owner added it (its SHA-256, checked before the upload); a
product is marked "creating" before Gumroad is asked, so an answer lost on a dropped connection
is found on the next Accept, not listed twice; each counted sale is remembered as it is written.
Nothing here is called connected until a real request to Gumroad succeeded (`check`).
"""

from __future__ import annotations

import datetime as dt
import hashlib
import html
import json
import os
import re
import secrets
import urllib.parse
from decimal import Decimal
from pathlib import Path
from typing import Any

from .home import atomic_write_json
from .paypal import ADULT
from .tiktok import _env_file
from .youtube import Http

API = "https://api.gumroad.com/v2"
TOKEN_KEY = "GUMROAD_ACCESS_TOKEN"
MAX_FILE = 20 * 1024 ** 3
PART = 100 * 1024 ** 2
DOCUMENTS = (".pdf", ".docx", ".xlsx", ".pptx", ".csv", ".txt", ".md", ".epub", ".zip")
SYNC_EVERY_S = 3600
SYNC_DAYS = 30
FEES = ("Gumroad keeps 10% + $0.50 of a sale through your own link, 30% of a sale through "
        "its Discover marketplace (gumroad.com/pricing, read 2026-12-14).")

# Gumroad's prohibited list (gumroad.com/prohibited, revised 2026-09-16), the items a BAU
# product could touch, by number there.
PROHIBITED = {
    "2 AI services": re.compile(
        r"\bchat ?bots?\b|\b(ai|gpt|llm)[- ](tools?|services?|access|subscriptions?|"
        r"generator|generation)\b|\baccess to\b.{0,25}\b(ai|gpt|llm|model)\b", re.I),
    "9/35 bulk marketing tools, mailing lists": re.compile(
        r"\b(mailing|email|e-mail|lead|leads|contact) lists?\b|\bbulk (email|e-mail|sms)\b",
        re.I),
    "16/47 consulting and services": re.compile(
        r"\bdone[- ]for[- ]you\b|\bconsult(ing|ation|ancy)\b|\bwe will (do|build|set up|"
        r"run|manage)\b|\bbusiness opportunit\w*|\bget rich\b", re.I),
    "22 deceptive marketing": re.compile(
        r"\bguarantee\w*|\brisk[- ]free\b|\bpassive income\b|\bmake \$\d", re.I),
    "48 sexually oriented content": ADULT,
}


class GumroadError(RuntimeError):
    pass


def _dir(home: Path) -> Path:
    return home / "gumroad"


def _now() -> str:
    return dt.datetime.now(dt.UTC).isoformat(timespec="seconds")


def _human(by: str) -> None:
    if not by.startswith("human:"):
        raise PermissionError("only the owner does this")


def access_token(env_file: Path = Path("/etc/bau/platforms.env")) -> str:
    token = {**_env_file(env_file), **os.environ}.get(TOKEN_KEY)
    if not token:
        raise GumroadError("Gumroad's access token is not on this computer: make an "
                           "application at gumroad.com/settings/advanced, press Generate "
                           f"access token (docs/GUMROAD.md), then sudo bau keys set {TOKEN_KEY}")
    return token


def allowed(*texts: str) -> None:
    """Refuse what Gumroad's prohibited list or BAU's own rules keep off a product."""
    for t in texts:
        for item, rx in PROHIBITED.items():
            m = t and rx.search(t)
            if m:
                raise GumroadError(f"Gumroad's prohibited list, item {item}: {m.group(0)!r} in "
                                   f"{t[:60]!r} (gumroad.com/prohibited)")


def cents(price: Any) -> int:
    d = Decimal(str(price)).quantize(Decimal("0.01"))
    if d <= 0:
        raise GumroadError("a price must be more than 0")
    return int(d * 100)


class GumroadClient:
    def __init__(self, http: Any = None, token: str | None = None):
        self.http = http or Http()
        self._token = token

    @property
    def token(self) -> str:
        if self._token is None:
            self._token = access_token()
        return self._token

    def call(self, method: str, path: str, form: list[tuple[str, str]] | None = None,
             query: dict[str, str] | None = None) -> dict[str, Any]:
        url = API + path + ("?" + urllib.parse.urlencode(query) if query else "")
        headers = {"Authorization": f"Bearer {self.token}", "Accept": "application/json"}
        body = None
        if form is not None:
            headers["Content-Type"] = "application/x-www-form-urlencoded"
            body = urllib.parse.urlencode(form).encode()
        status, hdrs, raw = self.http.request(method, url, headers, body, timeout=120)
        try:
            data = json.loads(raw or b"{}")
        except ValueError:
            data = {}
        if status == 429:
            raise GumroadError(f"Gumroad says wait {hdrs.get('retry-after', 'a minute')} "
                               "seconds (rate limit), then try again")
        if status != 200 or not data.get("success"):
            raise GumroadError(f"Gumroad answered {status}: {data.get('message') or ''}"
                               .rstrip(": "))
        return data

    def user(self) -> dict[str, Any]:
        return self.call("GET", "/user").get("user") or {}

    def sales(self, after: str, page_key: str = "") -> dict[str, Any]:
        q = {"after": after, **({"page_key": page_key} if page_key else {})}
        return self.call("GET", "/sales", query=q)

    def upload(self, path: Path) -> str:
        """Presign, PUT each part, complete; answers the file_url."""
        size = path.stat().st_size
        pre = self.call("POST", "/files/presign", [("filename", path.name),
                                                   ("file_size", str(size))])
        done: list[tuple[str, str]] = []
        with path.open("rb") as f:
            for part in sorted(pre["parts"], key=lambda p: p["part_number"]):
                status, hdrs, _ = self.http.request("PUT", part["presigned_url"], {},
                                                    f.read(PART), timeout=900)
                if status != 200 or not hdrs.get("etag"):
                    raise GumroadError(f"the file's part {part['part_number']} did not upload "
                                       f"({status})")
                done += [("parts[][part_number]", str(part["part_number"])),
                         ("parts[][etag]", hdrs["etag"])]
        out = self.call("POST", "/files/complete", [("upload_id", pre["upload_id"]),
                                                    ("key", pre["key"]), *done])
        return out["file_url"]

    def create_product(self, name: str, price_cents: int, description: str,
                       file_url: str) -> dict[str, Any]:
        return self.call("POST", "/products", [
            ("native_type", "digital"), ("name", name), ("price", str(price_cents)),
            ("description", description), ("files[][url]", file_url)])

    def enable(self, product_id: str) -> dict[str, Any]:
        return self.call("PUT", f"/products/{urllib.parse.quote(product_id, safe='')}/enable")


# ------------------------------------------------------------------ the owner's products


def _products(home: Path) -> Path:
    return _dir(home) / "products.json"


def products(home: Path) -> list[dict[str, Any]]:
    try:
        return json.loads(_products(home).read_text())
    except (OSError, ValueError):
        return []


def _save(home: Path, rows: list[dict[str, Any]]) -> None:
    _dir(home).mkdir(parents=True, exist_ok=True)
    atomic_write_json(_products(home), rows)


def _get(rows: list[dict[str, Any]], pid: str) -> dict[str, Any]:
    for r in rows:
        if r["id"] == pid:
            return r
    raise GumroadError(f"no product {pid!r} (bau gumroad products lists them)")


def add(home: Path, name: str, file: Path, price: Any, description: str,
        by: str) -> dict[str, Any]:
    """The owner adds a finished file with his price; it waits for his Accept in Jarvis."""
    _human(by)
    name, description = name.strip(), description.strip()
    if not name or not description:
        raise GumroadError("a product needs a name and a description")
    allowed(name, description, file.name)
    file = file.expanduser().resolve()
    if not file.is_file():
        raise GumroadError(f"no file at {file}")
    if file.suffix.lower() not in DOCUMENTS:
        raise GumroadError(f"documents only ({', '.join(DOCUMENTS)}): never pictures or video")
    if "artifacts/media" in file.as_posix():
        raise GumroadError("the creator's media is never sold here")
    size = file.stat().st_size
    if not 0 < size <= MAX_FILE:
        raise GumroadError("the file is empty or over Gumroad's 20 GB")
    rows = products(home)
    row = {"id": "gp_" + secrets.token_hex(4), "name": name, "description": description,
           "price_cents": cents(price), "file": str(file), "bytes": size,
           "sha256": _sha256(file), "status": "ready",
           "added_at": _now(), "added_by": by}
    rows.append(row)
    _save(home, rows)
    return row


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def waiting(home: Path) -> list[dict[str, Any]]:
    """Products whose card is due: ready to go up, or a draft Gumroad would not publish."""
    return [r for r in products(home) if r["status"] in ("ready", "draft", "creating")]


def card_text(r: dict[str, Any]) -> str:
    head = (f"Digital product: {r['name']}, ${r['price_cents'] / 100:.2f}.\n{r['description']}"
            f"\nThe file: {r['file']}\n{FEES}\n\n")
    if r["status"] == "draft":
        return (head + f"It is on Gumroad as a draft: {r.get('warning') or 'not published'}."
                "\nFix that on Gumroad first. Accept: publish it. Not now: asked again later.")
    return (head + "Accept: the file goes up and the product is listed on your Gumroad "
            "(anyone with the link can buy it). Not now: asked again later.")


def publish(home: Path, pid: str, client: GumroadClient, by: str) -> dict[str, Any]:
    """On the owner's Accept: upload, create, or enable a draft; each step kept so a retry
    never lists the product twice."""
    _human(by)
    rows = products(home)
    r = _get(rows, pid)
    if r["status"] == "listed":
        return r
    allowed(r["name"], r["description"])
    if not r.get("product_id"):
        if not r.get("file_url"):
            # What goes up is the file the owner added, byte for byte, or nothing.
            f = Path(r["file"])
            if not f.is_file() or (r.get("sha256") and _sha256(f) != r["sha256"]):
                raise GumroadError(f"{f} changed or is gone since you added it: add it again "
                                   "with bau gumroad add, so you see what you approve")
            r["file_url"] = client.upload(f)
            _save(home, rows)
        p = _already_made(client, r) if r["status"] == "creating" else None
        out: dict[str, Any] = {"product": p} if p else {}
        if not p:
            # Saved before the call: if the answer is lost (the laptop's connection drops),
            # the next Accept looks the product up instead of listing it a second time.
            r["status"] = "creating"
            _save(home, rows)
            desc = "<p>" + html.escape(r["description"]).replace("\n", "<br>") + "</p>"
            out = client.create_product(r["name"], r["price_cents"], desc, r["file_url"])
            p = out.get("product") or {}
        r["product_id"] = p.get("id", "")
        r["url"] = p.get("short_url") or p.get("url") or ""
        r["warning"] = out.get("warning", "")
        r["status"] = "draft" if r["warning"] or p.get("published") is False else "listed"
    else:
        p = client.enable(r["product_id"]).get("product") or {}
        r["url"] = p.get("short_url") or r.get("url", "")
        r["warning"] = ""
        r["status"] = "listed" if p.get("published", True) else "draft"
    r["decided_by"], r["decided_at"] = by, _now()
    _save(home, rows)
    return r


def _already_made(client: GumroadClient, r: dict[str, Any]) -> dict[str, Any] | None:
    """A product an earlier try created before its answer was lost: same name and price."""
    for p in client.call("GET", "/products").get("products") or []:
        if p.get("name") == r["name"] and int(p.get("price") or -1) == r["price_cents"]:
            return p
    return None


# ------------------------------------------------------------------ connected, and sales


def check(home: Path, client: GumroadClient | None = None) -> dict[str, Any]:
    """Real requests only: the account and one page of sales (needs view_sales)."""
    client = client or GumroadClient()
    rec: dict[str, Any] = {"checked_at": _now()}
    try:
        u = client.user()
        client.sales((dt.date.today() - dt.timedelta(days=1)).isoformat())
        rec.update(connected=True, account=u.get("name") or u.get("id") or "")
    except GumroadError as e:
        rec.update(connected=False, error=str(e))
    _dir(home).mkdir(parents=True, exist_ok=True)
    atomic_write_json(_dir(home) / "check.json", rec)
    return rec


def status(home: Path) -> dict[str, Any]:
    try:
        return json.loads((_dir(home) / "check.json").read_text())
    except (OSError, ValueError):
        return {"connected": False, "checked_at": None}


def sync_sales(home: Path, client: GumroadClient, today: dt.date | None = None,
               days: int = SYNC_DAYS) -> dict[str, Any]:
    """Each paid US-dollar sale once into economics/revenue.jsonl with Gumroad's and the
    processor's fees; a refund or a lost chargeback once as it appears."""
    from .economics import Ledger
    today = today or dt.date.today()
    seen_path = _dir(home) / "seen.json"
    try:
        seen = json.loads(seen_path.read_text())
    except (OSError, ValueError):
        seen = {}
    sold: set[str] = set(seen.get("sold", []))
    refunded: dict[str, int] = dict(seen.get("refunded", {}))
    ledger, added, other, unpaid = Ledger(home), 0, 0, 0
    _dir(home).mkdir(parents=True, exist_ok=True)

    def remember() -> None:      # after every ledger row: a crash never counts a sale twice
        atomic_write_json(seen_path, {"sold": sorted(sold), "refunded": refunded,
                                      "synced_at": seen.get("synced_at")})
    after, key = (today - dt.timedelta(days=days)).isoformat(), ""
    while True:
        page = client.sales(after, key)
        for s in page.get("sales") or []:
            sid = str(s.get("id") or "")
            if not sid:
                continue
            if str(s.get("currency") or "usd").lower() != "usd":
                other += sid not in sold
                continue
            when = _when(s.get("created_at"))
            price = int(s.get("price") or 0)
            if sid not in sold:
                if s.get("paid") is False:
                    unpaid += 1
                    continue
                ledger.sale(price / 100, factory="gumroad", customer_ref=sid,
                            platform_fee=int(s.get("gumroad_fee") or 0) / 100,
                            payment_fee=int(s.get("processor_fee_cents") or 0) / 100, when=when)
                sold.add(sid)
                remember()
                added += 1
            lost = s.get("chargedback") or (s.get("disputed") and not s.get("dispute_won"))
            back = price if lost else int((s.get("buyer_presentment") or {})
                                          .get("refunded_cents") or 0)
            back = min(back, price)
            if back > refunded.get(sid, 0):
                ledger.sale((back - refunded.get(sid, 0)) / 100, factory="gumroad",
                            customer_ref=sid, refund=True)
                refunded[sid] = back
                remember()
                added += 1
        key = page.get("next_page_key") or ""
        if not key:
            break
    rec = {"sold": sorted(sold), "refunded": refunded, "synced_at": _now()}
    atomic_write_json(seen_path, rec)
    return {"new_rows": added, "not_usd": other, "not_paid_yet": unpaid,
            "synced_at": rec["synced_at"]}


def sync_if_due(home: Path, client: GumroadClient | None = None) -> dict[str, Any] | None:
    """At most once an hour, and only after a check found Gumroad connected."""
    if not status(home).get("connected"):
        return None
    try:
        last = dt.datetime.fromisoformat(
            json.loads((_dir(home) / "seen.json").read_text())["synced_at"])
        if (dt.datetime.now(dt.UTC) - last).total_seconds() < SYNC_EVERY_S:
            return None
    except (OSError, ValueError, KeyError, TypeError):    # TypeError: a sync cut short
        pass
    return sync_sales(home, client or GumroadClient())


def _when(s: Any) -> dt.datetime | None:
    try:
        return dt.datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    except ValueError:
        return None
