"""The scope and consent port says exactly what openGym's own modules say.

``tests/fixtures/sharing-parity.json`` is generated from upstream by
``scripts/sharing/parity-fixture.mjs``; this test is the reason the port can be
trusted with a member's choices. Regenerate the fixture when upstream moves.
"""

from __future__ import annotations

import json
from pathlib import Path

from app.modules.sharing import consent as c
from app.modules.sharing import scopes as s

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "sharing-parity.json").read_text())


def test_the_vocabulary_matches():
    assert s.LEVELS == FIXTURE["levels"]
    assert s.CATEGORIES == FIXTURE["categories"]
    assert s.CATEGORY_IDS == FIXTURE["category_ids"]
    assert s.TRAINER_DEFAULTS == FIXTURE["trainer_defaults"]
    assert s.LEAD_MODES == FIXTURE["lead_modes"]


def test_clean_scopes_matches():
    for case in FIXTURE["clean"]:
        assert s.clean_scopes(case["input"]) == case["apply"], case["input"]
        assert s.clean_scopes(case["input"], "view") == case["view"], case["input"]


def test_lead_scopes_matches():
    for case in FIXTURE["lead"]:
        got = s.lead_scopes(case["mode"], case["trainer"], case["picked"])
        assert got == case["scopes"], case


def test_shares_nothing_and_lead_mode_match():
    for case in FIXTURE["shares_nothing"]:
        assert s.shares_nothing(case["input"]) == case["value"], case["input"]
    for case in FIXTURE["lead_mode"]:
        assert s.lead_mode_of(case["input"]) == case["value"], case["input"]


def test_consent_texts_match_including_their_hash():
    for expected in FIXTURE["consent"]:
        assert c.current_consent(expected["kind"]) == expected


def test_a_consent_from_a_different_text_is_not_current():
    current = c.current_consent("trainer")
    assert c.consent_current("trainer", {"v": current["v"], "hash": current["hash"]})
    # An older version, a doctored hash, and a client that sent nothing.
    assert not c.consent_current("trainer", {"v": current["v"] - 1, "hash": current["hash"]})
    assert not c.consent_current("trainer", {"v": current["v"], "hash": "0" * 64})
    assert not c.consent_current("trainer", None)
    assert not c.consent_current("nonsense", {"v": 1, "hash": "x"})


def test_the_language_kept_on_a_consent_record_is_a_language_tag():
    assert c.language_of("en") == "en"
    assert c.language_of("pt-BR") == "pt-BR"
    assert c.language_of("zh-Hant-TW") == "zh-Hant-TW"
    assert c.language_of("") == "en"
    assert c.language_of("English") == "en"
    assert c.language_of(None) == "en"
