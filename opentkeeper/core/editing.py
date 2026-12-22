"""Manual entry and correction of slices, and closing of those left open."""

from dataclasses import dataclass
from datetime import date, datetime, time

from .journal import DATE, TIME, Slice, manual_period, split_at_midnight
from .text import CoreError, normalize
from .totals import overlapping


def parse_day(text):
    try:
        if DATE.fullmatch(text):
            return date.fromisoformat(text)
    except ValueError:
        pass
    raise CoreError("date_invalid")


def parse_time(text):
    if not TIME.fullmatch(text):
        raise CoreError("time_invalid")
    return time.fromisoformat(text)


@dataclass(frozen=True)
class Preview:
    minutes: int
    lines: int  # more than one when cut at midnight
    overlaps: tuple[Slice, ...]


def preview(slices, start, end, ignore=None):
    """What saving [start, end] would do, before anything is written."""
    pieces = split_at_midnight(start, end)
    minutes = sum(
        (b.hour * 60 + b.minute) - (a.hour * 60 + a.minute) for _, a, b in pieces
    )
    return Preview(minutes, len(pieces), tuple(overlapping(slices, start, end, ignore)))


def check_past(end, now):
    if end > now:
        raise CoreError("end_in_future")


def find(snapshot, line):
    """The slice or unreadable line read at `line`, even if it moved since."""
    items = [*snapshot.slices, *snapshot.bad_lines]
    same = [i for i in items if i.line.year == line.year and i.line.raw == line.raw]
    if not same:
        raise CoreError("line_changed", year=line.year, number=line.number)
    return min(same, key=lambda i: abs(i.line.number - line.number))


class Editor:
    def __init__(self, journal, dossiers, timer):
        self.journal, self.dossiers, self.timer = journal, dossiers, timer

    def save(self, line, client, dossier, action, day, start, end):
        """Add a slice (`line` is None) or correct an existing line."""
        client, dossier = normalize(client), normalize(dossier)
        old = find(self.journal.read(), line) if line else None
        was_open = isinstance(old, Slice) and old.is_open
        unchanged = isinstance(old, Slice) and (old.client, old.dossier) == (client, dossier)
        if not unchanged:
            # Correcting a slice of a closed project is fine, adding one is not.
            self.dossiers.require_active(client, dossier)
        day, start = parse_day(day), parse_time(start)
        if end:
            first, last = manual_period(day, start, parse_time(end))
        elif was_open:
            first, last = datetime.combine(day, start), None
        else:
            raise CoreError("end_required")
        if old is None:
            self.journal.add(client, dossier, action, first, last)
            return
        self.journal.replace(old.line, client, dossier, action, first, last)
        if was_open:
            key = None if last else (client, dossier, normalize(action), first)
            self.timer.corrected(old.key, key)

    def delete(self, line):
        old = find(self.journal.read(), line)
        self.journal.delete(old.line)
        if isinstance(old, Slice) and old.is_open:
            self.timer.corrected(old.key, None)

    def close(self, open_slice, end, now):
        """Give a slice left open its real end."""
        check_past(end, now)
        self.journal.close(open_slice, end)
