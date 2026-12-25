"""BAUBSA App Studio (`bau apps`, the owner's brief 2026-12-23)."""

import pytest

from bau import appstudio as S


def answers(**kw):
    return {"idea": "Book haircuts", "users": "clients and two barbers",
            "problem": "calls all day", **kw}


def test_every_demo_uses_real_modules_and_has_a_screen_in_the_studio_app():
    from pathlib import Path
    mods = S.catalogue()["modules"]
    root = Path(__file__).parents[1]
    swift = (root / "ios/Studio/Sources/StudioCore/Demos.swift").read_text()
    java = (root / "android/appcore/src/main/java/bau/core/Studio.java").read_text()
    assert len(S.DEMOS) == 10
    for key, (name, feats) in S.DEMOS.items():
        assert set(feats) <= set(mods), key
        assert f'"{key}"' in swift and name in swift, key
        assert f'"{key}"' in java and name in java, key


def test_a_module_that_needs_apple_rules_says_so():
    mods = S.catalogue()["modules"]
    assert any("deletion" in r for r in mods["accounts"]["apple"])
    assert any("In-App Purchase" in r for r in mods["payments"]["apple"])


def test_no_price_without_the_owners_rate(tmp_path):
    S.intake(tmp_path, "barber", "Main St Barbers", answers(), demo="booking")
    e = S.estimate(S.load(tmp_path, "barber"))
    assert "price_low" not in e and e["hours_low"] < e["hours_high"]
    assert "hours" in S.proposal(S.load(tmp_path, "barber"))
    assert "$" not in S.proposal(S.load(tmp_path, "barber")).split("## Apple")[0]
    e = S.estimate(S.load(tmp_path, "barber"), rate=50)
    assert e["price_low"] == round(e["hours_low"] * 50, 2)
    with pytest.raises(S.AppStudioError):
        S.estimate(S.load(tmp_path, "barber"), rate=0)


def test_testing_is_a_share_of_the_build_and_ongoing_costs_are_named(tmp_path):
    S.intake(tmp_path, "shop", "Shop", answers())
    S.set_features(tmp_path, "shop", ["records", "accounts"])
    e = S.estimate(S.load(tmp_path, "shop"))
    testing = next(x for x in e["lines"] if x["item"].startswith("Testing"))
    assert testing["low"] == round((6 + 16) * 0.20, 1)
    assert e["ongoing"] == ["hosting"]
    assert any("deletion" in r for r in e["apple"])
    with pytest.raises(S.AppStudioError):
        S.set_features(tmp_path, "shop", ["teleport"])


def test_the_proposal_never_promises_apple_approval_and_lists_open_questions(tmp_path):
    S.intake(tmp_path, "p1", "A", answers(delivery="unlisted"))
    text = S.proposal(S.load(tmp_path, "p1"))
    assert "can't promise approval" in text and "Unlisted" in text
    assert "Still to answer" in text and "three things it must do" in text


def test_building_waits_for_approval_and_release_for_testing(tmp_path):
    S.intake(tmp_path, "p2", "A", answers())
    for bad in ("build", "release-approved"):
        with pytest.raises(S.AppStudioError):
            S.advance(tmp_path, "p2", bad)
    for step in ("proposal", "approved", "build", "demo", "testing", "release-approved"):
        S.advance(tmp_path, "p2", step)
    assert S.load(tmp_path, "p2")["step"] == "release-approved"


def test_intake_refuses_bad_input(tmp_path):
    for kw in ({"pid": "Bad Id"}, {"answers": {"idea": ""}}, {"answers": {"nope": "x"}},
               {"demo": "casino"}):
        args = {"pid": "ok-id", "answers": answers(), "demo": "", **kw}
        with pytest.raises(S.AppStudioError):
            S.intake(tmp_path, args["pid"], "C", args["answers"], args["demo"])


def test_module_names_are_whole_and_hours_make_sense():
    cat = S.catalogue()
    for k, m in {**cat["modules"], **cat["always"]}.items():
        assert set(m) <= {"name", "low", "high", "built", "note", "apple", "monthly", "share"}, k
        assert "low" in m or "share" in m, k
        assert m.get("built", "no") in ("yes", "partly", "no"), k
        if "low" in m:
            assert 0 < m["low"] <= m["high"], k
    assert cat["always"]["release"]["name"] == "Privacy details, signing and delivery"
