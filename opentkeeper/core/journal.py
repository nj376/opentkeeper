"""The journal: one CSV file per year, one line per time slice.

Lines are kept as raw bytes and only the targeted one is ever rewritten, so
unreadable lines and hand-made formatting survive every write.
"""

import re
import threading
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from pathlib import Path

from .files import read_bytes, write_bytes
from .text import CoreError, clean_label, normalize

HEADER = "client;dossier;action;date;debut;fin"
BOM = b"\xef\xbb\xbf"
FILE_NAME = re.compile(r"journal-(\d{4})\.csv")
DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
TIME = re.compile(r"([01][0-9]|2[0-3]):[0-5][0-9]")
LAST_MINUTE = time(23, 59)


@dataclass(frozen=True)
class Line:
    """Where a line was read. `raw` detects that it has changed since."""

    year: int
    number: int  # 1-based, header included, as shown by a text editor
    raw: bytes


@dataclass(frozen=True)
class Slice:
    client: str
    dossier: str
    action: str
    date: date
    start: time
    end: time | None
    line: Line

    @property
    def is_open(self):
        return self.end is None

    @property
    def started_at(self):
        return datetime.combine(self.date, self.start)

    @property
    def key(self):
        """Identity of an open slice, stable when line numbers shift."""
        return (self.client, self.dossier, self.action, self.started_at)


@dataclass(frozen=True)
class BadLine:
    line: Line
    reason: str  # code translated by the interface
    value: str
    fields: tuple[str, ...]  # raw fields, to prefill the correction form


@dataclass(frozen=True)
class Snapshot:
    slices: tuple[Slice, ...]
    bad_lines: tuple[BadLine, ...]


def to_minute(moment):
    return moment.replace(second=0, microsecond=0)


def split_at_midnight(start, end):
    """Cut [start, end] into (date, start, end) pieces, one per day.

    A piece followed by another ends at 23:59, which drops one minute per
    night: this is the rule of the specification.
    """
    start, end = to_minute(start), to_minute(end)
    if end < start:
        raise CoreError("end_before_start")
    pieces = []
    while start.date() < end.date():
        pieces.append((start.date(), start.time(), LAST_MINUTE))
        start = datetime.combine(start.date() + timedelta(days=1), time())
    if start < end or not pieces:
        pieces.append((start.date(), start.time(), end.time()))
    return pieces


def manual_period(day, start, end):
    """Manual entry has a single date: an end before the start is the next day."""
    first = datetime.combine(day, start)
    last = datetime.combine(day, end)
    return first, last + timedelta(days=1) if last < first else last


def _parse(line):
    raw = line.raw.removeprefix(BOM).rstrip(b"\r\n")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        text = raw.decode("utf-8", "replace")
        return BadLine(line, "encoding", text, tuple(text.split(";")))
    fields = tuple(f.strip() for f in text.split(";"))

    def bad(reason, value):
        return BadLine(line, reason, value, fields)

    if len(fields) != 6:
        return bad("field_count", str(len(fields)))
    client, dossier, action = map(normalize, fields[:3])
    if not (client and dossier and action):
        return bad("empty_field", "")
    day, start, end = fields[3:]
    try:
        if not DATE.fullmatch(day):
            raise ValueError
        parsed_day = date.fromisoformat(day)
    except ValueError:
        return bad("date", day)
    if not TIME.fullmatch(start):
        return bad("start", start)
    if end and not TIME.fullmatch(end):
        return bad("end", end)
    parsed_start = time.fromisoformat(start)
    parsed_end = time.fromisoformat(end) if end else None
    if parsed_end is not None and parsed_end < parsed_start:
        return bad("end_before_start", end)
    return Slice(client, dossier, action, parsed_day, parsed_start, parsed_end, line)


def _is_header(raw):
    text = raw.removeprefix(BOM).decode("utf-8", "replace")
    return [f.strip().lower() for f in text.split(";")] == HEADER.split(";")


class Journal:
    """Every method reads the files again: nothing is cached between calls."""

    def __init__(self, root):
        self.root = Path(root)
        self._lock = threading.RLock()

    def _path(self, year):
        return self.root / f"journal-{year:04d}.csv"

    def _lines(self, year):
        data = read_bytes(self._path(year))
        # Not splitlines(): it would also cut on a lone \r.
        return re.findall(rb"[^\n]*\n|[^\n]+", data or b"")

    def _write(self, year, lines):
        write_bytes(self._path(year), b"".join(lines))

    def read(self):
        slices, bad_lines = [], []
        with self._lock:
            years = sorted(
                int(m[1]) for p in self.root.iterdir() if (m := FILE_NAME.fullmatch(p.name))
            )
            for year in years:
                for number, raw in enumerate(self._lines(year), 1):
                    if number == 1 and _is_header(raw):
                        continue
                    if not raw.removeprefix(BOM).strip():
                        continue
                    parsed = _parse(Line(year, number, raw))
                    (slices if isinstance(parsed, Slice) else bad_lines).append(parsed)
        return Snapshot(tuple(slices), tuple(bad_lines))

    def add(self, client, dossier, action, start, end=None):
        """Append a slice, open if `end` is None, cut at midnight if needed."""
        with self._lock:
            by_year = self._encode(client, dossier, action, start, end)
            # Latest year first, see replace().
            for year in sorted(by_year, reverse=True):
                self._append(year, by_year[year])

    def replace(self, line, client, dossier, action, start, end=None):
        """Rewrite one line in place, whether it was readable or not."""
        with self._lock:
            by_year = self._encode(client, dossier, action, start, end)
            self._locate(line)  # refuse before writing anything
            here = by_year.pop(line.year, [])
            # Other years first: an interruption then leaves a visible
            # duplicate instead of losing time.
            for year in sorted(by_year, reverse=True):
                self._append(year, by_year[year])
            self._substitute(line, here)

    def close(self, open_slice, end):
        """Fill the end of an open slice."""
        s = open_slice
        self.replace(s.line, s.client, s.dossier, s.action, s.started_at, end)

    def delete(self, line):
        """Remove one line. The interface asks for confirmation first."""
        with self._lock:
            self._substitute(line, [])

    @staticmethod
    def _encode(client, dossier, action, start, end):
        labels = [
            clean_label(client, "client"),
            clean_label(dossier, "dossier"),
            clean_label(action, "action"),
        ]
        if end is None:
            pieces = [(start.date(), start.time(), None)]
        else:
            pieces = split_at_midnight(start, end)
        by_year = {}
        for day, first, last in pieces:
            stop = last.strftime("%H:%M") if last else ""
            text = ";".join([*labels, day.isoformat(), first.strftime("%H:%M"), stop])
            by_year.setdefault(day.year, []).append(text.encode("utf-8"))
        return by_year

    def _append(self, year, new):
        lines = self._lines(year)
        if not lines:
            lines = [HEADER.encode() + b"\n"]
        eol = b"\r\n" if lines[0].endswith(b"\r\n") else b"\n"
        if not lines[-1].endswith(b"\n"):
            lines[-1] += eol
        self._write(year, lines + [text + eol for text in new])

    def _locate(self, line):
        """Return (lines, index), following a line that moved in the file."""
        lines = self._lines(line.year)
        index = line.number - 1
        if index < len(lines) and lines[index] == line.raw:
            return lines, index
        # Identical lines are interchangeable, so the first match will do.
        wanted = line.raw.rstrip(b"\r\n")
        for index, raw in enumerate(lines):
            if raw.rstrip(b"\r\n") == wanted:
                return lines, index
        raise CoreError("line_changed", year=line.year, number=line.number)

    def _substitute(self, line, new):
        lines, index = self._locate(line)
        eol = b"\r\n" if lines[index].endswith(b"\r\n") else b"\n"
        lines[index : index + 1] = [text + eol for text in new]
        self._write(line.year, lines)
