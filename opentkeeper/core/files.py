"""Safe access to the files of the root folder."""

import os
import re
import tempfile
from pathlib import Path

KNOWN_NAMES = re.compile(r"journal-\d{4}\.csv|dossiers\.json|tags\.json|timesheet\.json")


def read_bytes(path):
    """Return the content, or None if the file does not exist.

    Any other failure propagates: an unreadable file must never pass for an
    empty one, or the next write would erase it.
    """
    try:
        return Path(path).read_bytes()
    except FileNotFoundError:
        return None


def write_bytes(path, data):
    """Replace the file atomically, through a temporary file in the same folder."""
    path = Path(path)
    try:
        mode = path.stat().st_mode & 0o777
    except FileNotFoundError:
        mode = 0o644
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".otk-", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def conflicted_copies(root):
    """Files that look like ours under another name, such as Dropbox conflicts."""
    return sorted(
        p.name
        for pattern in ("journal-*.csv", "dossiers*.json", "tags*.json", "timesheet*.json")
        for p in Path(root).glob(pattern)
        if not KNOWN_NAMES.fullmatch(p.name)
    )
