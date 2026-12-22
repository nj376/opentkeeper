import io
import urllib.error
import urllib.request

import pytest

from opentkeeper.core.updates import is_newer, latest, number, page


@pytest.mark.parametrize("tag, current, expected", [
    ("v0.2.0", "0.1.0", True),
    ("v0.10.0", "0.9.0", True),  # numbers, not text
    ("0.1.0", "0.1.0", False),
    ("v0.1.0", "0.2.0", False),
    ("v1.0.0rc1", "0.1.0", False),
    ("v1.0.0", "1.0.0rc1", True),
    ("nightly", "0.1.0", False),
    (None, "0.1.0", False),
])
def test_is_newer(tag, current, expected):
    assert is_newer(tag, current) is expected


def test_page():
    assert number("v0.2.0") == "0.2.0"
    assert page("v0.2.0") == "https://github.com/nj376/opentkeeper/releases/tag/v0.2.0"


def answering(monkeypatch, answer):
    sent = []

    def urlopen(request, **options):
        sent.append((request, options))
        if isinstance(answer, Exception):
            raise answer
        return io.BytesIO(answer)

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    return sent


def test_latest(monkeypatch):
    sent = answering(monkeypatch, b'{"tag_name": "v0.2.0"}')
    assert latest() == "v0.2.0"
    [(request, options)] = sent
    assert request.get_method() == "GET" and request.data is None and options["timeout"] <= 10
    assert set(request.headers) == {"Accept", "User-agent"}


@pytest.mark.parametrize("answer", [
    urllib.error.URLError("offline"), TimeoutError(), b"<html>", b"[]", b"{}",
    b'{"tag_name": null}', b'{"tag_name": "nightly"}',
    urllib.error.HTTPError("", 403, "rate limit", {}, None),
])
def test_latest_stays_silent(monkeypatch, answer):
    answering(monkeypatch, answer)
    assert latest() is None
