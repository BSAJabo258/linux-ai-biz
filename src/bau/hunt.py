"""The prospect hunt (`bau hunt`, the owner, 2026-12-25: "make Jarvis able to do the best money
method extremely well, think like a human/computer hybrid").

The services (`services.OFFERS`) were ready to sell with no one to sell to: the researcher's
agent job that should find prospects failed 29 times (no network, busy free models, step
limits). So the finding is done here by plain code, and the judging and the sending stay
with people.

The computer side, every run:
  1. search the private search on this computer for one trade in one of the owner's cities;
  2. skip directories and sites already seen or already on the list (dedupe by domain);
  3. read each business's own home page, and its contact or booking page, read-only;
  4. look for signs of lost customers in the page itself: no way to ask for an estimate,
     no online booking, no chat, no stated reply time, no answers to common questions;
  5. keep the sentence of the page that proves each sign, with the page, the time and a hash;
  6. score it 0-100 with the formula below, and queue it for the owner when the evidence is
     worth his time (a missing form, or two signs: MIN_EVIDENCE).

The human side: the owner reads the queue and keeps (`bau hunt keep`) or drops each one with
a reason; only a kept one reaches the prospect list. `bau hunt pitch` writes a short message
from the facts saved (a template, or the boss model checked against those facts); the owner
sends it himself, and `bau prospects set` records what happened. Wins and losses feed the
score's history part, so trades that buy rise.

What it never does: keep an email address or phone number (`prospects.CONTACT`), contact
anyone, spend money (the private search and page reads are free), or let a model read a page:
the signs are found by code, so nothing on a page can steer anything.

The score, every part shown with the prospect:
  value    0-30  what one customer is worth to that trade: 10 points per tenfold from $50
  evidence 0-30  the signs found, by weight, capped at 30
  fit      0-15  10 when two or more signs point at the same offer (5 for one), +5 when the
                 owner has priced that offer
  reach    0-10  10 when the business has its own contact page to write through, else 5
  history  0-15  15 x (wins + 1) / (contacted + 2) for that trade: 7.5 before any result
"""

from __future__ import annotations

import datetime as dt
import hashlib
import html
import json
import math
import re
import secrets
import time
import urllib.parse
from collections.abc import Callable
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

from .home import atomic_write_json

# What one new customer is roughly worth to each trade, in dollars: a first job plus the
# usual repeat work. Only an order of magnitude matters to the score (10 points per tenfold).
TRADES: dict[str, int] = {
    "plumber": 600, "electrician": 500, "hvac": 1200, "roofer": 9000, "landscaper": 1500,
    "house cleaning": 1500, "pest control": 600, "garage door repair": 700,
    "moving company": 1500, "remodeling contractor": 15000, "auto repair": 500,
    "dentist": 3000, "chiropractor": 2000, "med spa": 2500, "personal injury lawyer": 4000,
    "veterinarian": 1500, "painting contractor": 4000, "flooring contractor": 5000,
    "pool service": 1800, "tree service": 1200, "locksmith": 250, "appliance repair": 300,
    # Hospitality and property services (the owner, 2026-12-25: the hospitality network):
    # businesses with public sites, never individual hosts.
    "property management company": 3000, "short-term rental management": 3000,
    "commercial cleaning": 3000, "laundry service": 1000, "boutique hotel": 3000,
}

# Sites that list businesses rather than being one, news and review sites, and national
# chains: a lead must be a local business's own site.
DIRECTORIES = (
    "yelp.com", "angi.com", "angieslist.com", "homeadvisor.com", "thumbtack.com", "bbb.org",
    "facebook.com", "instagram.com", "linkedin.com", "twitter.com", "x.com", "tiktok.com",
    "youtube.com", "reddit.com", "nextdoor.com", "yellowpages.com", "google.com",
    "mapquest.com", "houzz.com", "porch.com", "manta.com", "wikipedia.org", "indeed.com",
    "glassdoor.com", "chamberofcommerce.com", "expertise.com", "threebestrated.com",
    "bark.com", "networx.com", "superpages.com", "citysearch.com", "foursquare.com",
    "tripadvisor.com", "groupon.com", "craigslist.org", "zillow.com", "healthgrades.com",
    "zocdoc.com", "avvo.com", "justia.com", "findlaw.com", "lawyers.com", "martindale.com",
    "birdeye.com", "podium.com", "apple.com", "bing.com", "amazon.com", "upwork.com",
    "fiverr.com", "forbes.com", "nerdwallet.com", "consumeraffairs.com", "statesman.com",
    "patch.com", "medium.com", "quora.com", "pinterest.com", "bestprosintown.com",
    "fixr.com", "homeguide.com", "buildzoom.com", "trustpilot.com", "mrrooter.com",
    "rotorooter.com", "angi.ca", "homedepot.com", "lowes.com",
    # booking sites and national hospitality companies (the hospitality trades, 2026-12-25)
    "booking.com", "expedia.com", "hotels.com", "kayak.com", "trivago.com", "airbnb.com",
    "vrbo.com", "tablethotels.com", "tripadvisor.com", "priceline.com", "agoda.com",
    "evolve.com", "theblueground.com", "vacasa.com", "sonder.com", "ash.world",
    "marriott.com", "hilton.com", "hyatt.com", "ihg.com", "choicehotels.com",
    "wyndhamhotels.com", "bestwestern.com",
)
# Forms that load by script, and buttons that lead to one: either means a visitor can ask.
FORM_EMBED = re.compile(r"hsforms|hbspt\.forms|jotform|typeform|wufoo|gravityforms|gform_|"
                        r"wpforms|wpcf7|formstack|cognitoforms|ninja-forms|forminator|"
                        r"leadconnectorhq|msgsndr|formsite|123formbuilder|getform\.io|"
                        r"formspree|elementor-form|netlify-form|data-netlify", re.I)

BOOKING = re.compile(
    r"calendly\.com|housecallpro|getjobber|jobber\.com|servicetitan|squareup\.com/appointments|"
    r"acuityscheduling|setmore|booksy|vagaro|schedulicity|zocdoc|localmed|nexhealth|"
    r"book(?:ing)?[ -]?online|schedule[ -]?online|online[ -]?booking|"
    r"(?:book|schedule|request) (?:a|an|your)\b[\w -]{0,25}?(?:inspection|estimate|appointment|"
    r"consultation|service|visit|quote)|get (?:a|an|your) (?:free )?(?:quote|estimate|"
    r"inspection)", re.I)
CHAT = re.compile(r"tawk\.to|intercom|drift\.com|livechat|crisp\.chat|tidio|"
                  r"hs-scripts\.com|zopim|zendesk|podium|birdeye|smith\.ai|ruby\.com|"
                  r"chat with us|live chat|text us", re.I)
REPLY_TIME = re.compile(r"(?:within|in under|in less than)\s+(?:\d+|one|two|24|48)\s*"
                        r"(?:business\s+)?(?:minutes?|hours?|hrs?|days?)|same[- ]day "
                        r"(?:response|reply)|respond (?:promptly|quickly|within)", re.I)
FAQ = re.compile(r"\bfaqs?\b|frequently asked|common questions", re.I)
CONTACTISH = re.compile(r"contact|estimate|quote|book|schedule|appointment|request", re.I)
YEAR = re.compile(r"(?:©|&copy;|copyright)\s*(?:\d{4}\s*[-–]\s*)?(20\d\d)", re.I)

# Each sign: which offer fixes it, its weight in the evidence score, and the plain sentence.
SIGNS: dict[str, tuple[str, int, str]] = {
    "no_form": ("lead_recovery", 20, "the site has no form to ask for an estimate or a "
                "callback, so an after-hours visitor can only call or leave"),
    "no_reply_time": ("lead_recovery", 8, "the contact form does not say when anyone will "
                      "answer"),
    "no_booking": ("receptionist", 10, "there is no way to book or request an appointment "
                   "online"),
    "no_chat": ("receptionist", 6, "there is no chat or text option for quick questions"),
    "no_faq": ("receptionist", 6, "there are no answers to common questions (no FAQ)"),
    "stale": ("lead_recovery", 5, "the site has not been updated since {year}"),
}
OFFER_ORDER = ("lead_recovery", "receptionist")
GUARANTEE = re.compile(r"guarantee|double|triple|skyrocket|will earn|will make you|\d+\s*%|"
                       r"\bROI\b|risk[- ]free", re.I)
MIN_EVIDENCE = 12       # one weak sign (no chat alone) is not worth the owner's time
MAX_SITES = 8
EVERY_HOURS = 6


def _trade_words(trade: str) -> re.Pattern[str]:
    """The words a site about this trade uses ("plumber" -> plumb, "hvac" -> hvac, heating)."""
    extra = {"hvac": ["heating", "cooling", "air condition"], "roofer": ["roof"],
             "dentist": ["dental"], "veterinarian": ["vet", "animal"],
             "personal injury lawyer": ["injury", "attorney", "law"],
             "med spa": ["spa", "aesthetic"], "auto repair": ["auto", "mechanic"],
             "moving company": ["moving", "movers"], "house cleaning": ["cleaning", "maid"],
             "landscaper": ["landscap", "lawn"], "electrician": ["electric"]}
    own = {"property management company": ["property manag", "rental"],
           "short-term rental management": ["short-term rental", "short term rental",
                                            "vacation rental", "airbnb", "str "],
           "commercial cleaning": ["cleaning", "janitorial"],
           "laundry service": ["laundry", "linen", "wash"],
           "boutique hotel": ["hotel", "inn", "suites", "rooms"]}
    words = own.get(trade) or [trade.split()[0][:5]] + extra.get(trade, [])
    return re.compile("|".join(re.escape(w) for w in words), re.I)


# Not a small local business that buys a one-time service (the owner, 2026-12-25: "tighten
# the filter for insurers and unions"): unions, insurers, associations, nonprofits and
# clinics, and companies with many locations. Read from the site's own title and first words.
INSTITUTION = re.compile(
    r"\blocal (?:union )?\d{1,4}\b|\b(?:labor|trade|workers'?) union\b|union members|"
    r"brotherhood of|apprenticeship program|member(?:s)? (?:login|portal|benefits)|"
    r"for (?:members|brokers|employers|producers)\b|insurance (?:plans?|coverage|company|"
    r"carrier|products)|(?:dental|health) plans? for|find a (?:dentist|doctor|provider|member)|"
    r"non-?profit|501\(c\)|community health cent|federally qualified|sliding (?:fee|scale)",
    re.I)
# These words describe an institution only in its own name (a dentist's page may say "member
# of the American Dental Association"; a roofer may be in Union Lake).
TITLE_INSTITUTION = re.compile(r"\b(?:association|society|union|institute|federation|"
                               r"council|foundation|insurance)\b", re.I)
CHAIN = re.compile(r"\b\d{2,}\+? (?:locations|offices|showrooms|branches)\b|"
                   r"\ball locations\b|nationwide (?:network|locations|service)|"
                   r"serving (?:customers|homeowners) "
                   r"nationwide|find a location|locations near you|in \d{2} states|"
                   r"\bfranchis", re.I)
NEGATED = re.compile(r"\b(?:not|no|never|isn't|aren't)\b[\w ,.-]{0,25}$", re.I)


def _says(rx: re.Pattern[str], text: str) -> bool:
    """A match that the page does not deny: "we are not a national franchise" is local."""
    return any(not NEGATED.search(text[max(0, m.start() - 40):m.start()])
               for m in rx.finditer(text))


GENERIC_NAME = re.compile(r"^(?:home(?: ?page)?|welcome|index|untitled|main|"
                          r"[A-Z][\w .'-]+, [A-Z]{2})$", re.I)    # or only a city, ST


class HuntError(ValueError):
    pass


def _dir(home: Path) -> Path:
    return home / "prospects" / "hunt"


def _now() -> str:
    return dt.datetime.now(dt.UTC).isoformat(timespec="seconds")


def _read_json(p: Path, default: Any) -> Any:
    try:
        return json.loads(p.read_text())
    except (OSError, ValueError):
        return default


def _human(by: str) -> None:
    if not by.startswith("human:"):
        raise PermissionError("only the owner chooses where and what the hunt looks for")


def settings(home: Path) -> dict[str, Any]:
    return _read_json(_dir(home) / "settings.json", {"cities": [], "trades": [], "on": False})


def setup(home: Path, by: str, cities: list[str] | None = None,
          trades: list[str] | None = None, on: bool | None = None) -> dict[str, Any]:
    """The owner's choice of cities and trades, and whether the autopilot hunts."""
    _human(by)
    s = settings(home)
    if cities is not None:
        clean = [" ".join(c.split())[:60] for c in cities if c.strip()]
        if not clean:
            raise HuntError("name at least one city, like \"Austin, TX\"")
        s["cities"] = clean[:10]
    if trades is not None:
        bad = [t for t in trades if t not in TRADES]
        if bad:
            raise HuntError(f"unknown trade {bad[0]!r}; have {', '.join(TRADES)}")
        s["trades"] = list(dict.fromkeys(trades))
    if on is not None:
        if on and not s["cities"]:
            raise HuntError("choose a city first: bau hunt setup --city \"Austin, TX\"")
        s["on"] = on
    s["by"], s["at"] = by, _now()
    atomic_write_json(_dir(home) / "settings.json", s)
    return s


def candidates(home: Path, status: str | None = "new") -> list[dict[str, Any]]:
    rows = _read_json(_dir(home) / "candidates.json", [])
    rows = [r for r in rows if status is None or r["status"] == status]
    return sorted(rows, key=lambda r: -r["score"])


def _save_candidates(home: Path, rows: list[dict[str, Any]]) -> None:
    atomic_write_json(_dir(home) / "candidates.json", rows)


def _domain(url: str) -> str:
    return (urllib.parse.urlsplit(url).hostname or "").lower().removeprefix("www.")


def _is_directory(host: str) -> bool:
    """Whole domain names only: "bing.com" must not match "plumbing.com"."""
    return any(host == d or host.endswith("." + d) for d in DIRECTORIES) or \
        host.endswith((".gov", ".edu", ".org")) or ".google." in f".{host}" or \
        host.startswith(("visit", "explore"))       # city tourism bureaus


# ------------------------------------------------------------------ reading one site
class _Page(HTMLParser):
    """Forms with fields, links with their words, the site's own name."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.forms = 0
        self.fields = 0
        self.in_form = False
        self.links: list[tuple[str, str]] = []
        self.site_name = ""
        self.logos: list[str] = []     # the words on the site's logo (its alt text)
        self._href: str | None = None
        self._words: list[str] = []

    def handle_starttag(self, tag, attrs):
        a = {k: v or "" for k, v in attrs}
        if tag == "form":
            self.in_form = True
            self.forms += 1
        elif tag in ("input", "textarea", "select") and self.in_form and \
                a.get("type", "text").lower() not in ("hidden", "submit", "button", "search"):
            self.fields += 1
        elif tag == "a" and a.get("href"):
            self._href, self._words = a["href"], []
        elif tag == "meta" and a.get("property") == "og:site_name":
            self.site_name = a.get("content", "")[:120]
        elif tag == "img" and "logo" in f"{a.get('alt', '')} {a.get('src', '')}".lower() \
                and a.get("alt", "").strip() and len(self.logos) < 10:
            self.logos.append(a["alt"][:120])

    def handle_endtag(self, tag):
        if tag == "form":
            self.in_form = False
        elif tag == "a" and self._href is not None:
            self.links.append((self._href, " ".join(" ".join(self._words).split())[:80]))
            self._href = None

    def handle_data(self, data):
        if self._href is not None:
            self._words.append(data)


def _parse(html: str) -> _Page:
    p = _Page()
    try:
        p.feed(html)
    except Exception:  # noqa: BLE001 - a broken page still gives what was parsed
        pass
    return p


def _contact_link(base: str, page: _Page) -> str | None:
    host = _domain(base)
    for href, words in page.links:
        url = urllib.parse.urljoin(base, href)
        if _domain(url) == host and url.startswith("https://") and \
                CONTACTISH.search(f"{href} {words}") and url.rstrip("/") != base.rstrip("/"):
            return url.split("#")[0]
    return None


def _quote(text: str, pattern: re.Pattern[str] | None = None, n: int = 160) -> str:
    """A short piece of the page as proof, with any address or phone number blanked."""
    from .prospects import CONTACT
    t = " ".join(text.split())
    if pattern is not None and (m := pattern.search(t)):
        t = t[max(0, m.start() - 60):m.end() + 60]
    t = re.sub(r"\S*@\S*", "[address]", t[:n])
    return CONTACT.sub("[number]", t)


def _spelled(root: str, text: str) -> str | None:
    """The words on the page that spell the domain name: "D Land Group" for dlandgroup.com,
    "Detroit Heating & Air Conditioning" for detroitheatingairconditioning.com."""
    toks = list(re.finditer(r"[^\W_]+", text))
    for i, first in enumerate(toks):
        spelled = ""
        for j in range(i, min(i + 8, len(toks))):
            if j > i and not re.fullmatch(r"[\s&'’.\-]{1,5}",
                                          text[toks[j - 1].end():toks[j].start()]):
                break
            spelled += toks[j].group().lower()
            if spelled == root:
                found = text[first.start():toks[j].end()]
                # a bare lowercase domain is a link or an address, not how the name is written
                return None if j == i and found.islower() else found
            if not root.startswith(spelled):
                break
    return None


def _name(title: str, page: _Page, host: str, text: str = "", raw: str = "") -> str:
    """The business's name, from the words that spell its domain name: a part of the title or
    the site name holding them, else those words on its logo or its page; failing that, the
    part of the title whose words make up the domain name; never a generic word like "home"
    and never an icon's label."""
    site = " ".join(html.unescape(page.site_name).split())
    title = " ".join(html.unescape(title or "").split())
    parts = [p.strip() for p in re.split(r"\s+[|\-–—:]\s+", f"{site} | {title}")
             if p.strip() and not GENERIC_NAME.match(p.strip())]
    root = re.sub(r"[^a-z0-9]", "", host.split(".")[0].lower())
    for p in sorted(parts, key=len):
        if spelled := _spelled(root, p):
            return (p if len(p) <= 60 and p.startswith(spelled) else spelled)[:120]
    found = [s for src in (*page.logos, text) if (s := _spelled(root, html.unescape(src)))]
    if not found and raw:      # a name only a script writes ("\u0026" is "&"): never a link
        found = [s for chunk in re.findall(r"[^\W_][\w\s&'’.\-]{0,80}",
                                       html.unescape(raw.replace("\\u0026", "&")))
                 if (s := _spelled(root, chunk)) and not s.islower()][:20]
    if found:      # the most capitalised way the page writes it
        return max(found, key=lambda s: sum(w[:1].isupper() for w in s.split()))[:120]

    def overlap(p: str) -> int:        # the part whose words make up the domain name
        return sum(len(w) for w in re.findall(r"[a-z0-9]+", p.lower()) if len(w) > 2
                   and w in root)
    best = max(parts, key=lambda p: (overlap(p), -len(p))) if parts else ""
    return best[:120] if len(best) >= 2 else host.split(".")[0].title()


def inspect(url: str, read: Callable[..., dict[str, Any]], year: int | None = None,
            trade: str | None = None) -> dict[str, Any] | None:
    """One business: its home page and its contact page, the signs found and their proof."""
    year = year or dt.datetime.now(dt.UTC).year
    why = "prospect hunt: does this business's own site lose customers (bau hunt)"
    try:
        home_pg = read(url, why, html=True)
    except (ValueError, OSError):
        return None
    base = home_pg["url"]
    hp = _parse(home_pg.get("html", ""))
    pages = [(home_pg, hp)]
    contact = _contact_link(base, hp)
    if contact:
        try:
            cp_ = read(contact, why, html=True)
            pages.append((cp_, _parse(cp_.get("html", ""))))
        except (ValueError, OSError):
            contact = None
    blob = " ".join(p.get("html", "") for p, _ in pages)
    text = "\n".join(p.get("text", "") for p, _ in pages)
    if trade and not _trade_words(trade).search(f"{home_pg.get('title', '')} "
                                                 f"{home_pg.get('text', '')[:3000]}"):
        return {"clean": True, "url": base, "off_trade": True}
    head = f"{home_pg.get('title', '')} {home_pg.get('text', '')[:4000]}"
    if _says(INSTITUTION, head) or _says(CHAIN, head) or \
            TITLE_INSTITUTION.search(home_pg.get("title", "")):
        return {"clean": True, "url": base, "not_local": True}
    has_form = any(pg.forms and pg.fields >= 2 for _, pg in pages) or bool(
        FORM_EMBED.search(blob))
    looked = ", ".join(urllib.parse.urlsplit(p["url"]).path or "/" for p, _ in pages)
    found: list[dict[str, Any]] = []

    def absent(what: str) -> str:
        return f"read {_domain(base)} ({looked}): no {what} found"

    def sign(code: str, page_url: str, quote: str, **fmt: Any) -> None:
        offer, weight, said = SIGNS[code]
        found.append({"code": code, "offer": offer, "weight": weight,
                      "said": said.format(**fmt), "url": page_url, "quote": quote})

    where = pages[-1][0]["url"]
    if not has_form and not BOOKING.search(blob):
        sign("no_form", where, absent("form, form service or quote/estimate button"))
    elif has_form and not REPLY_TIME.search(text):
        sign("no_reply_time", where, absent("stated reply time (like \"within 24 hours\")"))
    if not BOOKING.search(blob):
        sign("no_booking", base, absent("booking link or booking service"))
    if not CHAT.search(blob):
        sign("no_chat", base, absent("chat or text widget"))
    if not FAQ.search(blob):
        sign("no_faq", base, absent("FAQ"))
    years = [int(y) for y in YEAR.findall(blob)]
    if years and max(years) <= year - 3:
        sign("stale", base, _quote(text, YEAR), year=max(years))
    if not found:
        return {"clean": True, "url": base}
    digest = hashlib.sha256(blob.encode("utf-8", "replace")).hexdigest()
    return {"clean": False, "url": base, "contact_url": contact,
            "name": _name(home_pg.get("title", ""), hp, _domain(base),
                          home_pg.get("text", ""), home_pg.get("html", "")),
            "signals": found, "evidence": {"pages": [p["url"] for p, _ in pages],
                                           "read_at": _now(), "sha256": digest}}


# ------------------------------------------------------------------ the score
def history(home: Path) -> dict[str, dict[str, int]]:
    """Per trade: how many prospects were contacted, replied and won (the owner's record)."""
    from . import prospects
    out: dict[str, dict[str, int]] = {}
    for r in prospects.load(home):
        t = r.get("trade") or "other"
        h = out.setdefault(t, {"kept": 0, "contacted": 0, "replied": 0, "won": 0, "lost": 0})
        h["kept"] += 1
        if r["status"] in ("contacted", "replied", "won", "lost"):
            h["contacted"] += 1
        if r["status"] in ("replied", "won"):
            h["replied"] += 1
        if r["status"] in ("won", "lost"):
            h[r["status"]] += 1
    return out


def score(found: dict[str, Any], trade: str, home: Path) -> tuple[int, dict[str, float], str]:
    """The score, its parts, and the offer the signs point at."""
    from .services import prices
    worth = TRADES.get(trade, 500)
    value = min(30.0, max(0.0, 10 * math.log10(worth / 50)))
    evidence = float(min(30, sum(s["weight"] for s in found["signals"])))
    by_offer = {o: [s for s in found["signals"] if s["offer"] == o] for o in OFFER_ORDER}
    offer = max(OFFER_ORDER, key=lambda o: (sum(s["weight"] for s in by_offer[o]),
                                            -OFFER_ORDER.index(o)))
    fit = (10.0 if len(by_offer[offer]) >= 2 else 5.0) + (5.0 if prices(home).get(offer) else 0)
    reach = 10.0 if found.get("contact_url") else 5.0
    h = history(home).get(trade, {})
    hist = 15 * (h.get("won", 0) + 1) / (h.get("contacted", 0) + 2)
    parts = {"value": round(value, 1), "evidence": evidence, "fit": fit, "reach": reach,
             "history": round(hist, 1)}
    return int(round(min(100.0, sum(parts.values())))), parts, offer


# ------------------------------------------------------------------ one run
def _seen(home: Path) -> dict[str, str]:
    return _read_json(_dir(home) / "seen.json", {})


def run(home: Path, *, city: str | None = None, trade: str | None = None,
        max_sites: int = MAX_SITES, search: Callable[..., dict[str, Any]] | None = None,
        read: Callable[..., dict[str, Any]] | None = None, pause: float = 1.0,
        audit: Any = None) -> dict[str, Any]:
    """One trade in one city: new candidates queued for the owner, the rest remembered."""
    from . import prospects, web
    s = settings(home)
    cities = [city] if city else s["cities"]
    trades = [trade] if trade else (s["trades"] or list(TRADES))
    if not cities:
        raise HuntError("choose a city first: bau hunt setup --city \"Austin, TX\"")
    if trade and trade not in TRADES:
        raise HuntError(f"unknown trade {trade!r}; have {', '.join(TRADES)}")
    state = _read_json(_dir(home) / "state.json", {"turn": 0})
    turn = state["turn"]
    c, t = cities[turn % len(cities)], trades[(turn // len(cities)) % len(trades)]
    search = search or (lambda q, why: web.search(q, why, audit=audit, actor="agent:hunt",
                                                  limit=20))
    read = read or (lambda u, why, html=False: web.read(u, why, audit=audit,
                                                        actor="agent:hunt", html=html))
    query = f"{t} {c}"
    res = search(query, "prospect hunt: local businesses that may need a service (bau hunt)")
    if res.get("error") and not res.get("results"):
        raise HuntError(res["error"])
    seen = _seen(home)
    listed = {_domain(r["url"]) for r in prospects.load(home)}
    rows = _read_json(_dir(home) / "candidates.json", [])
    queued = {_domain(r["url"]) for r in rows}
    out: dict[str, Any] = {"query": query, "looked": 0, "new": [], "clean": 0, "weak": 0,
                           "not_local": 0, "skipped": 0}
    for r in res.get("results", []):
        url = r.get("url", "")
        host = _domain(url)
        if not url.startswith("https://") or not host or _is_directory(host) or \
                host in seen or host in listed or host in queued:
            out["skipped"] += 1
            continue
        if out["looked"] >= max_sites:
            break
        out["looked"] += 1
        root = f"https://{urllib.parse.urlsplit(url).hostname}/"
        found = inspect(root, read, trade=t)
        seen[host] = _now()
        if found is not None and (found.get("not_local") or found.get("off_trade")):
            out["not_local"] += 1
            continue
        if found is None or found["clean"]:
            out["clean"] += found is not None
            continue
        points, parts, offer = score(found, t, home)
        if parts["evidence"] < MIN_EVIDENCE:
            out["weak"] += 1
            continue
        row = {"id": "hc_" + secrets.token_hex(4), "name": found["name"], "url": found["url"],
               "contact_url": found.get("contact_url"), "trade": t, "city": c,
               "offer": offer, "score": points, "breakdown": parts,
               "signals": found["signals"], "evidence": found["evidence"],
               "status": "new", "found_at": _now(), "query": query}
        rows.append(row)
        queued.add(host)
        out["new"].append({k: row[k] for k in ("id", "name", "score", "offer", "url")})
        if pause:
            time.sleep(pause)
    state.update(turn=turn + 1, last_run=_now(), last_query=query)
    atomic_write_json(_dir(home) / "state.json", state)
    atomic_write_json(_dir(home) / "seen.json", seen)
    _save_candidates(home, rows)
    if audit is not None:
        audit.append("hunt.run", "agent:hunt", {"query": query, "looked": out["looked"],
                                                "new": len(out["new"])})
    return out


def tick(home: Path, now: dt.datetime | None = None, **kw: Any) -> int:
    """The autopilot's turn: one run every EVERY_HOURS once the owner switched it on."""
    from .governor import hold_reason
    from .station import is_station
    s = settings(home)
    if not s.get("on") or not s["cities"] or is_station() or hold_reason(home):
        return 0
    now = now or dt.datetime.now(dt.UTC)
    last = _read_json(_dir(home) / "state.json", {}).get("last_run")
    if last and now - dt.datetime.fromisoformat(last) < dt.timedelta(hours=EVERY_HOURS):
        return 0
    return len(run(home, **kw)["new"])


# ------------------------------------------------------------------ the owner's review
def _candidate(rows: list[dict[str, Any]], cid: str) -> dict[str, Any]:
    row = next((r for r in rows if r["id"] == cid), None)
    if row is None:
        raise HuntError(f"no candidate {cid} (bau hunt list)")
    if row["status"] != "new":
        raise HuntError(f"{cid} was already {row['status']}")
    return row


def keep(home: Path, cid: str, by: str, offer: str | None = None) -> dict[str, Any]:
    """The owner's yes: the candidate goes on the prospect list with its proof and score."""
    from . import prospects
    _human(by)
    rows = _read_json(_dir(home) / "candidates.json", [])
    row = _candidate(rows, cid)
    offer = offer or row["offer"]
    problem = "; ".join(s["said"] for s in row["signals"] if s["offer"] == offer) or \
        "; ".join(s["said"] for s in row["signals"])
    pr = prospects.add(home, row["name"], row["url"], offer, problem, by,
                       source=f"hunt {row['id']} ({row['query']})",
                       extra={k: row[k] for k in prospects.EXTRA})
    row.update(status="kept", prospect=pr["id"], decided_at=_now())
    _save_candidates(home, rows)
    return pr


def drop(home: Path, cid: str, by: str, why: str) -> dict[str, Any]:
    """The owner's no, with the reason: it is remembered and never queued again."""
    _human(by)
    if len(why.strip()) < 3:
        raise HuntError("say why in a few words (it teaches the hunt what you don't want)")
    rows = _read_json(_dir(home) / "candidates.json", [])
    row = _candidate(rows, cid)
    row.update(status="dropped", why=" ".join(why.split())[:200], decided_at=_now())
    _save_candidates(home, rows)
    return row


# ------------------------------------------------------------------ the message
def _facts(pr: dict[str, Any], price: str | None) -> dict[str, Any]:
    from .services import OFFERS
    o = OFFERS[pr["offer"]]
    seen = [s for s in pr.get("signals", []) if s["offer"] == pr["offer"]] or \
        pr.get("signals", [])
    return {"business": pr["name"], "site": _domain(pr["url"]),
            "seen": [s["said"] for s in seen] or [pr["problem"]],
            "offer": o["name"], "delivers": o["delivers"][:3],
            "price": f"${price}" if price else None}


def template(pr: dict[str, Any], price: str | None) -> str:
    f = _facts(pr, price)
    seen = f["seen"][0]
    more = f" I also noticed {f['seen'][1]}." if len(f["seen"]) > 1 else ""
    cost = f" It's a one-time {f['price']}, and everything is yours to keep." if f["price"] \
        else ""
    return (f"Hi {f['business']} team,\n\n"
            f"I was looking at {f['site']} and saw that {seen}.{more} Visitors who can't "
            f"reach you the way they want usually move on to the next result.\n\n"
            f"I put together a {f['offer']} for local businesses: "
            f"{f['delivers'][0].rstrip('.')}, plus a short plan you can use right away."
            f"{cost}\n\n"
            f"Would it help if I sent you the two or three things I'd fix first? No charge "
            f"for that part.\n\n— [your name]")


def check(text: str, pr: dict[str, Any], price: str | None) -> list[str]:
    """What is wrong with a message: each rule is the facts, not taste."""
    from .prospects import CONTACT
    f = _facts(pr, price)
    problems = []
    words = len(text.split())
    if not 40 <= words <= 160:
        problems.append(f"{words} words: keep it between 40 and 160")
    if f["business"].lower() not in text.lower():
        problems.append("it must name the business")
    if CONTACT.search(text.replace("[your name]", "")):
        problems.append("no email addresses or phone numbers")
    if GUARANTEE.search(text):
        problems.append("no promises of results (no guarantees, percentages or ROI)")
    allowed = set(re.findall(r"\d+", json.dumps(f)))
    for n in re.findall(r"\d+", text):
        if n not in allowed and n not in ("2", "3"):
            problems.append(f"the number {n} is not in the facts")
            break
    return problems


SYSTEM = ("You write a short first message from a small local-services consultant to a "
          "business owner. Plain, specific, friendly, no hype. Use ONLY the facts given: what "
          "was seen on their site, the offer and its price. No guarantees, no percentages, no "
          "invented numbers, no email addresses or phone numbers. 60 to 120 words. Name the "
          "business. End with a simple question and sign off as [your name].")


def pitch(home: Path, pid: str, by: str, ai: bool = False, factory: Any = None
          ) -> dict[str, Any]:
    """The message for one kept prospect: the template, or the boss model's version when it
    passes every check; a version that fails falls back to the template, with the reasons."""
    from . import prospects
    from .services import prices
    _human(by)
    pr = next((r for r in prospects.load(home) if r["id"] == pid), None)
    if pr is None:
        raise HuntError(f"no prospect {pid} (bau prospects list)")
    price = prices(home).get(pr["offer"])
    text, how, notes = template(pr, price), "template", []
    if ai:
        try:
            from . import team
            from .runtime import provider_for
            boss = team.show(home)["boss"]
            if not boss:
                raise HuntError("no boss model (bau team set --boss MODEL)")
            provider, _ = (factory or provider_for)(boss, home)
            facts = json.dumps(_facts(pr, price), indent=1)
            resp = provider.complete(SYSTEM, [{"role": "user", "content":
                                               f"Facts:\n{facts}\n\nThe message:"}], [], 400)
            draft = (resp.text or "").strip()
            notes = check(draft, pr, price)
            if not notes:
                text, how = draft, "boss model, checked"
        except Exception as e:  # noqa: BLE001 - the template is always there
            notes = [f"the model could not write it: {str(e)[:120]}"]
    prospects.set_pitch(home, pid, text, how, by)
    return {"id": pid, "name": pr["name"], "how": how, "rejected": notes, "message": text}


def follow_up(pr: dict[str, Any]) -> str:
    n = pr.get("follow_ups", 0)
    if n == 0:
        return (f"Hi {pr['name']} team, just following up on my note about "
                f"{_domain(pr['url'])}. Happy to send the two or three fixes I'd make first, "
                f"free. Would that be useful?\n\n— [your name]")
    return (f"Hi {pr['name']} team, last note from me: if fixing how customers reach you "
            f"online is on your list this season, reply and I'll send what I found. Either "
            f"way, all the best.\n\n— [your name]")


def today(home: Path) -> dict[str, Any]:
    """The owner's list for the day: candidates to judge, messages to send, follow-ups due."""
    from . import prospects
    rows = prospects.load(home)
    return {"to_review": [{k: r[k] for k in ("id", "name", "score", "offer", "url")}
                          for r in candidates(home)[:10]],
            "to_send": [{"id": r["id"], "name": r["name"], "has_message": bool(r.get("pitch"))}
                        for r in sorted(rows, key=lambda r: -r.get("score", 0))
                        if r["status"] == "found"][:10],
            "follow_ups": [{"id": r["id"], "name": r["name"], "message": follow_up(r)}
                           for r in prospects.due(home)],
            "last_run": _read_json(_dir(home) / "state.json", {}).get("last_run")}


def learn(home: Path) -> dict[str, Any]:
    """What the record says so far: by trade, by offer, by sign, and why the owner drops."""
    from . import prospects
    rows = prospects.load(home)

    def rate(sub: list[dict[str, Any]]) -> dict[str, Any]:
        c = [r for r in sub if r["status"] in ("contacted", "replied", "won", "lost")]
        rep = [r for r in sub if r["status"] in ("replied", "won")]
        won = [r for r in sub if r["status"] == "won"]
        return {"kept": len(sub), "contacted": len(c), "replied": len(rep), "won": len(won),
                "reply_rate": round(len(rep) / len(c), 2) if c else None}

    by_offer = {o: rate([r for r in rows if r["offer"] == o])
                for o in sorted({r["offer"] for r in rows})}
    codes = sorted({s["code"] for r in rows for s in r.get("signals", [])})
    by_sign = {c: rate([r for r in rows if any(s["code"] == c for s in r.get("signals", []))])
               for c in codes}
    dropped = [r for r in candidates(home, None) if r["status"] == "dropped"]
    return {"by_trade": history(home), "by_offer": by_offer, "by_sign": by_sign,
            "dropped": len(dropped), "drop_reasons": [r["why"] for r in dropped][-10:]}
