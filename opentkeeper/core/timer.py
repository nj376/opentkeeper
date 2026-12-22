"""Start, pause, resume, stop. The journal is written at each gesture."""

import threading
from dataclasses import dataclass
from datetime import datetime
from itertools import count

from .journal import to_minute
from .text import CoreError, clean_label


@dataclass
class Track:
    """A task shown by the timer, running or paused."""

    id: int
    client: str
    dossier: str
    action: str
    parallel: bool
    started_at: datetime | None  # with seconds, for display; None when paused
    elapsed: int = 0  # seconds of the last slice, shown during a pause

    @property
    def running(self):
        return self.started_at is not None

    @property
    def key(self):
        return (self.client, self.dossier, self.action, to_minute(self.started_at))


class Timer:
    def __init__(self, journal, dossiers):
        self.journal = journal
        self.dossiers = dossiers
        self.tracks = []
        self._postponed = set()  # "later" lasts until the next launch
        self._ids = count(1)
        self._lock = threading.RLock()

    def start(self, client, dossier, action, now, parallel=False):
        client = clean_label(client, "client")
        dossier = clean_label(dossier, "dossier")
        action = clean_label(action, "action")
        with self._lock:
            if not parallel and self._main():
                raise CoreError("timer_busy")
            if any(
                (t.client, t.dossier, t.action) == (client, dossier, action)
                for t in self.tracks
            ):
                raise CoreError("already_running", action=action)
            track = Track(next(self._ids), client, dossier, action, parallel, None)
            self._open(track, now)
            self.tracks.append(track)
            return track

    def pause(self, track_id, now):
        with self._lock:
            track = self._get(track_id)
            if track.running:
                self._close(track, now)
                track.elapsed = max(0, int((now - track.started_at).total_seconds()))
                track.started_at = None

    def resume(self, track_id, now):
        with self._lock:
            track = self._get(track_id)
            if not track.running:
                self._open(track, now)

    def stop(self, track_id, now):
        with self._lock:
            track = self._get(track_id)
            if track.running:
                self._close(track, now)
            self.tracks.remove(track)

    def stop_dossier(self, client, dossier, now):
        with self._lock:
            for track in list(self.tracks):
                if (track.client, track.dossier) == (client, dossier):
                    self.stop(track.id, now)

    def sync(self, snapshot):
        """Compare with a fresh reading. Return the tracks ended elsewhere."""
        with self._lock:
            open_keys = {s.key for s in snapshot.slices if s.is_open}
            lost = [t for t in self.tracks if t.running and t.key not in open_keys]
            self.tracks = [t for t in self.tracks if t not in lost]
            return lost

    def left_open(self, snapshot):
        """Open slices this session did not start; [(slice, postponed)]."""
        with self._lock:
            own = {t.key for t in self.tracks if t.running}
            return [
                (s, s.key in self._postponed)
                for s in snapshot.slices
                if s.is_open and s.key not in own
            ]

    def adopt(self, open_slice):
        """The timer is really running: show it, leave the journal unchanged."""
        with self._lock:
            s = open_slice
            track = Track(
                next(self._ids), s.client, s.dossier, s.action,
                self._main() is not None, s.started_at,
            )
            self.tracks.append(track)
            return track

    def postpone(self, open_slice):
        with self._lock:
            self._postponed.add(open_slice.key)

    def corrected(self, old_key, new_key):
        """An open slice was edited in the journal; `new_key` is None once closed."""
        with self._lock:
            if old_key in self._postponed and new_key:
                self._postponed.add(new_key)
            for track in [t for t in self.tracks if t.running and t.key == old_key]:
                if new_key is None:
                    self.tracks.remove(track)
                elif new_key != old_key:
                    track.client, track.dossier, track.action, track.started_at = new_key

    def paused(self):
        """Paused tasks, to be remembered on this Mac when the app quits."""
        return [
            {k: getattr(t, k) for k in ("client", "dossier", "action", "parallel")}
            for t in self.tracks
            if not t.running
        ]

    def restore(self, paused):
        """Bring back paused tasks, except those whose project is gone or closed."""
        with self._lock:
            for p in paused:
                try:
                    self.dossiers.require_active(p["client"], p["dossier"])
                except CoreError as error:
                    if error.code not in ("dossier_unknown", "dossier_closed"):
                        raise
                    continue
                self.tracks.append(Track(next(self._ids), started_at=None, **p))

    def _main(self):
        return next((t for t in self.tracks if not t.parallel), None)

    def _get(self, track_id):
        for track in self.tracks:
            if track.id == track_id:
                return track
        raise CoreError("track_unknown")

    def _open(self, track, now):
        self.dossiers.require_active(track.client, track.dossier)
        key = (track.client, track.dossier, track.action, to_minute(now))
        if any(s.is_open and s.key == key for s in self.journal.read().slices):
            raise CoreError("already_running", action=track.action)
        self.journal.add(track.client, track.dossier, track.action, now)
        track.started_at = now

    def _close(self, track, now):
        for s in self.journal.read().slices:
            if s.is_open and s.key == track.key:
                # The clock may go back (daylight saving): never end before the start.
                self.journal.close(s, max(now, s.started_at))
                return
        # Closed or corrected elsewhere: nothing left to fill in.
        self.tracks.remove(track)
        raise CoreError("slice_gone", action=track.action)
