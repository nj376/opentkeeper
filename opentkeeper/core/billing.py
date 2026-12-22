"""Time sheets of a project over a period, and closing of a project."""

import dataclasses
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

from .journal import split_at_midnight, to_minute
from .registry import closing_start
from .text import CoreError
from .timesheet import check_template, generate, sheet_path
from .totals import Sheet, build_sheet, of_dossier, total


def month(today, offset=0):
    """First and last day of the current month, or of another one."""
    index = today.year * 12 + today.month - 1 + offset
    first = date(index // 12, index % 12 + 1, 1)
    following = date((index + 1) // 12, (index + 1) % 12 + 1, 1)
    return first, following - timedelta(days=1)


@dataclass(frozen=True)
class Forgotten:
    """Closed time that no time sheet covers."""

    minutes: int
    first: date
    last: date


def forgotten(entry, slices, before):
    """Time of the project before a day, missing from every time sheet.

    A time sheet only vouches for the days before it was generated: work may
    have gone on that very day.
    """
    sheets = [
        tuple(date.fromisoformat(s[k]) for k in ("debut", "fin", "generee_le"))
        for s in entry["timesheets"]
    ]
    missing = [
        s for s in slices
        if not s.is_open and s.date < before and s.end > s.start
        and not any(first <= s.date <= last and s.date < made for first, last, made in sheets)
    ]
    if not missing:
        return None
    days = [s.date for s in missing]
    return Forgotten(total(missing, None), min(days), max(days))


@dataclass(frozen=True)
class ClosingPlan:
    first: date | None  # None when there is nothing left to put on a time sheet
    last: date
    replaces: bool  # starts over a time sheet generated before its period was over
    sheet: Sheet | None
    path: Path | None
    running: int
    forgotten: Forgotten | None


class Billing:
    def __init__(self, root, journal, dossiers, tags, timer):
        self.root, self.journal, self.dossiers = Path(root), journal, dossiers
        self.tags, self.timer = tags, timer

    def sheet(self, client, dossier, first, last):
        if last < first:
            raise CoreError("period_reversed")
        slices = self.journal.read().slices
        return build_sheet(slices, client, dossier, first, last, self.tags.mapping())

    def generate(self, client, dossier, first, last, today, overwrite=False):
        self.dossiers.get(client, dossier)  # refuse before writing the file
        sheet = self.sheet(client, dossier, first, last)
        path = generate(self.root, sheet, client, dossier, first, last, overwrite)
        self.dossiers.record_timesheet(client, dossier, first, last, today)
        return path

    def plan_closing(self, client, dossier, now):
        """What closing would do. Nothing is written."""
        entry = self.dossiers.require_active(client, dossier)
        snapshot = self.journal.read()
        if any((s.client, s.dossier) == (client, dossier)
               for s, _ in self.timer.left_open(snapshot)):
            # Stopping it now could bill whole nights: its real end comes first.
            raise CoreError("left_open_first", client=client, dossier=dossier)
        slices, running = [], 0
        for s in of_dossier(snapshot.slices, client, dossier):
            if not s.is_open:
                slices.append(s)
                continue
            running += 1  # counted as if stopped now
            end = max(to_minute(now), s.started_at)
            slices += [
                dataclasses.replace(s, date=d, start=a, end=b)
                for d, a, b in split_at_midnight(s.started_at, end)
            ]
        today = now.date()
        start, replaces = closing_start(entry, min((s.date for s in slices), default=None))
        lost = forgotten(entry, slices, start) if start else None
        sheet = path = None
        if start and start <= today:
            sheet = build_sheet(slices, client, dossier, start, today, self.tags.mapping())
            if sheet.days or sheet.missing_actions:
                path = sheet_path(self.root, client, dossier, start, today)
        if path is None:
            start, replaces, sheet = None, False, None
        return ClosingPlan(start, today, replaces, sheet, path, running, lost)

    def close(self, client, dossier, now, overwrite=False):
        """Stop the timers, write the last time sheet, then close for good.

        Whatever can be refused is checked first, and the project stays active
        if the time sheet fails. Return the path, or None without a time sheet.
        """
        plan = self.plan_closing(client, dossier, now)
        path = None
        if plan.sheet:
            if plan.sheet.missing_actions:
                raise CoreError(
                    "actions_without_tag", actions=", ".join(plan.sheet.missing_actions)
                )
            check_template(self.root)
            if plan.path.exists() and not overwrite:
                raise CoreError("timesheet_exists", path=str(plan.path))
        self.timer.stop_dossier(client, dossier, now)
        if plan.sheet:
            path = self.generate(client, dossier, plan.first, plan.last, now.date(), overwrite)
        self.dossiers.close(client, dossier, now.date())
        return path
