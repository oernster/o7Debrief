"""Data-only rollup specification: how raw events become conceptual moments.

A ``RollupSpec`` is a pure configuration object (no behaviour beyond
lookups). It is supplied by an outer layer so the aggregation functions
stay free of hardcoded event mappings, field names and thresholds.
"""

from __future__ import annotations

from dataclasses import dataclass

from o7debrief.domain.value_objects.enums import (
    ActivityDomain,
    ActivityMode,
    MomentKind,
)

__all__ = ["MomentRule", "RollupSpec", "ThresholdSet"]


@dataclass(frozen=True, slots=True)
class MomentRule:
    """Maps one journal event type to a classified moment.

    ``magnitude_field`` and ``credits_field`` name the raw-event fields to
    read for the moment's magnitude and scalar credit delta; either may be
    ``None`` when the event carries no such value.

    ``coins_field`` names a second, distinct currency field read alongside the
    credit one (Operations pay a Merc Coins reward on ``MissionCompleted``). It
    is a separate channel on purpose: coins are not credits and must never fold
    into the session's net-credits figure. It may be ``None`` when the event
    pays no coins. The Merc Coins reward is new game content absent from the
    published journal schema, so its journal key is configured here (in the
    taxonomy) rather than assumed in code; if the live journal spells it
    differently, only the taxonomy value changes.

    Some events spread their credit value across a nested array rather than a
    single key (an exobiology sale lists each sample under ``BioData``). For
    those, ``credits_array_field`` names the array and ``credits_item_fields``
    names the per-entry numeric keys to sum. When ``credits_array_field`` is
    set it takes precedence over ``credits_field``.

    Some journal events are shared across many subjects and only become the
    conceptual moment when one payload field carries a distinguishing token.
    A ``ModuleBuy`` becomes a Vessel Hangar purchase only when its bought-item
    name contains ``fighterbay``; a ``LaunchFighter`` is a Nomad deployment
    only when its loadout is one of the Nomad variants. For those, ``where_field``
    names the payload key to inspect and ``where_contains`` is a tuple of
    case-insensitive substrings, any one of which appearing in that field
    satisfies the filter. When ``where_field`` is unset or ``where_contains`` is
    empty the rule matches every occurrence.

    ``where_present`` names a payload key that must simply BE there, whatever
    its value. Some events are told apart by the presence of a field rather
    than by its content: an ``EngineerCraft`` that applies an experimental
    effect carries ``ApplyExperimentalEffect`` and an ordinary grade roll does
    not, while both carry the blueprint and grade. Without it the two were one
    kind and a module's experimental was counted as a modification. It composes
    with the token filter: a rule declaring both must satisfy both.

    ``text_template`` is the taxonomy's row wording for this moment: a template
    rendered against the raw event payload so a row can state what actually
    happened rather than merely naming its kind. It rides the rule (data) rather
    than living in code, which is the whole point of the taxonomy. It is
    ``None`` for a rule that declares no wording; the reader then falls back to
    the moment's label. The template was declared in the taxonomy from the
    start but was not carried here, so every row in every report fell back to
    its label: 261 engineering rolls all read "Engineer Craft" and named neither
    blueprint, grade nor engineer.
    """

    event_type: str
    kind: MomentKind
    domain: ActivityDomain
    mode: ActivityMode
    magnitude_field: str | None
    credits_field: str | None
    credits_array_field: str | None = None
    credits_item_fields: tuple[str, ...] = ()
    coins_field: str | None = None
    # Names the payload key holding what the event cost. Kept apart from
    # ``credits_field``, which is income: a purchase routed through that one
    # counts as money banked and one large enough raised the major-payout
    # milestone for buying a drive.
    spend_field: str | None = None
    where_field: str | None = None
    where_contains: tuple[str, ...] = ()
    where_present: str | None = None
    text_template: str | None = None
    # Whether the moment earns a row of its own in the timeline. A refinery
    # writes one event per tonne, so a mining session printed hundreds of
    # identical rows; such a rule says false and its section states the totals.
    in_timeline: bool = True
    # Names the payload field that says two events were the same thing. The game
    # writes a Scan each time a body is scanned, so one body could count twice;
    # a rule naming BodyName here keeps only the earliest moment for each body.
    once_per: str | None = None


@dataclass(frozen=True, slots=True)
class ThresholdSet:
    """Named thresholds that distinguish notable moments from routine ones."""

    long_jump_ly: float
    big_payout_credits: int
    high_value_exobio_credits: int


@dataclass(frozen=True, slots=True)
class RollupSpec:
    """The full event-to-moment specification for one schema version."""

    schema_version: str
    rules: tuple[MomentRule, ...]
    thresholds: ThresholdSet
    labels: tuple[tuple[str, str], ...]

    def rule_for(self, event_type: str) -> MomentRule | None:
        """Return the first rule matching ``event_type``; ``None`` if absent."""
        for rule in self.rules:
            if rule.event_type == event_type:
                return rule
        return None

    def rules_for(self, event_type: str) -> tuple[MomentRule, ...]:
        """Return all rules matching ``event_type``, in declaration order.

        A single journal event can map to different moments depending on a
        payload field (a ``LaunchFighter`` is a Nomad deployment or a fighter
        deployment by its loadout). The caller tries these in order and uses the
        first whose where-filter matches, so ordering in the taxonomy decides
        precedence.
        """
        return tuple(rule for rule in self.rules if rule.event_type == event_type)

    def label_for(self, key: str, default: str) -> str:
        """Return the configured label for ``key``; else ``default``."""
        for label_key, label_value in self.labels:
            if label_key == key:
                return label_value
        return default
