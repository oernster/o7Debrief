"""TomlConfigProvider: build a domain RollupSpec from the taxonomy TOML.

This adapter implements the application ``ConfigProvider`` port. It reads the
``debrief_taxonomy.toml`` file with the standard-library ``tomllib`` and maps it
into a domain ``RollupSpec``: a ``MomentRule`` per ``[[moment]]``, a ``ThresholdSet``
from ``[thresholds]`` and a flat label map assembled from the domain, mode and
rank tables. The label keys produced here match exactly the key convention the
application ``LabelResolver`` looks up, so titles, icons and rank-tier names
resolve from the taxonomy with no display string hardcoded in code.

The TOML uses lower-case keys (for example ``on_foot``) while the domain enums
use upper-case member names (``ON_FOOT``); the mappings below bridge the two.
Each moment carries two pieces of wording. Its ``text`` template is the row the
report should show, rendered later against the event payload. Its label is the
``kind`` titleised, a readable brace-free fallback used when a rule declares no
template or the payload cannot satisfy the one it declares.

British spelling is used in comments. No em dashes appear anywhere.
"""

from __future__ import annotations

import tomllib
from pathlib import Path
from typing import Any

from o7debrief.domain.rules.rollup_spec import MomentRule, RollupSpec, ThresholdSet
from o7debrief.domain.value_objects.enums import (
    ActivityDomain,
    ActivityMode,
    MomentKind,
)
from o7debrief.infrastructure.render.journal_names import HumaniseVocabulary

__all__ = ["TomlConfigProvider"]

# Top-level taxonomy tables and array-of-tables names.
_META = "meta"
_DOMAIN = "domain"
_MODES = "modes"
_MOMENT = "moment"
_THRESHOLDS = "thresholds"
_RANK = "rank"

# Keys within tables.
_KEY = "key"
_TITLE = "title"
_ICON = "icon"
# Optional prose a domain section shows beneath its stats, stating what the
# figures do not cover.
_NOTE = "note"
_LABEL = "label"
_TAG = "tag"
_TIERS = "tiers"
_EVENT = "event"
_KIND = "kind"
_DOMAIN_FIELD = "domain"
_MODE_FIELD = "mode"
_MAGNITUDE_FIELD = "magnitude_field"
_CREDITS_FIELD = "credits_field"
_CREDITS_ARRAY_FIELD = "credits_array_field"
_CREDITS_ITEM_FIELDS = "credits_item_fields"
_COINS_FIELD = "coins_field"
_SPEND_FIELD = "spend_field"
_WHERE_FIELD = "where_field"
_WHERE_CONTAINS = "where_contains"
# A payload key that must merely be present for the rule to apply. It tells
# apart events that differ by which fields they carry rather than by what those
# fields say.
_WHERE_PRESENT = "where_present"
# The moment's row wording. Every [[moment]] has declared one since the taxonomy
# was written; nothing read the key, so it parsed and was discarded and every
# row in every report fell back to its kind label instead.
_TEXT = "text"
# Whether the moment earns a timeline row. A rule that omits the key does, so
# only a rule that says false (one row per refined tonne) is kept out.
_TIMELINE = "timeline"
_IN_TIMELINE_BY_DEFAULT = True
_ONCE_PER = "once_per"
_SCHEMA_VERSION = "schema_version"
_APP_NAME = "app_name"
_LICENSE = "license"

# The [humanise] table and its keys: the vocabulary that decodes the journal's
# internal tokens into English. Absent keys fall back to the vocabulary's own
# defaults, so a taxonomy without the table still loads and simply title-cases.
_HUMANISE = "humanise"
_DROP_PREFIXES = "drop_prefixes"
_DROP_SUFFIXES = "drop_suffixes"
_TOKEN_OPEN = "token_open"
_TOKEN_CLOSE = "token_close"
_DROP_CATEGORIES = "drop_categories"
_RATINGS = "ratings"
_WORDS = "words"
_MOUNTS = "mounts"
_SIZES = "sizes"
_SIZE_TOKEN = "size_token"
_CLASS_TOKEN = "class_token"
_GRADE_TOKEN = "grade_token"
_RATED_FORMAT = "rated_format"
_GRADED_FORMAT = "graded_format"
_UNRATED_FORMAT = "unrated_format"

# Threshold keys, matching the ThresholdSet fields.
_LONG_JUMP_LY = "long_jump_ly"
_BIG_PAYOUT_CREDITS = "big_payout_credits"
_HIGH_VALUE_EXOBIO_CREDITS = "high_value_exobio_credits"

# Label-key templates. These mirror the application LabelResolver convention
# exactly so what we write here is what the resolver reads back.
_DOMAIN_TITLE_KEY = "domain.{key}.title"
_DOMAIN_ICON_KEY = "domain.{key}.icon"
_DOMAIN_NOTE_KEY = "domain.{key}.note"
_MODE_LABEL_KEY = "mode.{mode}.label"
_MODE_ICON_KEY = "mode.{mode}.icon"
_MODE_TAG_KEY = "mode.{mode}.tag"
_LADDER_TITLE_KEY = "rank.{key}.title"
_TIER_NAME_KEY = "rank.{key}.tier.{index}"
# Footer values are read by the presenter via the generic label namespace.
_FOOTER_APP_NAME_KEY = "label.footer.app_name"
_FOOTER_LICENSE_KEY = "label.footer.license"

# Mapping from a taxonomy mode key to its ActivityMode member name. The "foot"
# key maps to ON_FOOT, which an upper-casing rule alone would not produce.
_MODE_TO_ENUM_NAME = {
    "ship": "SHIP",
    "srv": "SRV",
    "slv": "SLV",
    "slf": "SLF",
    "foot": "ON_FOOT",
}

# Tokens for deriving a readable moment label from a kind name.
_KEY_DELIM = "_"
_SPACE = " "

# Schema version is exposed as a string by the port.
_SCHEMA_VERSION_FALLBACK = ""


def _titleise(token: str) -> str:
    """Return a readable title from an enum-style token (snake to Title Case)."""
    return token.replace(_KEY_DELIM, _SPACE).title()


def _domain_from(name: str) -> ActivityDomain:
    """Return the ActivityDomain for a lower-case taxonomy domain key."""
    return ActivityDomain[name.upper()]


def _kind_from(name: str) -> MomentKind:
    """Return the MomentKind for a lower-case taxonomy kind key."""
    return MomentKind[name.upper()]


def _mode_from(name: str) -> ActivityMode:
    """Return the ActivityMode for a lower-case taxonomy mode key."""
    return ActivityMode[_MODE_TO_ENUM_NAME[name]]


class TomlConfigProvider:
    """A ``ConfigProvider`` that parses the taxonomy TOML into a RollupSpec.

    The configuration path is injected (a string or Path). The file is read
    lazily on each ``load``/``schema_version`` call so a freshly edited taxonomy
    is always reflected; there is no module-level state and no caching that
    could serve a stale spec.
    """

    def __init__(self, config_path: Path | str) -> None:
        self._config_path = Path(config_path)

    def _read(self) -> dict[str, Any]:
        """Read and parse the taxonomy file into a plain dict."""
        with self._config_path.open("rb") as handle:
            return tomllib.load(handle)

    def schema_version(self) -> str:
        """Return the schema version declared in the taxonomy ``[meta]``."""
        data = self._read()
        meta = data.get(_META, {})
        return str(meta.get(_SCHEMA_VERSION, _SCHEMA_VERSION_FALLBACK))

    def humanise_vocabulary(self) -> HumaniseVocabulary:
        """Build the token-to-English vocabulary from the ``[humanise]`` table.

        A taxonomy with no such table yields the vocabulary's own defaults,
        which title-case every token part and decorate nothing. That is a
        readable result rather than a crash; it also keeps this adapter working
        against an older taxonomy file.
        """
        table = self._read().get(_HUMANISE, {})
        defaults = HumaniseVocabulary()
        return HumaniseVocabulary(
            drop_prefixes=tuple(table.get(_DROP_PREFIXES, ())),
            drop_suffixes=tuple(table.get(_DROP_SUFFIXES, ())),
            token_open=table.get(_TOKEN_OPEN, defaults.token_open),
            token_close=table.get(_TOKEN_CLOSE, defaults.token_close),
            drop_categories=tuple(table.get(_DROP_CATEGORIES, ())),
            ratings=tuple(table.get(_RATINGS, ())),
            words=dict(table.get(_WORDS, {})),
            mounts=dict(table.get(_MOUNTS, {})),
            sizes=dict(table.get(_SIZES, {})),
            size_token=table.get(_SIZE_TOKEN, defaults.size_token),
            class_token=table.get(_CLASS_TOKEN, defaults.class_token),
            grade_token=table.get(_GRADE_TOKEN, defaults.grade_token),
            rated_format=table.get(_RATED_FORMAT, defaults.rated_format),
            graded_format=table.get(_GRADED_FORMAT, defaults.graded_format),
            unrated_format=table.get(_UNRATED_FORMAT, defaults.unrated_format),
        )

    def load(self) -> RollupSpec:
        """Build the full RollupSpec from the parsed taxonomy."""
        data = self._read()
        meta = data.get(_META, {})
        return RollupSpec(
            schema_version=str(meta.get(_SCHEMA_VERSION, _SCHEMA_VERSION_FALLBACK)),
            rules=_build_rules(data),
            thresholds=_build_thresholds(data),
            labels=_build_labels(data),
        )


def _where_tokens(value: Any) -> tuple[str, ...]:
    """Normalise a taxonomy where_contains value to a tuple of tokens.

    The taxonomy may write a single string or a list of strings; both become a
    tuple. An absent value (None) becomes the empty tuple, meaning no filter.
    """
    if value is None:
        return ()
    if isinstance(value, str):
        return (value,)
    return tuple(value)


def _build_rules(data: dict[str, Any]) -> tuple[MomentRule, ...]:
    """Build a MomentRule for each ``[[moment]]`` entry in the taxonomy."""
    rules: list[MomentRule] = []
    for moment in data.get(_MOMENT, []):
        rules.append(
            MomentRule(
                event_type=moment[_EVENT],
                kind=_kind_from(moment[_KIND]),
                domain=_domain_from(moment[_DOMAIN_FIELD]),
                mode=_mode_from(moment[_MODE_FIELD]),
                magnitude_field=moment.get(_MAGNITUDE_FIELD),
                credits_field=moment.get(_CREDITS_FIELD),
                credits_array_field=moment.get(_CREDITS_ARRAY_FIELD),
                credits_item_fields=tuple(moment.get(_CREDITS_ITEM_FIELDS, ())),
                coins_field=moment.get(_COINS_FIELD),
                spend_field=moment.get(_SPEND_FIELD),
                where_field=moment.get(_WHERE_FIELD),
                where_contains=_where_tokens(moment.get(_WHERE_CONTAINS)),
                where_present=moment.get(_WHERE_PRESENT),
                text_template=moment.get(_TEXT),
                in_timeline=moment.get(_TIMELINE, _IN_TIMELINE_BY_DEFAULT),
                once_per=moment.get(_ONCE_PER),
            )
        )
    return tuple(rules)


def _build_thresholds(data: dict[str, Any]) -> ThresholdSet:
    """Build the ThresholdSet from the ``[thresholds]`` table."""
    table = data.get(_THRESHOLDS, {})
    return ThresholdSet(
        long_jump_ly=table[_LONG_JUMP_LY],
        big_payout_credits=table[_BIG_PAYOUT_CREDITS],
        high_value_exobio_credits=table[_HIGH_VALUE_EXOBIO_CREDITS],
    )


def _domain_labels(data: dict[str, Any]) -> list[tuple[str, str]]:
    """Return title, icon and note label pairs for every ``[[domain]]`` entry.

    The note is optional and was not read here at all, so a section could not
    state what its figures leave out however plainly the taxonomy said it. Only
    a declared note is emitted, since an empty one is how the resolver spells
    "no note".
    """
    pairs: list[tuple[str, str]] = []
    for domain in data.get(_DOMAIN, []):
        key = domain[_KEY]
        pairs.append((_DOMAIN_TITLE_KEY.format(key=key), domain[_TITLE]))
        pairs.append((_DOMAIN_ICON_KEY.format(key=key), domain[_ICON]))
        note = domain.get(_NOTE)
        if note:
            pairs.append((_DOMAIN_NOTE_KEY.format(key=key), note))
    return pairs


def _mode_labels(data: dict[str, Any]) -> list[tuple[str, str]]:
    """Return label, icon and tag pairs for every ``[modes.*]`` table."""
    pairs: list[tuple[str, str]] = []
    modes = data.get(_MODES, {})
    for mode_key, mode in modes.items():
        pairs.append((_MODE_LABEL_KEY.format(mode=mode_key), mode[_LABEL]))
        pairs.append((_MODE_ICON_KEY.format(mode=mode_key), mode[_ICON]))
        pairs.append((_MODE_TAG_KEY.format(mode=mode_key), mode[_TAG]))
    return pairs


def _rank_labels(data: dict[str, Any]) -> list[tuple[str, str]]:
    """Return title and per-tier name pairs for every ``[[rank]]`` ladder."""
    pairs: list[tuple[str, str]] = []
    for rank in data.get(_RANK, []):
        key = rank[_KEY]
        pairs.append((_LADDER_TITLE_KEY.format(key=key), rank[_TITLE]))
        for index, tier_name in enumerate(rank[_TIERS]):
            pairs.append((_TIER_NAME_KEY.format(key=key, index=index), tier_name))
    return pairs


def _moment_labels(data: dict[str, Any]) -> list[tuple[str, str]]:
    """Return an event-type to readable-label pair for every ``[[moment]]``.

    The label is the moment's ``kind`` titleised (for example ``scan_body`` to
    "Scan Body"). It is the fallback wording, used when a rule declares no text
    template or the event payload cannot satisfy the one it declares.
    """
    pairs: list[tuple[str, str]] = []
    for moment in data.get(_MOMENT, []):
        pairs.append((moment[_EVENT], _titleise(moment[_KIND])))
    return pairs


def _meta_labels(data: dict[str, Any]) -> list[tuple[str, str]]:
    """Return footer label pairs (app name and licence) from ``[meta]``."""
    meta = data.get(_META, {})
    pairs: list[tuple[str, str]] = []
    app_name = meta.get(_APP_NAME)
    if app_name is not None:
        pairs.append((_FOOTER_APP_NAME_KEY, str(app_name)))
    licence = meta.get(_LICENSE)
    if licence is not None:
        pairs.append((_FOOTER_LICENSE_KEY, str(licence)))
    return pairs


def _build_labels(data: dict[str, Any]) -> tuple[tuple[str, str], ...]:
    """Assemble the full flat label map from every contributing table."""
    pairs: list[tuple[str, str]] = []
    pairs.extend(_domain_labels(data))
    pairs.extend(_mode_labels(data))
    pairs.extend(_rank_labels(data))
    pairs.extend(_moment_labels(data))
    pairs.extend(_meta_labels(data))
    return tuple(pairs)
