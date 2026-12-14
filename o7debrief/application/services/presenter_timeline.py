"""Timeline builders for the presenter: the session log and its categories.

Each moment the taxonomy keeps in the timeline becomes one formatted row, most
recent first. A rule can keep its moments out: a refinery writes one event per
tonne, so those moments count towards the Mining section and earn no row.

This module is application-layer and imports only application symbols. It
reads the domain moments by attribute (duck typing), so it never imports the
domain. Split out of ``presenter_sections`` to keep that module within the line
limit.
"""

from __future__ import annotations

from o7debrief.application.dto.debrief_view import TimelineCategory, TimelineEntry
from o7debrief.application.services.day_grouping import with_day_separators
from o7debrief.application.services.label_resolver import mode_string_from_name
from o7debrief.application.services.presenter_domains import DOMAIN_ORDER
from o7debrief.application.services.timeline_text import row_text

__all__ = ["build_timeline", "build_timeline_categories"]

# Journal field naming the star system an event occurred in. This is the
# journal's vocabulary (mirrored by the domain), declared here so this module
# stays free of a domain import.
_STAR_SYSTEM_FIELD = "StarSystem"


def _moment_system(moment) -> str | None:
    """Return the star system named in a moment's detail, if any."""
    for key, value in moment.detail:
        if key == _STAR_SYSTEM_FIELD and isinstance(value, str) and value.strip():
            return value
    return None


def _timeline_entry(moment, fmt, resolver, renderer) -> TimelineEntry:
    """Build one formatted timeline entry from a single moment.

    The row's icon is the moment's activity (domain) glyph, so it shows what
    was done; the control mode rides along as the compact tag and full label.
    The row text comes from ``timeline_text.row_text``, which assembles death,
    ship-launched-vehicle, bounty and mission rows itself and words every other
    row from the moment's taxonomy template. The formatter is handed on so a
    mission row can show its coins; the renderer so a template can be rendered.
    """
    mode = mode_string_from_name(moment.mode.name)
    instant = moment.occurred_at.iso_utc
    return TimelineEntry(
        time_display=fmt.time(instant),
        day_display=fmt.date(instant),
        day_key=fmt.day_key(instant),
        month_key=fmt.month_key(instant),
        mode=mode,
        mode_label=resolver.mode_label(mode),
        mode_tag=resolver.mode_tag(mode),
        icon=resolver.domain_icon(moment.domain.name.lower()),
        category_key=moment.domain.name.lower(),
        text=row_text(moment, resolver, fmt, renderer),
        system=_moment_system(moment),
    )


def _entries(moments, fmt, resolver, renderer) -> tuple[TimelineEntry, ...]:
    """Return one formatted entry per moment, in the order given."""
    return tuple(_timeline_entry(moment, fmt, resolver, renderer) for moment in moments)


def _shown_newest_first(debrief) -> tuple:
    """Return the moments the taxonomy keeps in the timeline, newest first."""
    return tuple(moment for moment in reversed(debrief.moments) if moment.in_timeline)


def build_timeline(debrief, fmt, resolver, renderer=None) -> tuple[TimelineEntry, ...]:
    """Build one timeline entry per shown moment, most recent first."""
    return with_day_separators(
        _entries(_shown_newest_first(debrief), fmt, resolver, renderer)
    )


def build_timeline_categories(
    debrief, fmt, resolver, renderer=None
) -> tuple[TimelineCategory, ...]:
    """Group the timeline by activity domain, in the canonical domain order.

    Each category carries only its own moments, most recent first, so the
    report can offer per-category views beside the full session log.
    Domains with no moments this session are omitted.
    """
    grouped: dict[str, list] = {}
    for moment in _shown_newest_first(debrief):
        key = moment.domain.name.lower()
        grouped.setdefault(key, []).append(moment)
    categories: list[TimelineCategory] = []
    for key in DOMAIN_ORDER:
        moments = grouped.get(key)
        if not moments:
            continue
        entries = with_day_separators(_entries(moments, fmt, resolver, renderer))
        categories.append(
            TimelineCategory(
                key=key,
                label=resolver.domain_title(key),
                icon=resolver.domain_icon(key),
                count=len(entries),
                entries=entries,
            )
        )
    return tuple(categories)
