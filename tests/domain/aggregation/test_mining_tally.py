"""A mining session is summarised per commodity rather than tonne by tonne.

The journal writes one ``MiningRefined`` event per tonne, so a long session
holds hundreds of them. The rollup folds them into a tonnage per commodity,
named the way a reader names it: ``Type_Localised`` ("Tritium") where the event
carries it, else the internal ``Type``. Whether a moment earns a timeline row at
all is the taxonomy's call, carried from the rule onto the moment.
"""

from __future__ import annotations

from o7debrief.domain.aggregation.debrief_assembler import assemble
from o7debrief.domain.aggregation.moment_factory import build_moments
from o7debrief.domain.model.raw_event import RawEvent
from o7debrief.domain.rules.rollup_spec import MomentRule, RollupSpec, ThresholdSet
from o7debrief.domain.value_objects.commander_id import CommanderId
from o7debrief.domain.value_objects.enums import (
    ActivityDomain,
    ActivityMode,
    MomentKind,
)
from o7debrief.domain.value_objects.event_time import EventTime
from o7debrief.domain.value_objects.session_window import SessionWindow


def _at(sec: int) -> EventTime:
    return EventTime.parse(f"2024-01-01T10:00:{sec:02d}Z")


def _refine_rule(*, in_timeline: bool = True) -> MomentRule:
    return MomentRule(
        event_type="MiningRefined",
        kind=MomentKind.REFINE,
        domain=ActivityDomain.MINING,
        mode=ActivityMode.SHIP,
        magnitude_field=None,
        credits_field=None,
        in_timeline=in_timeline,
    )


def _spec(rule: MomentRule) -> RollupSpec:
    return RollupSpec(
        schema_version="1",
        rules=(rule,),
        thresholds=ThresholdSet(
            long_jump_ly=20.0,
            big_payout_credits=1000000,
            high_value_exobio_credits=5000000,
        ),
        labels=(),
    )


def _refined(sec: int, *fields: tuple[str, object]) -> RawEvent:
    return RawEvent("MiningRefined", _at(sec), fields)


def _tritium(sec: int) -> RawEvent:
    return _refined(sec, ("Type", "$tritium_name;"), ("Type_Localised", "Tritium"))


def _bromellite(sec: int) -> RawEvent:
    return _refined(
        sec, ("Type", "$bromellite_name;"), ("Type_Localised", "Bromellite")
    )


def _mining(*events: RawEvent):
    spec = _spec(_refine_rule())
    moments = build_moments(events, spec)
    window = SessionWindow(start=_at(0), end=_at(59), clean_shutdown=True)
    commander = CommanderId(fid="F1", name="Jameson")
    return assemble(commander, window, moments, (), spec).activity.mining


def test_each_commodity_is_totalled_most_tonnes_first() -> None:
    mining = _mining(_bromellite(1), _tritium(2), _tritium(3), _tritium(4))

    assert mining.refined == 4
    assert mining.by_commodity == (("Tritium", 3), ("Bromellite", 1))


def test_commodities_with_equal_tonnage_are_ordered_by_name() -> None:
    mining = _mining(_tritium(1), _bromellite(2))

    assert mining.by_commodity == (("Bromellite", 1), ("Tritium", 1))


def test_a_commodity_without_a_readable_name_falls_back_to_its_key() -> None:
    mining = _mining(_refined(1, ("Type", "painite")))

    assert mining.by_commodity == (("painite", 1),)


def test_a_refine_naming_no_commodity_is_counted_but_not_tallied() -> None:
    """A tonne the journal does not name still counts; it is not invented a name."""
    mining = _mining(_refined(1), _tritium(2))

    assert mining.refined == 2
    assert mining.by_commodity == (("Tritium", 1),)


def test_a_moment_carries_its_rules_timeline_setting() -> None:
    shown = build_moments((_tritium(1),), _spec(_refine_rule()))
    hidden = build_moments((_tritium(1),), _spec(_refine_rule(in_timeline=False)))

    assert shown[0].in_timeline is True
    assert hidden[0].in_timeline is False
