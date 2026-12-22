from datetime import date, datetime

import pytest

from opentkeeper.core.activity import DAY_STEPS, activity, level, week_of
from opentkeeper.core.journal import Journal

NOW = datetime(2026, 12, 21, 15, 30)


@pytest.fixture
def slices(examples):
    return Journal(examples).read().slices


@pytest.mark.parametrize("minutes, shade", [
    (0, 0), (1, 1), (119, 1), (120, 2), (479, 4), (480, 5), (1500, 5),
])
def test_level(minutes, shade):
    assert level(minutes, DAY_STEPS) == shade


def test_weeks_start_on_monday():
    assert [week_of(date(2026, 1, d)) for d in (1, 4, 5)] == [0, 0, 1]
    assert week_of(date(2026, 12, 31)) == 52
    assert week_of(date(2028, 12, 31)) == 52
    assert week_of(date(2012, 12, 31)) == 53  # a leap year that starts on a Sunday


def test_whole_year(slices):
    found = activity(slices, NOW, 2026)
    assert found.years == [2026, 2027]
    assert found.days == {
        date(2026, 11, 30): 25,
        date(2026, 12, 1): 260,
        date(2026, 12, 2): 310 + 225,
        date(2026, 12, 17): 190,  # overlapping slices each count in full
        date(2026, 12, 18): 89, date(2026, 12, 19): 70,  # cut at midnight
        date(2026, 12, 21): 90,  # open slice, until now; the unreadable line is ignored
        date(2026, 12, 31): 59,
    }
    assert (found.total, found.average, found.long_days) == (1318, 165, 1)
    assert [(p, sum(weeks)) for p, weeks in found.parts.items()] == [
        (("DUPONT",), 1009), (("MARTIN SA",), 284), (("ATELIER BLEU",), 25),
    ]
    assert all(len(weeks) == 53 for weeks in found.parts.values())
    assert found.parts["ATELIER BLEU",][week_of(date(2026, 11, 30))] == 25
    assert found.dossiers["DUPONT"] == 1


def test_scopes(slices):
    by_project = activity(slices, NOW, 2026, by_client=False)
    assert list(by_project.parts) == [
        ("DUPONT", "REFONTE SITE"), ("MARTIN SA", "AUDIT SÉCURITÉ"), ("ATELIER BLEU", "SITE VITRINE"),
    ]
    client = activity(slices, NOW, 2026, "MARTIN SA")
    assert (client.total, list(client.parts)) == (284, [("MARTIN SA", "AUDIT SÉCURITÉ")])
    project = activity(slices, NOW, 2026, "MARTIN SA", "AUDIT SÉCURITÉ")
    assert list(project.parts) == [("RÉDACTION RAPPORT",), ("DEV",)]
    assert activity(slices, NOW, 2027, "MARTIN SA").total == 45


def test_day_detail(slices):
    found = activity(slices, NOW, 2026, day=date(2026, 12, 1))
    assert found.detail == {
        ("DUPONT", "REFONTE SITE", "DEV"): 200,
        ("DUPONT", "REFONTE SITE", "CALL AVEC LE DSI"): 60,
    }


def test_open_slice_over_new_year(slices):
    open_one = [s for s in slices if s.is_open]
    now = datetime(2027, 1, 2, 1)
    assert activity(open_one, now, 2027).days == {date(2027, 1, 1): 1439, date(2027, 1, 2): 60}


def test_nothing():
    found = activity([], NOW, 2026)
    assert (found.years, found.total, found.average, found.parts) == ([2026], 0, 0, {})
