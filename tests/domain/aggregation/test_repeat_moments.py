"""A body scanned several times in one debrief is one body scanned.

The game writes a ``Scan`` event each time a body is scanned, so the same body
can appear more than once: an automatic scan on arrival, then a detailed one.
Across a real history that was 1,140 scan events for 862 distinct bodies, so a
count of events overstated the bodies scanned by about a third. A rule naming a
``once_per`` field keeps only the earliest moment for each value of that field;
the count and the log then agree on what happened.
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

_BODY = "BodyName"
_RING = "Lupus Dark Region BQ-Y d66 10 A Ring"
_MOON = "Lupus Dark Region BQ-Y d66 10 a"


def _at(sec: int) -> EventTime:
    return EventTime.parse(f"2024-01-01T10:00:{sec:02d}Z")


def _scan_rule(once_per: str | None = _BODY) -> MomentRule:
    return MomentRule(
        event_type="Scan",
        kind=MomentKind.SCAN_BODY,
        domain=ActivityDomain.EXPLORATION,
        mode=ActivityMode.SHIP,
        magnitude_field=None,
        credits_field=None,
        once_per=once_per,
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


def _scan(sec: int, body: str | None, scan_type: str = "AutoScan") -> RawEvent:
    fields: tuple[tuple[str, object], ...] = (("ScanType", scan_type),)
    if body is not None:
        fields = ((_BODY, body),) + fields
    return RawEvent("Scan", _at(sec), fields)


def _debrief(*events: RawEvent, once_per: str | None = _BODY):
    spec = _spec(_scan_rule(once_per))
    window = SessionWindow(start=_at(0), end=_at(59), clean_shutdown=True)
    commander = CommanderId(fid="F1", name="Jameson")
    return assemble(commander, window, build_moments(events, spec), (), spec)


def test_a_body_scanned_twice_counts_once_and_logs_once() -> None:
    debrief = _debrief(_scan(18, _RING), _scan(19, _RING, "Detailed"))

    assert debrief.activity.exploration.bodies_scanned == 1
    assert len(debrief.moments) == 1


def test_the_earliest_scan_of_a_body_is_the_one_kept() -> None:
    """Order handed in is not trusted; the earliest event stands for the body."""
    debrief = _debrief(_scan(19, _RING, "Detailed"), _scan(18, _RING))

    assert debrief.moments[0].occurred_at == _at(18)


def test_different_bodies_are_each_counted() -> None:
    debrief = _debrief(_scan(18, _RING), _scan(19, _MOON), _scan(20, _RING))

    assert debrief.activity.exploration.bodies_scanned == 2


def test_a_scan_naming_no_body_is_never_merged_with_another() -> None:
    """Without the field there is nothing to say two scans were the same body."""
    debrief = _debrief(_scan(18, None), _scan(19, None))

    assert debrief.activity.exploration.bodies_scanned == 2


def test_a_rule_without_once_per_keeps_every_moment() -> None:
    debrief = _debrief(_scan(18, _RING), _scan(19, _RING), once_per=None)

    assert debrief.activity.exploration.bodies_scanned == 2
