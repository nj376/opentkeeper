"""One year of work, day by day, for everything, a client or a project."""

from collections import Counter
from dataclasses import dataclass
from datetime import date

from .totals import daily_minutes

# Hours that open each shade. They never depend on the data: the same shade is
# the same load for one project or for all of them, whatever the year.
DAY_STEPS = (2, 4, 6, 8)
WEEK_STEPS = (5, 10, 20, 30)


def level(minutes, steps):
    """0 without work, then 1 to len(steps) + 1."""
    return 1 + sum(minutes >= hours * 60 for hours in steps) if minutes else 0


def week_of(day):
    """Column of a day in its year; weeks start on Monday."""
    first = date(day.year, 1, 1)
    return ((day - first).days + first.weekday()) // 7


@dataclass(frozen=True)
class Activity:
    years: list[int]  # with work, and the current one
    days: dict[date, int]  # minutes of each worked day
    parts: dict[tuple[str, ...], list[int]]  # minutes per week, largest total first
    dossiers: dict[str, int]  # number of projects worked on, per client
    detail: dict[tuple[str, str, str], int]  # minutes of the chosen day

    @property
    def total(self):
        return sum(self.days.values())

    @property
    def average(self):
        return round(self.total / len(self.days)) if self.days else 0

    @property
    def long_days(self):
        return sum(m >= DAY_STEPS[-1] * 60 for m in self.days.values())


def activity(slices, now, year, client=None, dossier=None, by_client=True, day=None):
    """Parts are clients or projects, the projects of a client, or the actions of a project."""
    years = sorted({s.date.year for s in slices} | {now.year})
    days, detail, parts, dossiers = Counter(), Counter(), {}, {}
    weeks = week_of(date(year, 12, 31)) + 1
    for s in slices:
        if (client and s.client != client) or (dossier and s.dossier != dossier):
            continue
        if dossier:
            part = (s.action,)
        else:
            part = (s.client,) if by_client and not client else (s.client, s.dossier)
        for worked, minutes in daily_minutes(s, now):
            if worked.year != year or not minutes:
                continue
            days[worked] += minutes
            parts.setdefault(part, [0] * weeks)[week_of(worked)] += minutes
            dossiers.setdefault(s.client, set()).add(s.dossier)
            if worked == day:
                detail[s.client, s.dossier, s.action] += minutes
    return Activity(
        years, dict(sorted(days.items())),
        dict(sorted(parts.items(), key=lambda p: (-sum(p[1]), p[0]))),
        {name: len(found) for name, found in dossiers.items()},
        dict(detail.most_common()),
    )
