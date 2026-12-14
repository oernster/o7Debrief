"""Tally refined commodities by the name a reader knows them by.

A refinery writes one event per tonne, naming the commodity twice: ``Type`` is
the game's internal key ("$tritium_name;") and ``Type_Localised`` the readable
name ("Tritium"). Every refine event in the measured journals carried both, so
the readable name is preferred and the key is the fallback rather than the norm.
A moment naming neither is left out of the tally rather than given a name; it
still counts towards the refined total, which is a count of events.

This module belongs to the domain layer and imports the standard library and
domain symbols only.
"""

from __future__ import annotations

from collections import Counter

from o7debrief.domain.model.conceptual_moment import ConceptualMoment
from o7debrief.domain.value_objects.enums import MomentKind

__all__ = ["refined_by_commodity"]

# Payload fields naming the commodity, most readable first.
_COMMODITY_FIELDS = ("Type_Localised", "Type")


def _commodity(moment: ConceptualMoment) -> str | None:
    """Return the most readable commodity name the moment carries; else None."""
    fields = dict(moment.detail)
    for name in _COMMODITY_FIELDS:
        value = fields.get(name)
        if isinstance(value, str) and value.strip():
            return value
    return None


def _most_tonnes_first(entry: tuple[str, int]) -> tuple[int, str]:
    """Order by tonnage descending, then by name so ties read the same each run."""
    name, tonnes = entry
    return (-tonnes, name)


def refined_by_commodity(
    moments: tuple[ConceptualMoment, ...],
) -> tuple[tuple[str, int], ...]:
    """Return (commodity, tonnes) pairs for the refine moments, largest first.

    Each refine event is one tonne, so the tonnage is the count of events.
    """
    tally = Counter(
        name
        for moment in moments
        if moment.kind is MomentKind.REFINE and (name := _commodity(moment)) is not None
    )
    return tuple(sorted(tally.items(), key=_most_tonnes_first))
