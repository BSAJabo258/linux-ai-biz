"""The prospect list (the owner, 2026-12-14: research prospective customers and track them):
only the owner writes it, only a business and its public page are kept, never an address or
a phone number, and the researcher's report lines come in only when he imports them."""

import pytest

from bau import prospects as P
from bau import workstation as W

OWNER = "human:owner"


def test_only_the_owner_adds_and_only_a_public_page_is_kept(tmp_path):
    with pytest.raises(PermissionError):
        P.add(tmp_path, "Acme Roofing", "https://acmeroofing.example/contact", "lead_recovery",
              "the contact form promises a reply in 24 hours", "agent:researcher")
    row = P.add(tmp_path, "Acme Roofing", "https://www.acmeroofing.example/contact#form",
                "lead_recovery", "the contact form promises a reply in 24 hours", OWNER)
    assert row["status"] == "found" and row["url"] == "https://www.acmeroofing.example/contact"
    bad = [("http://acme.example/", "not a public https"), ("https://192.168.1.5/", "IP"),
           ("https://localhost/", "public https"), ("https://router.lan/", "not a public")]
    for url, why in bad:
        with pytest.raises(P.ProspectError, match=why):
            P.add(tmp_path, "Other Co", url, "reputation", "reviews left unanswered", OWNER)
    for problem in ("write to owner@acme.example about it", "call 555-123-4567 to ask them"):
        with pytest.raises(P.ProspectError, match="no email addresses or phone numbers"):
            P.add(tmp_path, "Other Co", "https://other.example/", "reputation", problem, OWNER)
    with pytest.raises(P.ProspectError, match="no offer"):
        P.add(tmp_path, "Other Co", "https://other.example/", "seo", "a missing page", OWNER)
    with pytest.raises(P.ProspectError, match="already on the list"):
        P.add(tmp_path, "Acme again", "https://acmeroofing.example/about", "reputation",
              "reviews left unanswered for months", OWNER)


def test_a_prospect_moves_on_only_through_the_known_steps(tmp_path):
    row = P.add(tmp_path, "Bright Plumbing", "https://brightplumbing.example/",
                "receptionist", "no answers to common questions on the site", OWNER)
    with pytest.raises(P.ProspectError, match="status is one of"):
        P.set_status(tmp_path, row["id"], "paid", OWNER)
    with pytest.raises(PermissionError):
        P.set_status(tmp_path, row["id"], "won", "agent:jarvis")
    assert P.set_status(tmp_path, row["id"], "contacted", OWNER, "called the office")["status"] \
        == "contacted"
    assert P.counts(tmp_path)["contacted"] == 1


def test_the_owner_imports_the_researchers_lines_and_bad_ones_are_skipped(tmp_path):
    report = "\n".join([
        "Five businesses found:",
        "- PROSPECT: Acme Roofing | https://acmeroofing.example/estimate | lead_recovery | "
        "the estimate form has no reply time",
        "- PROSPECT: Bright Plumbing | https://brightplumbing.example/ | reputation | "
        "twelve recent reviews have no reply",
        "- PROSPECT: Nosy Co | https://nosy.example/ | reputation | email boss@nosy.example",
        "- PROSPECT: Odd Co | https://odd.example/ | websites | wants a new site",
        "Not a prospect line | https://x.example/ | reputation | ignored"])
    st = W._load(tmp_path)
    st["tasks"] = [{"id": "wt_1", "role": "researcher", "status": "done", "report": report}]
    W._save(tmp_path, st)
    with pytest.raises(PermissionError):
        P.import_task(tmp_path, "agent:researcher")
    res = P.import_task(tmp_path, OWNER)                  # the newest finished report
    assert [r["name"] for r in res["added"]] == ["Acme Roofing", "Bright Plumbing"]
    assert [s["why"][:8] for s in res["skipped"]] == ["no email", "no offer"]
    assert all(r["source"] == "task wt_1" for r in res["added"])
