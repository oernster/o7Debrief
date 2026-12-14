"""The commodity rows name what was refined, bought or sold in English.

The journal states a commodity twice: ``Type`` is the game's internal key and
``Type_Localised`` is the name a player reads. A refinery event's key is a
token (``$tritium_name;``), so a row rendered from ``Type`` printed that token
into every report. A market event's key is plain lowercase and its localised
name is present on some lines only, so the row prefers the localised name and
falls back to the key when there is none. Every key seen bare in a real journal
is one lowercase word ("tritium", "steel"), so the fallback title-cases it the
way a raw material is title-cased; a report naming Tritium in its Mining card
no longer sells "tritium" two rows down.

The payloads below are copied from real journal lines; the templates are the
shipped taxonomy's own, so a template that drifts back to ``Type`` fails here.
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


def _renderer() -> JinjaTextTemplateRenderer:
    """The renderer as the app builds it, with the taxonomy's own humaniser."""
    vocabulary = TomlConfigProvider(_TAXONOMY).humanise_vocabulary()
    return JinjaTextTemplateRenderer(humaniser=NameHumaniser(vocabulary))


def _template_for(event_type: str) -> str:
    rule = TomlConfigProvider(_TAXONOMY).load().rule_for(event_type)
    assert rule is not None
    return rule.text_template


@pytest.mark.parametrize(
    ("event_type", "payload", "expected"),
    [
        (
            "MiningRefined",
            {"Type": "$tritium_name;", "Type_Localised": "Tritium"},
            "Refined a tonne of Tritium.",
        ),
        (
            "MiningRefined",
            {"Type": "$liquidoxygen_name;", "Type_Localised": "Liquid oxygen"},
            "Refined a tonne of Liquid oxygen.",
        ),
        (
            "MarketSell",
            {
                "Type": "lowtemperaturediamond",
                "Type_Localised": "Low Temp. Diamonds",
                "Count": 15,
                "TotalSale": 1759440,
            },
            "Sold 15 t of Low Temp. Diamonds for 1759440 Cr.",
        ),
        (
            "MarketSell",
            {"Type": "gold", "Count": 5, "TotalSale": 300000},
            "Sold 5 t of Gold for 300000 Cr.",
        ),
        (
            "MarketBuy",
            {
                "Type": "medicaldiagnosticequipment",
                "Type_Localised": "Medical Diagnostic Equipment",
                "Count": 50,
                "BuyPrice": 148,
            },
            "Bought 50 t of Medical Diagnostic Equipment at 148 Cr each.",
        ),
        (
            "MarketBuy",
            {"Type": "tritium", "Count": 77, "BuyPrice": 2565},
            "Bought 77 t of Tritium at 2565 Cr each.",
        ),
    ],
)
def test_a_commodity_row_reads_the_localised_name_first(
    event_type: str, payload: dict[str, object], expected: str
) -> None:
    rendered = _renderer().render(_template_for(event_type), payload)

    assert rendered == expected
