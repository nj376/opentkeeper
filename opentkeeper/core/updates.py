"""Latest published version. The only network access of the application."""

import json
import ssl
import urllib.request
from urllib.parse import quote

from packaging.version import InvalidVersion, Version

REPOSITORY = "nj376/opentkeeper"
COMMAND = "pipx upgrade opentkeeper"
TIMEOUT = 5  # seconds
# Always there on macOS, while a Python from python.org may come without certificates.
CERTIFICATES = "/etc/ssl/cert.pem"


def latest(repository=REPOSITORY):
    """Tag of the latest release, or None: no network, no release, any failure."""
    request = urllib.request.Request(
        f"https://api.github.com/repos/{repository}/releases/latest",
        # GitHub refuses requests without a user agent: nothing else is sent.
        headers={"Accept": "application/vnd.github+json", "User-Agent": "OpenTKeeper"},
    )
    try:
        context = ssl.create_default_context(cafile=CERTIFICATES)
        with urllib.request.urlopen(request, timeout=TIMEOUT, context=context) as answer:
            tag = json.loads(answer.read(1_000_000))["tag_name"]
        Version(tag)
        return tag
    except (OSError, ValueError, KeyError, TypeError):
        return None  # InvalidVersion is a ValueError


def is_newer(tag, current):
    """Whether a tag such as "v1.10.0" is a stable version above the current one."""
    try:
        version = Version(tag)
    except (InvalidVersion, TypeError):
        return False
    return not version.is_prerelease and version > Version(current)


def number(tag):
    return str(Version(tag))


def page(tag):
    """Page of the release, built here rather than taken from the answer."""
    return f"https://github.com/{REPOSITORY}/releases/tag/{quote(tag, safe='')}"
