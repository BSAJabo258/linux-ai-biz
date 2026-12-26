"""A writer's draft counts as backed when a tool really saved it (2026-12-26: the producer's
caption drafts had no links or numbers, failed the check every time, and she retired 13 times)."""

import json

from bau.agents import RunResult
from bau.jarvis import check_result

SAVED = json.dumps({"saved": "artifacts/drafts/Fanvue_Captions_Draft.md",
                    "status": "DRAFT_FOR_REVIEW"})


def run(text, evidence):
    return RunResult("COMPLETED", text, 3, [], 0.0, 0, evidence)


def test_a_draft_the_tool_saved_is_backed():
    got = check_result(run("The draft is saved for review as "
                           "**artifacts/drafts/Fanvue_Captions_Draft.md**.", [SAVED]),
                       "Draft three caption ideas for tomorrow's Fanvue posts.")
    assert got["verified"], got["why_not_verified"]


def test_claiming_a_draft_no_tool_saved_fails():
    got = check_result(run("Saved as artifacts/drafts/made_up.md.", [SAVED]),
                       "Draft three caption ideas.")
    assert not got["verified"]
    assert "artifacts/drafts/made_up.md" in got["unbacked_facts"]


def test_an_invented_price_still_fails_beside_a_saved_draft():
    got = check_result(run("Saved as artifacts/drafts/Fanvue_Captions_Draft.md at $149.00.",
                           [SAVED]), "Draft one offer page.")
    assert not got["verified"] and got["unbacked_facts"] == ["$149.00"]


def test_a_draft_title_with_spaces_is_saved_under_a_safe_name(tmp_path, monkeypatch):
    from bau.gateway import CallRequest
    from bau.runtime import build_gateway
    monkeypatch.setenv("BAU_HOME", str(tmp_path))
    gw = build_gateway(tmp_path)
    out = gw.invoke(CallRequest("agent:producer", "artifact.write_draft",
                                {"name": "Lead Recovery Audit: offer page", "content": "x"}))
    assert out["saved"] == "artifacts/drafts/Lead-Recovery-Audit-offer-page.md"
    out = gw.invoke(CallRequest("agent:producer", "artifact.write_draft",
                                {"name": "../../etc/passwd", "content": "x"}))
    assert out["saved"] == "artifacts/drafts/etc-passwd.md"
    assert (tmp_path / "artifacts" / "drafts" / "etc-passwd.md").exists()
