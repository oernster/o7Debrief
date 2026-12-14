"""The Mining section names each commodity refined; the timeline omits refining.

A refinery reports one tonne at a time, so a session wrote hundreds of rows
reading "Refined a tonne of Tritium." The section now states the tonnage per
commodity instead and the taxonomy keeps those moments out of the timeline.
"""

from __future__ import annotations

from dataclasses import replace

from o7debrief.application.services.debrief_presenter import DebriefPresenter
from o7debrief.domain.model.rollups import ActivityRollup, MiningRollup
from o7debrief.domain.value_objects.enums import ActivityDomain, MomentKind
from tests.application import domain_builders as build
from tests.application.fakes import number_format, spec


def _context(moments=(), mining: MiningRollup | None = None) -> dict:
    debrief = build.debrief(
        moments=moments,
        activity=ActivityRollup(mining=mining, modes_used=()),
    )
    presenter = DebriefPresenter(spec(), number_format(), app_version="1.2.3")
    return presenter.present(debrief).to_context()


def _mining_stats(mining: MiningRollup) -> list[tuple[str, str]]:
    section = next(
        s for s in _context(mining=mining)["domains"] if s["key"] == "mining"
    )
    return [(stat["label"], stat["value_display"]) for stat in section["stats"]]


def test_the_section_lists_each_commodity_in_tonnes_after_the_total() -> None:
    stats = _mining_stats(
        MiningRollup(refined=1412, by_commodity=(("Tritium", 1316), ("Bromellite", 96)))
    )

    assert stats == [
        ("Refined", "1,412"),
        ("Tritium", "1,316 t"),
        ("Bromellite", "96 t"),
    ]


def test_a_session_with_no_named_commodity_shows_the_total_alone() -> None:
    assert _mining_stats(MiningRollup(refined=0)) == [("Refined", "0")]


def _refine(second: int, *, in_timeline: bool):
    moment = build.moment(MomentKind.REFINE, ActivityDomain.MINING, second)
    return replace(moment, in_timeline=in_timeline)


def test_a_moment_kept_out_of_the_timeline_has_no_row_or_category() -> None:
    bounty = build.moment(MomentKind.BOUNTY, ActivityDomain.COMBAT, 3)
    context = _context(
        moments=(_refine(1, in_timeline=False), _refine(2, in_timeline=False), bounty)
    )

    rows = [row for row in context["timeline"] if not row["day_separator"]]
    assert [row["category_key"] for row in rows] == ["combat"]
    keys = [category["key"] for category in context["timeline_categories"]]
    assert keys == ["combat"]


def test_a_moment_left_in_the_timeline_keeps_its_row() -> None:
    context = _context(moments=(_refine(1, in_timeline=True),))

    rows = [row for row in context["timeline"] if not row["day_separator"]]
    assert [row["category_key"] for row in rows] == ["mining"]
