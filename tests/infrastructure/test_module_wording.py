"""An outfitting row names a module the way the game does, with its rating.

An outfitting event states the module twice: ``BuyItem`` is the internal token
and ``BuyItem_Localised`` the name a player reads. Every one of 274 outfitting
lines in a real journal carried that name; it is always right but omits the
rating, so "FSD" stands for a 5A drive and a 5E one alike. Decoding the token
keeps the rating and misreads the rest: "Plasmapointdefence", "Basicmissilerack"
and "Mediumsmuggler01 Armour (grade 3)" all reached real reports, while variant
names such as Retributor or Bi-Weave Shield never could.

So a row takes the game's name and puts in front of it what only the token
states: the rating, then a hardpoint's size and mount. A mount the name already
states is not said twice. Engineering events carry no readable name, so they
keep the decode. The pairs below are copied from real journal lines.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from o7debrief.infrastructure.config.toml_config_provider import TomlConfigProvider
from o7debrief.infrastructure.render.jinja_text_renderer import (
    JinjaTextTemplateRenderer,
)
from o7debrief.infrastructure.render.journal_names import NameHumaniser

_TAXONOMY = Path(__file__).resolve().parents[2] / "config" / "debrief_taxonomy.toml"


def _humaniser() -> NameHumaniser:
    return NameHumaniser(TomlConfigProvider(_TAXONOMY).humanise_vocabulary())


@pytest.mark.parametrize(
    ("token", "stated", "expected"),
    [
        ("$int_hyperdrive_size5_class5_name;", "FSD", "5A FSD"),
        ("$int_hyperdrive_size5_class1_name;", "FSD", "5E FSD"),
        (
            "$int_shieldgenerator_size6_class3_fast_name;",
            "Bi-Weave Shield",
            "6C Bi-Weave Shield",
        ),
        (
            "$hpt_multicannon_gimbal_medium_name;",
            "Multi-Cannon",
            "Medium Gimballed Multi-Cannon",
        ),
        (
            "$hpt_drunkmissilerack_fixed_medium_name;",
            "Pack-Hound",
            "Medium Fixed Pack-Hound",
        ),
        (
            "$hpt_plasmapointdefence_turret_tiny_name;",
            "Point Defence Turret",
            "Tiny Point Defence Turret",
        ),
        (
            "$mediumsmuggler01_armour_grade3_name;",
            "Military Grade Composite",
            "Military Grade Composite",
        ),
        (
            "$int_guardianpowerplant_size5_name;",
            "Guardian Power Plant",
            "Guardian Power Plant",
        ),
    ],
)
def test_the_games_name_is_prefixed_with_what_only_the_token_states(
    token: str, stated: str, expected: str
) -> None:
    assert _humaniser().module(token, stated) == expected


def test_a_stated_name_that_is_itself_a_token_is_not_used() -> None:
    """A real fighter bay line named itself by its own key; the decode stands."""
    module = _humaniser().module(
        "$int_fighterbay_size5_class1_free_name;",
        "$Int_FighterBay_Size5_Class1_Name; (Free)",
    )

    assert module == "5E Vessel Hangar Free"


def test_without_a_stated_name_the_token_is_decoded() -> None:
    assert _humaniser().module("int_sensors_size5_class2") == "5D Sensors"
    assert _humaniser().module("$int_sensors_size5_class2_name;", "") == "5D Sensors"


def _render(event_type: str, payload: dict[str, object]) -> str | None:
    # The general rule, not a hangar rule narrowed by a where-filter.
    (rule,) = [
        candidate
        for candidate in TomlConfigProvider(_TAXONOMY).load().rules_for(event_type)
        if candidate.where_field is None
    ]
    assert rule.text_template is not None
    renderer = JinjaTextTemplateRenderer(humaniser=_humaniser(), credits_filter=str)
    return renderer.render(rule.text_template, payload)


def test_a_module_purchase_row_uses_the_games_name() -> None:
    rendered = _render(
        "ModuleBuy",
        {
            "BuyItem": "$hpt_plasmapointdefence_turret_tiny_name;",
            "BuyItem_Localised": "Point Defence Turret",
            "BuyPrice": 17540,
        },
    )

    assert rendered == "Bought a Tiny Point Defence Turret for 17540."


@pytest.mark.parametrize("event_type", ["ModuleSell", "ModuleSellRemote"])
def test_a_module_sale_row_uses_the_games_name(event_type: str) -> None:
    rendered = _render(
        event_type,
        {
            "SellItem": "$int_hyperdrive_size5_class5_name;",
            "SellItem_Localised": "FSD",
            "SellPrice": 1000,
        },
    )

    assert rendered is not None and "5A FSD for 1000." in rendered


def test_a_purchase_line_without_a_stated_name_still_renders() -> None:
    rendered = _render(
        "ModuleBuy",
        {"BuyItem": "$int_sensors_size5_class2_name;", "BuyPrice": 9},
    )

    assert rendered == "Bought a 5D Sensors for 9."
