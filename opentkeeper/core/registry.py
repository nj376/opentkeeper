"""dossiers.json and tags.json. Unknown keys added by hand are preserved."""

import json
import threading
from datetime import date, timedelta
from pathlib import Path

from .files import read_bytes, write_bytes
from .text import CoreError, clean_label, normalize

ACTIVE = "actif"
CLOSED = "cloture"


def _is_date(value):
    try:
        date.fromisoformat(value)
    except (TypeError, ValueError):
        return False
    return True


class _JsonFile:
    name = ""
    empty = {}

    def __init__(self, root):
        self.path = Path(root) / self.name
        self._lock = threading.RLock()

    def _load(self):
        raw = read_bytes(self.path)
        if raw is None:
            return json.loads(json.dumps(self.empty))
        try:
            data = json.loads(raw.decode("utf-8-sig"))
            valid = isinstance(data, dict) and self._valid(data)
        except (ValueError, KeyError, TypeError, AttributeError):
            valid = False
        if not valid:
            # Every write starts with a load, so a damaged file is never replaced.
            raise CoreError("json_invalid", file=self.name)
        return data

    def _save(self, data):
        text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
        write_bytes(self.path, text.encode("utf-8"))


class Dossiers(_JsonFile):
    name = "dossiers.json"
    empty = {"format": 1, "dossiers": []}

    @staticmethod
    def _valid(data):
        for d in data["dossiers"]:
            if not (
                normalize(d["client"])
                and normalize(d["nom"])
                and d["etat"] in (ACTIVE, CLOSED)
                and all(
                    _is_date(sheet[k])
                    for sheet in d["timesheets"]
                    for k in ("debut", "fin", "generee_le")
                )
            ):
                return False
        return isinstance(data["dossiers"], list)

    @staticmethod
    def _find(data, client, nom):
        wanted = (normalize(client), normalize(nom))
        for d in data["dossiers"]:
            if (normalize(d["client"]), normalize(d["nom"])) == wanted:
                return d
        return None

    def _require(self, data, client, nom):
        found = self._find(data, client, nom)
        if found is None:
            raise CoreError("dossier_unknown", client=client, dossier=nom)
        return found

    def all(self):
        return self._load()["dossiers"]

    def get(self, client, nom):
        return self._require(self._load(), client, nom)

    def require_active(self, client, nom):
        found = self.get(client, nom)
        if found["etat"] != ACTIVE:
            raise CoreError("dossier_closed", client=client, dossier=nom)
        return found

    def create(self, client, nom, today):
        client, nom = clean_label(client, "client"), clean_label(nom, "dossier")
        with self._lock:
            data = self._load()
            existing = self._find(data, client, nom)
            if existing:
                # The journal could not tell a new project from its closed namesake.
                closed = existing["etat"] == CLOSED
                code = "dossier_exists_closed" if closed else "dossier_exists"
                raise CoreError(code, client=client, dossier=nom)
            created = {
                "client": client,
                "nom": nom,
                "etat": ACTIVE,
                "cree_le": today.isoformat(),
                "cloture_le": None,
                "note": "",
                "timesheets": [],
            }
            data["dossiers"].append(created)
            self._save(data)
            return created

    def set_note(self, client, nom, note):
        with self._lock:
            data = self._load()
            self._require(data, client, nom)["note"] = note.strip()
            self._save(data)

    def close(self, client, nom, today):
        """The caller has stopped the timers and generated the time sheet."""
        with self._lock:
            data = self._load()
            found = self._require(data, client, nom)
            if found["etat"] == CLOSED:
                raise CoreError("dossier_closed", client=client, dossier=nom)
            found["etat"] = CLOSED
            found["cloture_le"] = today.isoformat()
            self._save(data)

    def reopen(self, client, nom):
        """Active again, with its slices and its past time sheets."""
        with self._lock:
            data = self._load()
            found = self._require(data, client, nom)
            found.update(etat=ACTIVE, cloture_le=None)
            self._save(data)

    def record_timesheet(self, client, nom, start, end, today):
        """Remember every generated period, once each."""
        period = {"debut": start.isoformat(), "fin": end.isoformat()}
        with self._lock:
            data = self._load()
            sheets = self._require(data, client, nom)["timesheets"]
            entry = next((s for s in sheets if s | period == s), None)
            if entry is None:
                sheets.append(entry := period)
            entry["generee_le"] = today.isoformat()
            self._save(data)


def closing_start(dossier, first_slice_day):
    """First day of the closing time sheet, and whether it replaces the last one.

    A time sheet generated before its period was over may miss hours, so the
    closing one starts again from the same day.
    """
    if not dossier["timesheets"]:
        return first_slice_day, False
    last = max(dossier["timesheets"], key=lambda s: (s["fin"], s["generee_le"]))
    end = date.fromisoformat(last["fin"])
    if date.fromisoformat(last["generee_le"]) <= end:
        return date.fromisoformat(last["debut"]), True
    return end + timedelta(days=1), False


class Tags(_JsonFile):
    name = "tags.json"
    empty = {"format": 1, "tags": [], "associations": {}}

    @staticmethod
    def _valid(data):
        return (
            isinstance(data["tags"], list)
            and all(isinstance(t, str) for t in data["tags"])
            and all(isinstance(a["tag"], str) for a in data["associations"].values())
        )

    def all(self):
        """Tags in creation order, with the number of actions under each."""
        data = self._load()
        used = [normalize(a["tag"]) for a in data["associations"].values()]
        names = dict.fromkeys([*map(normalize, data["tags"]), *used])
        return {name: used.count(name) for name in names}

    def associations(self):
        """{action: {"tag": ..., "range_le": ...}}, labels normalized."""
        return {
            normalize(action): {**a, "tag": normalize(a["tag"])}
            for action, a in self._load()["associations"].items()
        }

    def mapping(self):
        return {action: a["tag"] for action, a in self.associations().items()}

    def add(self, tag):
        tag = clean_label(tag, "tag")
        with self._lock:
            data = self._load()
            if tag not in map(normalize, data["tags"]):
                data["tags"].append(tag)
                self._save(data)
        return tag

    def assign(self, action, tag, today):
        """File an action under a tag, created on the spot if it is new."""
        action, tag = clean_label(action, "action"), clean_label(tag, "tag")
        with self._lock:
            data = self._load()
            if tag not in map(normalize, data["tags"]):
                data["tags"].append(tag)
            links = data["associations"]
            key = next((k for k in links if normalize(k) == action), action)
            entry = links.setdefault(key, {})
            if normalize(entry.get("tag", "")) != tag:
                entry.update(tag=tag, range_le=today.isoformat())
            self._save(data)
