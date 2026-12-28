"""Bridge between the page and the core. No business rule here.

pywebview exposes the public methods to JavaScript, hence the underscores
everywhere else. Each method answers {"state": ...} or {"error": ...}.
"""

import base64
import functools
import json
import logging
import subprocess
import threading
from datetime import datetime, timedelta
from pathlib import Path

from . import __version__
from .config import DEFAULTS
from .core import editing, totals, updates
from .core.activity import DAY_STEPS, WEEK_STEPS, activity, level
from .core.billing import Billing, forgotten, month
from .core.files import conflicted_copies
from .core.journal import Journal, Line, manual_period
from .core.layout import FONTS, Layout, defaults
from .core.registry import ACTIVE, Dossiers, Tags
from .core.text import CoreError, normalize
from .core.timer import Timer
from .core.timesheet import (
    TEMPLATE_NAME, sheet_path, template_warnings,
)

log = logging.getLogger(__name__)
I18N = Path(__file__).parent / "ui" / "i18n"


def _exposed(method, query=False):
    """Wrap a gesture, answered with the new state, or a query, which has none."""

    @functools.wraps(method)
    def call(self, *args):
        # Each call from the page runs in its own thread.
        with self._lock:
            try:
                result = method(self, *args)
                return {"result": result} | ({} if query else {"state": self._state()})
            except CoreError as error:
                return {"error": {"code": error.code, "params": error.params}}
            except OSError as error:
                log.exception("file access")
                detail = f"{error.strerror or error} {error.filename or ''}".strip()
                return {"error": {"code": "file_error", "params": {"detail": detail}}}
            except Exception as error:
                log.exception("unexpected error")
                return {"error": {"code": "unexpected", "params": {"detail": repr(error)}}}

    return call


def _query(method):
    return _exposed(method, query=True)


def _line(data):
    """Raw bytes travel as Latin-1 text, which maps every byte."""
    return data and Line(data["year"], data["number"], data["raw"].encode("latin-1"))


def _line_data(line):
    return {"year": line.year, "number": line.number, "raw": line.raw.decode("latin-1")}


def _short(path):
    home = str(Path.home())
    text = str(path)
    return "~" + text[len(home):] if text.startswith(home + "/") else text


class Api:
    def __init__(self, config, now=datetime.now):
        self._config = config
        self._now = now
        self._lock = threading.RLock()
        self._pick_folder = lambda: None  # these three are set by the application
        self._arrange = lambda mini, on_top: None
        self._latest = None
        self._next_check = self._first_check()
        self._selected = None
        self._root = None
        if config["root"] and Path(config["root"]).is_dir():
            self._open_root(Path(config["root"]))

    def _open_root(self, root):
        journal, dossiers = Journal(root), Dossiers(root)
        timer = Timer(journal, dossiers)
        try:
            timer.restore(self._config["paused"])
        except (CoreError, OSError, KeyError, TypeError):
            log.exception("paused tasks not restored")
        self._root, self._journal, self._dossiers, self._timer = root, journal, dossiers, timer
        self._editor = editing.Editor(journal, dossiers, timer)
        self._tags = Tags(root)
        self._layout = Layout(root)
        self._billing = Billing(root, journal, dossiers, self._tags, timer)
        self._last_sheet = None

    # --- Called by the page ---

    @_exposed
    def refresh(self):
        pass

    @_exposed
    def select(self, client, dossier):
        self._selected = (client, dossier)

    @_exposed
    def use_suggested_root(self):
        root = self._suggested_root()
        root.mkdir(parents=True, exist_ok=True)
        self._set_root(root)

    @_exposed
    def choose_root(self):
        picked = self._pick_folder()
        if picked:
            self._set_root(Path(picked))

    @_exposed
    def set_language(self, language):
        if language in ("fr", "en"):
            self._config.set(language=language)

    @_exposed
    def set_theme(self, theme):
        if theme in ("light", "dark", "paper", "auto"):
            self._config.set(theme=theme)

    @_exposed
    def set_text_size(self, size):
        if size in ("normal", "large", "larger"):
            self._config.set(text_size=size)

    @_exposed
    def set_mini(self, mini):
        self._config.set(mini=bool(mini))
        self._arrange(*self._window_mode())

    @_exposed
    def set_on_top(self, on_top):
        self._config.set(on_top=bool(on_top))
        self._arrange(*self._window_mode())

    @_exposed
    def set_check_updates(self, enabled):
        self._config.set(check_updates=bool(enabled))

    @_exposed
    def set_day_hours(self, hours):
        if not totals.is_day_length(hours):
            raise CoreError("day_hours_invalid")
        self._config.set(day_hours=hours)

    @_exposed
    def hide_update(self):
        """Not again for this version."""
        self._config.set(hidden_update=self._config["latest"])

    @_query
    def copy_update_command(self):
        subprocess.run(["/usr/bin/pbcopy"], input=updates.COMMAND.encode(), check=True)

    def check_updates_now(self):
        # The lock is not held while GitHub answers: the timers stay usable.
        if not self._check_updates():
            return {"error": {"code": "update_failed", "params": {}}}
        return self.refresh()

    @_query
    def settings(self):
        names = sorted(p.name for p in self._root.glob("journal-[0-9][0-9][0-9][0-9].csv"))
        names += [n for n in ("dossiers.json", "tags.json", "timesheet.json") if (self._root / n).exists()]
        return {
            "files": names, "tags": list(self._tags.all().items()),
            "template": TEMPLATE_NAME, "has_template": (self._root / TEMPLATE_NAME).exists(),
            "warnings": self._template_warnings(),
            "day_hours": self._day_hours(),
            "check_updates": bool(self._config["check_updates"]),
            "last_check": self._config["last_check"],
        }

    @_query
    def open_template(self):
        """Open the template in Excel, or in the default application."""
        self._ensure_template()
        path = str(self._root / TEMPLATE_NAME)
        for command in (["-b", "com.microsoft.Excel", path], [path]):
            if subprocess.run(["/usr/bin/open", *command], capture_output=True).returncode == 0:
                return
        raise CoreError("open_failed", path=path)

    @_query
    def template_layout(self):
        """The choices of the "Customize" screen."""
        options, logo = self._layout.options(self._labels()), self._layout.logo()
        return {
            "options": options, "fonts": FONTS, "foreign": self._layout.is_foreign(),
            "logo": options["logo"] and logo
            and "data:image/png;base64," + base64.b64encode(logo).decode(),
        }

    @_query
    def default_layout(self):
        return defaults(self._labels())

    @_exposed
    def save_template(self, options, logo=None, replace=False):
        """`logo` is a new image, as a data URL. Return the name of the copy kept, if any."""
        try:
            image = base64.b64decode(logo.partition(",")[2], validate=True) if logo else None
        except ValueError as error:
            raise CoreError("logo_invalid") from error
        return self._layout.save(options, image, self._labels(), self._now().date(), replace)

    @_exposed
    def create_dossier(self, client, dossier):
        created = self._dossiers.create(client, dossier, self._now().date())
        self._selected = (created["client"], created["nom"])

    @_exposed
    def start(self, client, dossier, action, parallel=False):
        track = self._timer.start(client, dossier, action, self._now(), parallel)
        if not parallel:
            self._selected = (track.client, track.dossier)

    @_exposed
    def pause(self, track_id):
        self._timer.pause(track_id, self._now())

    @_exposed
    def resume(self, track_id):
        self._timer.resume(track_id, self._now())

    @_exposed
    def stop(self, track_id):
        self._timer.stop(track_id, self._now())

    @_exposed
    def adopt(self, client, dossier, action, started_at):
        """Show a slice left open. The journal is not modified."""
        self._timer.adopt(self._left_open(client, dossier, action, started_at))

    @_exposed
    def postpone(self, client, dossier, action, started_at):
        self._timer.postpone(self._left_open(client, dossier, action, started_at))

    @_exposed
    def close_left_open(self, client, dossier, action, started_at, day=None, end=None):
        """Close now, or at the given date and time."""
        item = self._left_open(client, dossier, action, started_at)
        now = self._now()
        if day:
            self._editor.close(item, self._moment(day, end), now)
        else:
            self._journal.close(item, max(now, item.started_at))

    @_query
    def preview_close(self, started_at, day, end):
        start, moment = datetime.fromisoformat(started_at), self._moment(day, end)
        editing.check_past(moment, self._now())
        return self._preview(start, moment)

    @_query
    def preview_slice(self, line, day, start, end):
        period = manual_period(
            editing.parse_day(day), editing.parse_time(start), editing.parse_time(end)
        )
        return self._preview(*period, _line(line))

    @_exposed
    def save_slice(self, line, client, dossier, action, day, start, end):
        self._editor.save(_line(line), client, dossier, action, day, start, end)

    @_exposed
    def delete_slice(self, line):
        self._editor.delete(_line(line))

    @_query
    def journal(self, dossier, period):
        """Rows of a period ("2026-12" or "2026"), latest first."""
        snapshot = self._journal.read()
        slices = snapshot.slices
        now = self._now()
        months = {s.date.isoformat()[:7] for s in slices} | {now.date().isoformat()[:7]}
        known = {(normalize(d["client"]), normalize(d["nom"])) for d in self._dossiers.all()}
        year = int(period[:4])
        lines = [i for i in (*slices, *snapshot.bad_lines) if i.line.year == year]
        rows = [
            s for s in slices
            if s.date.isoformat().startswith(period)
            and (not dossier or (s.client, s.dossier) == tuple(dossier))
        ]
        rows.sort(key=lambda s: s.started_at, reverse=True)
        return {
            "months": sorted(months, reverse=True),
            "dossiers": sorted(known | {(s.client, s.dossier) for s in slices}),
            "file": f"journal-{year}.csv",
            "lines": len(lines),
            "rows": [
                {
                    "line": _line_data(s.line),
                    "client": s.client, "dossier": s.dossier, "action": s.action,
                    "date": s.date.isoformat(), "start": s.start.strftime("%H:%M"),
                    "end": s.end and s.end.strftime("%H:%M"),
                    "minutes": None if s.is_open else totals.total([s], now),
                }
                for s in rows
            ],
            "bad": [
                {
                    "line": _line_data(b.line), "reason": b.reason, "value": b.value,
                    "fields": [*b.fields, *[""] * 6][:6],
                }
                for b in snapshot.bad_lines
            ],
        }

    @_query
    def activity(self, year=None, client=None, dossier=None, by_client=True, day=None):
        """One year of work. Shades are numbers, from 0 (nothing) to 5."""
        now = self._now()
        year = year or now.year
        found = activity(
            self._journal.read().slices, now, year, client, dossier, by_client,
            day and editing.parse_day(day),
        )
        closed = {
            (normalize(d["client"]), normalize(d["nom"]))
            for d in self._dossiers.all() if d["etat"] != ACTIVE
        }
        return {
            "year": year, "years": found.years,
            "total": found.total, "average": found.average, "long_days": found.long_days,
            "days": {
                d.isoformat(): [minutes, level(minutes, DAY_STEPS)]
                for d, minutes in found.days.items()
            },
            "parts": [
                {
                    "key": key, "minutes": sum(weeks), "closed": key in closed,
                    "dossiers": None if dossier else found.dossiers[key[0]],
                    "weeks": [[minutes, level(minutes, WEEK_STEPS)] for minutes in weeks],
                }
                for key, weeks in found.parts.items()
            ],
            "detail": [[*key, minutes] for key, minutes in found.detail.items()],
            "day_steps": DAY_STEPS, "week_steps": WEEK_STEPS,
        }

    @_query
    def projects(self):
        """The projects screen: registered ones, and those only in the journal."""
        now = self._now()
        slices = self._journal.read().slices
        by_dossier = {}
        for s in slices:
            by_dossier.setdefault((s.client, s.dossier), []).append(s)
        running = {(t.client, t.dossier) for t in self._timer.tracks if t.running}
        listed = []
        for entry in self._dossiers.all():
            key = (normalize(entry["client"]), normalize(entry["nom"]))
            own = by_dossier.pop(key, [])
            first = min((s.date.isoformat() for s in own), default=entry.get("cree_le"))
            listed.append({
                "client": key[0], "dossier": key[1], "active": entry["etat"] == ACTIVE,
                "note": entry.get("note") or "", "since": first,
                "closed_on": entry.get("cloture_le"),
                "minutes": totals.total(own, now), "running": key in running,
            })
        listed.sort(key=lambda d: (d["client"], d["dossier"]))
        return {"projects": listed, "unknown": sorted(by_dossier)}

    @_exposed
    def set_note(self, client, dossier, note):
        self._dossiers.set_note(client, dossier, note)

    @_query
    def closing_plan(self, client, dossier):
        plan = self._billing.plan_closing(client, dossier, self._now())
        return {
            "first": plan.first and plan.first.isoformat(), "last": plan.last.isoformat(),
            "replaces": plan.replaces, "running": plan.running,
            "exists": bool(plan.path and plan.path.exists()),
            "missing": list(plan.sheet.missing_actions) if plan.sheet else [],
            "forgotten": self._forgotten(plan.forgotten),
        }

    @_exposed
    def close_dossier(self, client, dossier, overwrite=False):
        self._ensure_template()
        self._last_sheet = self._billing.close(client, dossier, self._now(), overwrite)
        return self._last_sheet and self._sheet_name(self._last_sheet)

    @_exposed
    def reopen_dossier(self, client, dossier):
        self._dossiers.reopen(client, dossier)

    @_query
    def sheet(self, dossier, period, first=None, last=None):
        """The time sheets screen. `period` is "previous", "current" or "custom"."""
        today = self._now().date()
        entries = {
            (normalize(d["client"]), normalize(d["nom"])): d for d in self._dossiers.all()
        }
        choices = sorted(entries, key=lambda k: (entries[k]["etat"] != ACTIVE, k))
        key = next((k for k in (tuple(dossier or ()), self._selected) if k in entries), None)
        key = key or next(iter(choices), None)
        if period == "custom":
            first, last = editing.parse_day(first), editing.parse_day(last)
        else:
            first, last = month(today, -1 if period == "previous" else 0)
        view = {
            "dossiers": [[*k, entries[k]["etat"] == ACTIVE] for k in choices],
            "dossier": key, "first": first.isoformat(), "last": last.isoformat(),
            "tags": list(self._tags.all()),
        }
        if key is None:
            return view
        sheet = self._billing.sheet(*key, first, last)
        snapshot = self._journal.read()
        associations = self._tags.associations()
        path = sheet_path(self._root, *key, first, last)
        own = totals.of_dossier(snapshot.slices, *key)
        return view | {
            "actions": [
                {
                    "action": a, "minutes": minutes,
                    "tag": associations.get(a, {}).get("tag"),
                    "since": associations.get(a, {}).get("range_le"),
                }
                for a, minutes in sheet.actions.items()
            ],
            "days": [
                [d.isoformat(), list(cells.items()), sheet.day_total(d)]
                for d, cells in sheet.days.items()
            ],
            "total": sheet.total, "billed": sheet.billed,
            "missing": list(sheet.missing_actions),
            "open": len(sheet.open_slices), "unreadable": len(snapshot.bad_lines),
            "unfinished": last >= today,
            "forgotten": self._forgotten(forgotten(entries[key], own, first)),
            "path": self._sheet_name(path), "exists": path.exists(),
            "warnings": self._template_warnings(),
        }

    @_exposed
    def add_tag(self, tag):
        return self._tags.add(tag)

    @_exposed
    def assign_tag(self, action, tag):
        self._tags.assign(action, tag, self._now().date())

    @_exposed
    def generate_sheet(self, client, dossier, first, last, overwrite=False):
        created = self._ensure_template()
        self._last_sheet = self._billing.generate(
            client, dossier, editing.parse_day(first), editing.parse_day(last),
            self._now().date(), overwrite,
        )
        return {"path": self._sheet_name(self._last_sheet), "template_created": created}

    @_query
    def reveal_sheet(self):
        """Show the last generated file in the Finder."""
        if self._last_sheet:
            subprocess.run(["/usr/bin/open", "-R", str(self._last_sheet)], check=False)

    # --- Internal ---

    def _first_check(self):
        try:
            return datetime.fromisoformat(self._config["last_check"]) + timedelta(days=1)
        except (TypeError, ValueError):
            return datetime.min

    def _check_updates(self):
        tag = self._latest and self._latest()
        if not tag:
            return False
        with self._lock:
            now = self._now()
            self._next_check = now + timedelta(days=1)
            self._config.set(latest=tag, last_check=now.isoformat(timespec="minutes"))
        return True

    def _check_if_due(self):
        now = self._now()
        # A clock set back must not postpone the next check for months.
        due = now >= self._next_check or self._next_check - now > timedelta(days=1)
        if self._latest and self._config["check_updates"] and due:
            # Set before the answer: after a failure, wait for a day or the next launch.
            self._next_check = now + timedelta(days=1)
            threading.Thread(target=self._check_updates, daemon=True).start()

    def _update(self):
        tag = self._config["latest"]
        if not updates.is_newer(tag, __version__):
            return None
        return {
            "version": updates.number(tag), "page": updates.page(tag),
            "command": updates.COMMAND, "hidden": tag == self._config["hidden_update"],
        }

    def _window_mode(self):
        # Choosing the root folder takes the full window.
        return bool(self._config["mini"] and self._root), bool(self._config["on_top"])

    def _day_hours(self):
        hours = self._config["day_hours"]  # the file may have been edited by hand
        return hours if totals.is_day_length(hours) else DEFAULTS["day_hours"]

    def _template_warnings(self):
        try:
            return template_warnings(self._root)
        except CoreError as error:
            # A missing template is created on the way; a damaged one is not.
            return [] if error.code == "template_missing" else [error.code]

    def _labels(self):
        return json.loads((I18N / f"{self._config['language']}.json").read_text("utf-8"))

    def _ensure_template(self):
        return self._layout.create(self._labels())

    def _sheet_name(self, path):
        return str(path.relative_to(self._root.parent))

    @staticmethod
    def _forgotten(found):
        return found and {
            "minutes": found.minutes,
            "first": found.first.isoformat(), "last": found.last.isoformat(),
        }

    def _left_open(self, client, dossier, action, started_at):
        key = (client, dossier, action, datetime.fromisoformat(started_at))
        for item, _ in self._timer.left_open(self._journal.read()):
            if item.key == key:
                return item
        raise CoreError("slice_gone", action=action)

    @staticmethod
    def _moment(day, end):
        return datetime.combine(editing.parse_day(day), editing.parse_time(end))

    def _preview(self, start, end, ignore=None):
        found = editing.preview(self._journal.read().slices, start, end, ignore)
        return {
            "minutes": found.minutes, "lines": found.lines,
            "next_day": end.date() > start.date(),
            "overlaps": [
                {
                    "action": s.action, "start": s.start.strftime("%H:%M"),
                    "end": s.end and s.end.strftime("%H:%M"),
                }
                for s in found.overlaps
            ],
        }

    @staticmethod
    def _suggested_root():
        dropbox = Path.home() / "Dropbox"
        return (dropbox if dropbox.is_dir() else Path.home()) / "OpenTKeeper"

    def _set_root(self, root):
        if self._root and any(t.running for t in self._timer.tracks):
            raise CoreError("timer_busy")
        if root != self._root:
            self._config.set(root=str(root), paused=[])
            self._selected = None
            self._open_root(root)

    def _state(self):
        self._check_if_due()
        mini, on_top = self._window_mode()
        state = {
            "update": self._update(),
            "mini": mini, "on_top": on_top,
            "version": __version__,
            "language": self._config["language"],
            "theme": self._config["theme"],
            "text_size": self._config["text_size"],
            "root": None,
        }
        if self._root is None:
            configured = self._config["root"]
            return state | {
                "suggested_root": _short(self._suggested_root()),
                "missing_root": _short(configured) if configured else None,
            }
        now = self._now()
        today = now.date()
        snapshot = self._journal.read()
        slices = snapshot.slices
        lost = self._timer.sync(snapshot)
        self._config.set(paused=self._timer.paused())

        active = sorted(
            (normalize(d["client"]), normalize(d["nom"]))
            for d in self._dossiers.all()
            if d["etat"] == ACTIVE
        )
        main = next((t for t in self._timer.tracks if not t.parallel), None)
        selected = (main.client, main.dossier) if main else self._selected
        if not main and selected not in active:
            latest = sorted(slices, key=lambda s: s.started_at, reverse=True)
            used = [(s.client, s.dossier) for s in latest]
            selected = next((d for d in [*used, *active] if d in active), None)
        self._selected = selected

        cumulated = totals.of_dossier(slices, *selected) if selected else []
        first = min((s.date for s in cumulated), default=None)
        return state | {
            "root": _short(self._root),
            "dropbox": "Dropbox" in self._root.parts,
            "conflicts": conflicted_copies(self._root),
            "lost": [t.action for t in lost],
            "today": today.isoformat(),
            "dossiers": active,
            "selected": selected,
            "actions": totals.recent_actions(slices, *selected) if selected else [],
            "main": main and self._track(main),
            "parallel": [self._track(t) for t in self._timer.tracks if t.parallel],
            "left_open": [
                {
                    "client": s.client, "dossier": s.dossier, "action": s.action,
                    "started_at": s.started_at.isoformat(), "postponed": postponed,
                }
                for s, postponed in self._timer.left_open(snapshot)
            ],
            "minutes": {
                "today": totals.total(slices, now, today, today),
                "running": totals.total([s for s in slices if s.is_open], now, today, today),
                "month": totals.total(slices, now, today.replace(day=1), today),
                "dossier": totals.total(cumulated, now),
            },
            "dossier_days": totals.in_days(totals.total(cumulated, now), self._day_hours()),
            "since": first and first.isoformat(),
            "slices": [
                {
                    "client": s.client, "dossier": s.dossier, "action": s.action,
                    "start": s.start.strftime("%H:%M"),
                    "end": s.end and s.end.strftime("%H:%M"),
                    "minutes": None if s.is_open else totals.total([s], now),
                }
                for s in sorted(slices, key=lambda s: s.started_at)
                if s.date == today
            ],
        }

    @staticmethod
    def _track(track):
        return {
            "id": track.id, "client": track.client, "dossier": track.dossier,
            "action": track.action, "elapsed": track.elapsed,
            "started_at": track.started_at and track.started_at.isoformat(),
        }
