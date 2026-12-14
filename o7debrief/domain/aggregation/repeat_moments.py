"""Keep one moment for a thing that happened more than once.

The game writes an event each time a body is scanned, so the same body can be
scanned twice within minutes: an automatic scan on arrival, then a detailed one.
Counting events then counts the body twice. A rule naming a ``once_per`` field
gives each such moment a key (the body's name); this keeps the earliest moment
for each kind and key so the count and the log both say one body.

A moment with no key is always kept, since nothing shows it repeats another.
"""

from __future__ import annotations

from o7debrief.domain.model.conceptual_moment import ConceptualMoment
from o7debrief.domain.value_objects.enums import MomentKind

__all__ = ["first_of_each"]


def first_of_each(
    moments: tuple[ConceptualMoment, ...],
) -> tuple[ConceptualMoment, ...]:
    """Return the moments with each keyed repeat reduced to its earliest.

    The order handed in is kept for every moment that stays. The earliest is
    chosen by event time rather than by position, so a caller passing moments
    out of order still keeps the first time the thing happened.
    """
    earliest: dict[tuple[MomentKind, str], ConceptualMoment] = {}
    for moment in moments:
        if moment.once_key is None:
            continue
        key = (moment.kind, moment.once_key)
        held = earliest.get(key)
        if held is None or moment.occurred_at.epoch_s < held.occurred_at.epoch_s:
            earliest[key] = moment
    return tuple(
        moment
        for moment in moments
        if moment.once_key is None or earliest[(moment.kind, moment.once_key)] is moment
    )
