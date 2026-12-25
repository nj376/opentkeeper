"""Durations, counters and time sheet figures. Everything is in whole minutes."""

from dataclasses import dataclass, field
from datetime import date, datetime
from unicodedata import combining, normalize

from .journal import Slice, split_at_midnight, to_minute


def _minutes(start, end):
    return (end.hour * 60 + end.minute) - (start.hour * 60 + start.minute)


def daily_minutes(item, now):
    """(date, minutes) pairs; an open slice runs until `now`, over several days."""
    if not item.is_open:
        return [(item.date, _minutes(item.start, item.end))]
    end = max(to_minute(now), item.started_at)
    return [(d, _minutes(a, b)) for d, a, b in split_at_midnight(item.started_at, end)]


def total(slices, now, first=date.min, last=date.max):
    """Overlapping slices each count in full."""
    return sum(
        minutes
        for item in slices
        for day, minutes in daily_minutes(item, now)
        if first <= day <= last
    )


def of_dossier(slices, client, dossier):
    return [s for s in slices if (s.client, s.dossier) == (client, dossier)]


def recent_actions(slices, client, dossier):
    """Labels already used on a project, latest first."""
    ordered = sorted(
        of_dossier(slices, client, dossier), key=lambda s: s.started_at, reverse=True
    )
    return list(dict.fromkeys(s.action for s in ordered))


def overlapping(slices, start, end, ignore=None):
    """Closed or open slices sharing time with [start, end], for a mere notice."""
    found = []
    for s in slices:
        s_end = datetime.max if s.is_open else datetime.combine(s.date, s.end)
        if s.line != ignore and s.started_at < end and start < s_end:
            found.append(s)
    return found


def is_day_length(hours):
    """Hours in a working day, as set by the user."""
    return isinstance(hours, (int, float)) and 1 <= hours <= 24


def in_days(minutes, day_hours):
    return round(minutes / 60 / day_hours, 2)


def billed_hours(minutes):
    """Every started hour is due."""
    return -(-minutes // 60)


@dataclass(frozen=True)
class Sheet:
    days: dict[date, dict[str, int]]  # worked days in order, tags from A to Z
    missing_actions: tuple[str, ...]  # to be filed under a tag first
    open_slices: tuple[Slice, ...]  # in the period but not counted
    actions: dict[str, int] = field(default_factory=dict)  # minutes, tagged or not
    # Under each (day, tag), the minutes of its actions from A to Z.
    details: dict[tuple[date, str], dict[str, int]] = field(default_factory=dict)

    def day_total(self, day):
        return sum(self.days[day].values())

    @property
    def total(self):
        return sum(map(self.day_total, self.days))

    @property
    def billed(self):
        return billed_hours(self.total)

    @property
    def tags(self):
        """Minutes of the whole period for each tag, from A to Z."""
        found = {}
        for cells in self.days.values():
            for tag, minutes in cells.items():
                found[tag] = found.get(tag, 0) + minutes
        return dict(sorted(found.items(), key=_alphabetical))


def _alphabetical(item):
    """RÉUNION comes with RE, not after RZ."""
    return "".join(c for c in normalize("NFD", item[0]) if not combining(c)), item[0]


def build_sheet(slices, client, dossier, first, last, tag_of):
    """Figures of a time sheet. `tag_of` maps actions to tags."""
    selected = [
        s for s in of_dossier(slices, client, dossier) if first <= s.date <= last
    ]
    closed = sorted(
        (s for s in selected if not s.is_open), key=lambda s: (s.date, s.start)
    )
    days, missing, actions, details = {}, {}, {}, {}
    for s in closed:
        minutes = _minutes(s.start, s.end)
        if not minutes:
            continue  # started and stopped within the same minute
        actions[s.action] = actions.get(s.action, 0) + minutes
        tag = tag_of.get(s.action)
        if tag is None:
            missing[s.action] = None
            continue
        cells = days.setdefault(s.date, {})
        cells[tag] = cells.get(tag, 0) + minutes
        detail = details.setdefault((s.date, tag), {})
        detail[s.action] = detail.get(s.action, 0) + minutes
    days = {day: dict(sorted(cells.items(), key=_alphabetical)) for day, cells in days.items()}
    return Sheet(
        days, tuple(missing), tuple(s for s in selected if s.is_open), actions,
        {key: dict(sorted(d.items(), key=_alphabetical)) for key, d in details.items()},
    )
