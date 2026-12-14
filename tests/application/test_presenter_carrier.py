"""Tests for the fleet carrier section: jumps made and the distance they covered.

A carrier jump is unlike a ship jump: the journal states where the carrier
arrived but never how far it came, so the distance is derived from the gaps
between consecutive stated positions rather than read outright. That leaves the
first jump of a session unmeasurable and these tests hold the report to saying
so instead of passing a short total off as the whole distance.
"""

from __future__ import annotations

from o7debrief.application.services.debrief_presenter import DebriefPresenter
from o7debrief.domain.model.rollups import ActivityRollup, CarrierRollup
from tests.application import domain_builders as build
from tests.application.fakes import number_format, spec


def _carrier_stats(
    rollup: CarrierRollup, labels=()
) -> dict[str, tuple[str, str | None]]:
    """Return the carrier stats as a label-to-(value, qualifier) mapping."""
    debrief = build.debrief(
        moments=(),
        activity=ActivityRollup(carrier=rollup, modes_used=()),
    )
    presenter = DebriefPresenter(spec(labels), number_format(), app_version="1.2.3")
    context = presenter.present(debrief).to_context()
    section = next(s for s in context["domains"] if s["key"] == "carrier")
    return {
        stat["label"]: (stat["value_display"], stat["qualifier"])
        for stat in section["stats"]
    }


def test_a_fully_measured_run_states_the_distance_plainly() -> None:
    stats = _carrier_stats(
        CarrierRollup(jumps=8, distance_ly=3296.15, legs_measured=8, legs_total=8)
    )

    assert stats["Carrier jumps"] == ("8", None)
    assert stats["Distance"] == ("3,296.2 ly", None)


def test_an_unmeasurable_first_leg_is_declared_rather_than_hidden() -> None:
    """Nine jumps, eight measurable: the report says which legs it covers.

    The qualification is a field of its own rather than part of the figure. As
    one string the pair could not be broken across lines and a long one ran out
    of its card and over the panel beside it.
    """
    stats = _carrier_stats(
        CarrierRollup(jumps=9, distance_ly=3296.15, legs_measured=8, legs_total=9)
    )

    assert stats["Distance"] == ("3,296.2 ly", "over 8 of 9 jumps")


def test_a_run_with_no_measured_leg_says_there_was_no_reading() -> None:
    """No leg measured is no reading, never a distance of nothing.

    A real session made one carrier jump with no stated origin and its report
    read "0.0 ly over 0 of 1 jumps", which says the carrier did not move. The
    slot has to hold something, so it says the journal gave no reading.
    """
    stats = _carrier_stats(
        CarrierRollup(jumps=3, distance_ly=0.0, legs_measured=0, legs_total=3)
    )

    assert stats["Distance"] == ("No reading", None)


def test_the_no_reading_wording_is_configurable() -> None:
    stats = _carrier_stats(
        CarrierRollup(jumps=1, distance_ly=0.0, legs_measured=0, legs_total=1),
        labels=(("label.carrier.distance_unknown", "Not measured"),),
    )

    assert stats["Distance"] == ("Not measured", None)


def test_the_partial_wording_is_configurable() -> None:
    """Nothing in the report hardcodes a display string."""
    stats = _carrier_stats(
        CarrierRollup(jumps=9, distance_ly=3296.15, legs_measured=8, legs_total=9),
        labels=(
            (
                "label.carrier.distance_partial",
                "across {measured}/{total} legs",
            ),
        ),
    )

    assert stats["Distance"] == ("3,296.2 ly", "across 8/9 legs")
