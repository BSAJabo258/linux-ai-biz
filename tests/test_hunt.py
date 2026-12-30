"""The prospect hunt (the owner, 2026-12-25: the best money method, done like a human/computer
hybrid): code searches, reads each business's own site and scores the signs it finds; only
the owner keeps a candidate, a message passes fixed checks, and wins feed the score."""

import datetime as dt
import json
from types import SimpleNamespace

import pytest

from bau import hunt as H
from bau import prospects as P
from bau import services

OWNER = "human:owner"

LEAKY = """<html><head><title>Bright Plumbing | Austin Plumbers</title></head><body>
<a href="/contact">Contact us</a><p>Family plumbers since 1998. Call 512-555-0101.</p>
<footer>&copy; 2019 Bright Plumbing</footer></body></html>"""
LEAKY_CONTACT = """<html><head><title>Contact</title></head><body><p>Call us for an estimate:
512-555-0101 or write to office@brightplumbing.example</p></body></html>"""
GOOD = """<html><head><title>Ace Plumbing</title></head><body><a href="/faq">FAQ</a>
<a href="https://calendly.com/ace">Book online</a><script src="https://embed.tawk.to/x"></script>
<form><input name="n"><input name="e"><textarea name="m"></textarea></form>
<p>We reply within 2 hours.</p><footer>&copy; 2026</footer></body></html>"""


def fake_read(pages):
    def read(url, why, html=False):
        assert why
        if url not in pages:
            raise ValueError("the page answered 404")
        body = pages[url]
        return {"url": url, "title": body.split("<title>")[1].split("</title>")[0],
                "text": " ".join(body.replace("<", " <").split()), "html": body}
    return read


def fake_search(urls):
    return lambda q, why: {"query": q, "results": [{"url": u, "title": "", "snippet": ""}
                                                   for u in urls]}


PAGES = {"https://brightplumbing.example/": LEAKY,
         "https://brightplumbing.example/contact": LEAKY_CONTACT,
         "https://aceplumbing.example/": GOOD}
RESULTS = ["https://www.yelp.com/biz/x", "http://insecure.example/",
           "https://brightplumbing.example/services", "https://aceplumbing.example/"]


def hunt_once(tmp_path, **kw):
    H.setup(tmp_path, OWNER, cities=["Austin, TX"], trades=["plumber"])
    return H.run(tmp_path, search=fake_search(RESULTS), read=fake_read(PAGES), pause=0, **kw)


def test_only_the_owner_sets_where_it_hunts_and_a_city_comes_first(tmp_path):
    with pytest.raises(PermissionError):
        H.setup(tmp_path, "agent:jarvis", cities=["Austin, TX"])
    with pytest.raises(H.HuntError, match="choose a city"):
        H.setup(tmp_path, OWNER, on=True)
    with pytest.raises(H.HuntError, match="unknown trade"):
        H.setup(tmp_path, OWNER, trades=["astrologer"])
    with pytest.raises(H.HuntError, match="choose a city"):
        H.run(tmp_path, search=fake_search([]), read=fake_read({}))


def test_a_run_finds_the_leaky_site_skips_directories_and_keeps_proof_without_numbers(
        tmp_path):
    out = hunt_once(tmp_path)
    assert out["query"] == "plumber Austin, TX"
    assert out["skipped"] == 2 and out["looked"] == 2 and out["clean"] == 1
    [c] = H.candidates(tmp_path)
    assert c["name"] == "Bright Plumbing" and c["offer"] == "lead_recovery"
    codes = {s["code"] for s in c["signals"]}
    assert codes == {"no_form", "no_booking", "no_chat", "no_faq", "stale"}
    assert c["contact_url"] == "https://brightplumbing.example/contact"
    blob = str(c)
    assert "555-0101" not in blob and "office@" not in blob
    assert c["evidence"]["pages"] == ["https://brightplumbing.example/",
                                      "https://brightplumbing.example/contact"]
    assert len(c["evidence"]["sha256"]) == 64
    # the parts add up to the score, every part inside its limit
    b = c["breakdown"]
    assert c["score"] == round(sum(b.values()))
    assert b["evidence"] == 30 and b["reach"] == 10 and b["history"] == 7.5
    assert b["fit"] == 10            # two signs point at lead_recovery, no price set yet
    # a second run sees nothing twice
    again = H.run(tmp_path, search=fake_search(RESULTS), read=fake_read(PAGES), pause=0)
    assert again["looked"] == 0 and again["new"] == []


def test_a_priced_offer_and_a_winning_trade_score_higher(tmp_path):
    hunt_once(tmp_path)
    [c] = H.candidates(tmp_path)
    services.set_price(tmp_path, "lead_recovery", "49", OWNER)
    for i in range(3):
        pr = P.add(tmp_path, f"Won Co {i}", f"https://won{i}.example/", "lead_recovery",
                   "no form on the site at all", OWNER, extra={"trade": "plumber"})
        P.set_status(tmp_path, pr["id"], "won", OWNER)
    found = {"signals": c["signals"], "contact_url": c["contact_url"]}
    points, parts, _ = H.score(found, "plumber", tmp_path)
    assert parts["fit"] == 15 and parts["history"] == 15 * 4 / 5
    assert points > c["score"]


def test_only_the_owner_keeps_or_drops_and_a_kept_one_carries_its_proof(tmp_path):
    hunt_once(tmp_path)
    [c] = H.candidates(tmp_path)
    with pytest.raises(PermissionError):
        H.keep(tmp_path, c["id"], "agent:jarvis")
    with pytest.raises(H.HuntError, match="say why"):
        H.drop(tmp_path, c["id"], OWNER, "")
    pr = H.keep(tmp_path, c["id"], OWNER)
    assert pr["status"] == "found" and pr["trade"] == "plumber" and pr["score"] == c["score"]
    assert "no form" in pr["problem"] and pr["signals"] == c["signals"]
    assert H.candidates(tmp_path) == []
    with pytest.raises(H.HuntError, match="already kept"):
        H.drop(tmp_path, c["id"], OWNER, "changed my mind")


def test_the_message_is_the_template_unless_the_models_version_passes_every_check(tmp_path):
    hunt_once(tmp_path)
    services.set_price(tmp_path, "lead_recovery", "49", OWNER)
    pr = H.keep(tmp_path, H.candidates(tmp_path)[0]["id"], OWNER)
    res = H.pitch(tmp_path, pr["id"], OWNER)
    assert res["how"] == "template" and "Bright Plumbing" in res["message"]
    price = services.prices(tmp_path)["lead_recovery"]
    assert "$49" in res["message"] and H.check(res["message"], pr, price) == []
    assert P.load(tmp_path)[0]["pitch"] == res["message"]

    def model(text):
        class Prov:
            def complete(self, system, msgs, tools, n):
                assert "Bright Plumbing" in msgs[0]["content"]
                return SimpleNamespace(text=text)
        return lambda boss, home: (Prov(), None)

    from bau import team
    team_show = team.show
    team.show = lambda home: {"boss": "m"}
    try:
        hype = ("Hi Bright Plumbing team! We guarantee 300% more calls with our system, "
                "a sure win for you and every customer you have in the whole of the city. "
                + "Really. " * 20)
        res = H.pitch(tmp_path, pr["id"], OWNER, ai=True, factory=model(hype))
        assert res["how"] == "template"
        assert any("promises" in n for n in res["rejected"])
        good = ("Hi Bright Plumbing team, I looked at brightplumbing.example and saw there is "
                "no form to ask for an estimate or a callback, so a visitor after hours can "
                "only call or leave. I put together a Lead Recovery Audit that maps every way "
                "customers reach you and a simple follow-up plan, for a one-time $49. Would "
                "it help if I sent the first fixes I would make? — [your name]")
        res = H.pitch(tmp_path, pr["id"], OWNER, ai=True, factory=model(good))
        assert res["how"] == "boss model, checked" and res["message"] == good
        invented = good.replace("$49", "$49, and 12 of your neighbours already use it")
        res = H.pitch(tmp_path, pr["id"], OWNER, ai=True, factory=model(invented))
        assert any("12" in n for n in res["rejected"])
    finally:
        team.show = team_show


def test_contact_starts_the_follow_ups_and_a_reply_ends_them(tmp_path):
    pr = P.add(tmp_path, "Bright Plumbing", "https://brightplumbing.example/", "lead_recovery",
               "no form on the site at all", OWNER)
    row = P.set_status(tmp_path, pr["id"], "contacted", OWNER)
    first = dt.datetime.fromisoformat(row["follow_up_at"])
    assert dt.timedelta(days=2, hours=23) < first - dt.datetime.now(dt.UTC) <= \
        dt.timedelta(days=3)
    assert P.due(tmp_path) == []
    assert [r["id"] for r in P.due(tmp_path, first + dt.timedelta(minutes=1))] == [pr["id"]]
    assert "following up" in H.follow_up(row)
    row = P.set_status(tmp_path, pr["id"], "contacted", OWNER, "sent follow-up")
    assert row["follow_ups"] == 1 and "last note" in H.follow_up(row)
    row = P.set_status(tmp_path, pr["id"], "contacted", OWNER, "sent last note")
    assert row["follow_up_at"] is None
    row = P.set_status(tmp_path, pr["id"], "replied", OWNER)
    assert row["follow_up_at"] is None


def test_the_autopilot_hunts_only_when_switched_on_and_not_too_often(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(H, "run", lambda home, **kw: calls.append(1) or {"new": [1]})
    monkeypatch.setattr("bau.station.is_station", lambda: False)
    monkeypatch.setattr("bau.governor.hold_reason", lambda home=None: None)
    assert H.tick(tmp_path) == 0                          # never set up
    H.setup(tmp_path, OWNER, cities=["Austin, TX"], on=True)
    assert H.tick(tmp_path) == 1
    H._dir(tmp_path).mkdir(parents=True, exist_ok=True)
    (H._dir(tmp_path) / "state.json").write_text(
        json.dumps({"turn": 1, "last_run": dt.datetime.now(dt.UTC).isoformat()}))
    assert H.tick(tmp_path) == 0                          # ran under 6 hours ago
    later = dt.datetime.now(dt.UTC) + dt.timedelta(hours=7)
    assert H.tick(tmp_path, now=later) == 1
    monkeypatch.setattr("bau.governor.hold_reason", lambda home=None: "HOLD")
    assert H.tick(tmp_path, now=later) == 0


def test_today_and_learn_show_the_owners_work_and_the_record(tmp_path):
    hunt_once(tmp_path)
    t = H.today(tmp_path)
    assert t["to_review"][0]["name"] == "Bright Plumbing" and t["follow_ups"] == []
    pr = H.keep(tmp_path, t["to_review"][0]["id"], OWNER)
    P.set_status(tmp_path, pr["id"], "contacted", OWNER)
    P.set_status(tmp_path, pr["id"], "replied", OWNER)
    rec = H.learn(tmp_path)
    assert rec["by_offer"]["lead_recovery"]["reply_rate"] == 1.0
    assert rec["by_trade"]["plumber"]["replied"] == 1
    assert rec["by_sign"]["no_form"]["contacted"] == 1


def test_directories_match_whole_domain_names_only():
    assert H._is_directory("www.yelp.com") is True and H._is_directory("m.yelp.com")
    assert H._is_directory("maps.google.co.uk") and H._is_directory("austin.gov")
    for host in ("brightplumbing.com", "xboxing.com", "notyelp.com", "plumbing.example"):
        assert not H._is_directory(host), host


def test_no_false_claims_a_script_form_or_quote_button_counts_and_off_trade_sites_are_left(
        tmp_path):
    embed = ('<html><head><title>Lone Star Roofing</title></head><body><p>Austin roofing.</p>'
             '<script src="https://js.hsforms.net/forms/v2.js"></script></body></html>')
    button = ('<html><head><title>Hill Roof Co</title></head><body><p>Roof repair.</p>'
              '<a href="/x">Book a free inspection</a></body></html>')
    news = ('<html><head><title>City News</title></head><body><p>Election results and '
            'weather.</p></body></html>')
    read = fake_read({"https://a.example/": embed, "https://b.example/": button,
                      "https://c.example/": news})
    a = H.inspect("https://a.example/", read, trade="roofer")
    assert "no_form" not in {s["code"] for s in a["signals"]}
    assert "no_reply_time" in {s["code"] for s in a["signals"]}
    b = H.inspect("https://b.example/", read, trade="roofer")
    assert not {"no_form", "no_booking"} & {s["code"] for s in b["signals"]}
    assert H.inspect("https://c.example/", read, trade="roofer")["off_trade"] is True
    # the proof says what was read and what was missing, not a slice of the page
    assert a["signals"][0]["quote"].startswith("read a.example (/)")


def test_the_name_is_the_part_of_the_title_that_matches_the_domain():
    page = H._Page()
    assert H._name("24/7 Service | Ultimate Plumber Austin", page,
                   "ultimateplumberaustin.com") == "Ultimate Plumber Austin"
    assert H._name("Home - Redbud Plumbing", page, "redbudplumbing.com") == "Redbud Plumbing"


def test_a_single_weak_sign_is_not_queued(tmp_path):
    weak = ('<html><head><title>Ace Plumbing</title></head><body><a href="/faq">FAQ</a>'
            '<a href="/book">Book online</a><form><input name="n"><input name="e"></form>'
            '<p>We reply within 2 hours.</p></body></html>')
    H.setup(tmp_path, OWNER, cities=["Austin, TX"], trades=["plumber"])
    out = H.run(tmp_path, search=fake_search(["https://ace.example/"]),
                read=fake_read({"https://ace.example/": weak}), pause=0)
    assert out["weak"] == 1 and out["new"] == [] and H.candidates(tmp_path) == []


def page(title, body):
    return f"<html><head><title>{title}</title></head><body><p>{body}</p></body></html>"


def test_insurers_unions_nonprofits_and_chains_are_left_but_local_businesses_stay():
    """The owner, 2026-12-25: tighten the filter for insurers and unions. Each left site was
    a real one the Detroit hunt queued (Delta Dental, UA Local 98, a community clinic, a
    company with many locations)."""
    left = {
        "https://insurer.example/": page("Delta Dental", "Dental insurance plans for "
                                         "families. Find a dentist near you."),
        "https://union.example/": page("UA Local 98 Plumbers", "Plumbing apprenticeship "
                                       "program. Member login."),
        "https://clinic.example/": page("Smile Clinic", "A nonprofit dental clinic with a "
                                        "sliding fee scale."),
        "https://chain.example/": page("Power Home Remodeling", "Roofing and windows. "
                                       "All Locations."),
        "https://assoc.example/": page("Detroit Roofing Association", "Roofers of Detroit."),
    }
    kept = {
        "https://dentist.example/": page("Grand River Family Dentistry", "Family dentist. We "
                                         "accept most dental insurance. Member of the "
                                         "American Dental Association."),
        "https://roofer.example/": page("Lakeside Roofing", "Roof repair in Union Lake, MI, "
                                        "with a nationwide warranty."),
        "https://hvac.example/": page("Detroit HVAC Repair", "Local technicians. We are not "
                                      "a national franchise."),
    }
    read = fake_read({**left, **kept})
    trade = {"insurer": "dentist", "union": "plumber", "clinic": "dentist",
             "chain": "roofer", "assoc": "roofer", "dentist": "dentist", "roofer": "roofer",
             "hvac": "hvac"}
    for url in left:
        r = H.inspect(url, read, trade=trade[url.split("//")[1].split(".")[0]])
        assert r.get("not_local"), url
    for url in kept:
        r = H.inspect(url, read, trade=trade[url.split("//")[1].split(".")[0]])
        assert not r.get("not_local") and not r["clean"], url
    assert H._is_directory("ualocal98.org") and H._is_directory("mydental.org")


def test_a_generic_title_word_is_never_the_name():
    p = H._Page()
    p.site_name = "home"
    assert H._name("Home | SUPREME Heating and Cooling", p, "supremeheating.com") == \
        "SUPREME Heating and Cooling"


def test_the_hospitality_trades_are_hunted_by_their_own_words(tmp_path):
    for t in ("property management company", "short-term rental management",
              "commercial cleaning", "laundry service", "boutique hotel"):
        assert t in H.TRADES
    w = H._trade_words("short-term rental management")
    assert w.search("Airbnb management in Detroit") and not w.search("Short sleeve shirts")
    assert H._trade_words("laundry service").search("Linen pickup and delivery")
    H.setup(tmp_path, OWNER, cities=["Detroit, MI"], trades=["laundry service"])


def test_booking_sites_tourism_bureaus_and_a_bare_city_are_left_out():
    for host in ("www.tablethotels.com", "visitdetroit.com", "evolve.com", "ash.world"):
        assert H._is_directory(host), host
    assert not H._is_directory("greatstays.co")
    p = H._Page()
    assert H._name("Detroit, MI | D Land Group Property Management", p,
                   "dlandgroup.com") == "D Land Group Property Management"


def test_the_name_comes_from_the_words_that_spell_the_domain():
    p = H._Page()
    # an SEO title with no name in it: the logo says it
    p.feed('<img src="/DLAND_Logo.png" alt="D Land Group Property Management White Logo">')
    assert H._name("Property Management &amp; Apartments for Rent | Detroit, MI", p,
                   "dlandgroup.com") == "D Land Group"
    # the page's words, "&" between them, entities decoded
    assert H._name("Heating, Cooling &amp; Electrical Services in Metro Detroit, MI - "
                   "Family Heating, Cooling &amp; Electrical", H._Page(), "familyheating.com") \
        == "Family Heating, Cooling & Electrical"
    assert H._name("HVAC Repair Detroit: Official Same-Day Service 2026", H._Page(),
                   "detroitheatingairconditioning.com",
                   raw='{"c":["\\u00a9 2026 ","Detroit Heating \\u0026 Air Conditioning",'
                       '"."],"u":"https://detroitheatingairconditioning.com/"}') == \
        "Detroit Heating & Air Conditioning"
    assert H._name("Metro Detroit Property Management | JMZ Management", H._Page(),
                   "jmzmanagement.com") == "JMZ Management"
    # a title's extra words stay out; a lowercase web address is never the name
    assert H._name("Dental Clinic at Dr. DiPilla", H._Page(), "drdipilla.com") == "Dr. DiPilla"
    assert H._name("Affordable Comfort | HVAC", H._Page(), "affordablecomfortmi.com",
                   text="Visit affordablecomfortmi today") == "Affordable Comfort"


def test_an_icons_title_is_not_the_pages_title():
    from bau import web
    t = web._Text()
    t.feed("<html><head><title>JMZ Management</title></head><body>"
           "<svg><title>JMZ Management on Facebook</title></svg>"
           "<svg><title>Quote Icon</title></svg><p>Hello</p></body></html>")
    assert t.title == "JMZ Management" and "Quote Icon" not in t.text()
