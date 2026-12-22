from datetime import date, datetime, time

import pytest

from opentkeeper.core.journal import Journal
from opentkeeper.core.totals import billed_hours, build_sheet, of_dossier, overlapping, total

TAGS = {
    "CALL AVEC LE DSI": "RÉUNION", "DEV": "DÉVELOPPEMENT",
    "COMPILATION": "DÉVELOPPEMENT", "RECETTE CLIENT": "RECETTE",
}


@pytest.mark.parametrize("minutes, hours", [
    (0, 0), (1, 1), (360, 6), (361, 7), (370, 7), (395, 7), (420, 7),
])
def test_billed_hours(minutes, hours):
    assert billed_hours(minutes) == hours


def test_december_sheet(examples):
    slices = Journal(examples).read().slices
    sheet = build_sheet(slices, "DUPONT", "REFONTE SITE", date(2026, 12, 1), date(2026, 12, 31), TAGS)
    assert sheet.days == {
        date(2026, 12, 1): {"RÉUNION": 60, "DÉVELOPPEMENT": 200},
        date(2026, 12, 2): {"DÉVELOPPEMENT": 310},
        date(2026, 12, 17): {"RECETTE": 150, "DÉVELOPPEMENT": 40},
        date(2026, 12, 18): {"DÉVELOPPEMENT": 89},
        date(2026, 12, 19): {"DÉVELOPPEMENT": 70},
    }
    assert list(sheet.days[date(2026, 12, 17)]) == ["DÉVELOPPEMENT", "RECETTE"]
    assert (sheet.total, sheet.billed) == (15 * 60 + 19, 16)
    assert [s.date.day for s in sheet.open_slices] == [21]


def test_sheet_over_two_years(examples):
    slices = Journal(examples).read().slices
    sheet = build_sheet(slices, "MARTIN SA", "AUDIT SÉCURITÉ", date(2026, 12, 15), date(2027, 1, 15), TAGS)
    assert [sheet.day_total(d) for d in sheet.days] == [59, 45]
    assert (sheet.total, sheet.billed) == (104, 2)


def test_actions_without_tag(examples):
    slices = Journal(examples).read().slices
    sheet = build_sheet(slices, "MARTIN SA", "AUDIT SÉCURITÉ", date(2026, 12, 1), date(2026, 12, 31), TAGS)
    assert sheet.missing_actions == ("RÉDACTION RAPPORT",)


def test_open_slice_counts_until_now(examples):
    slices = of_dossier(Journal(examples).read().slices, "DUPONT", "REFONTE SITE")
    now = datetime(2026, 12, 22, 1, 30, 50)
    assert total(slices, now, date(2026, 12, 21), date(2026, 12, 21)) == 9 * 60 + 59
    assert total(slices, now, date(2026, 12, 22), date(2026, 12, 22)) == 90
    # A clock set back never yields a negative duration.
    assert total(slices, datetime(2026, 12, 21, 13), date(2026, 12, 21)) == 0


def test_overlapping(examples):
    slices = Journal(examples).read().slices
    day = date(2026, 12, 17)
    at = lambda h, m=0: datetime.combine(day, time(h, m))
    recette = next(s for s in slices if s.action == "RECETTE CLIENT")
    assert [s.action for s in overlapping(slices, at(14), at(16, 30), recette.line)] == ["COMPILATION"]
    assert overlapping(slices, at(16, 30), at(17)) == []  # touching is not overlapping


def test_tags_are_sorted_without_accents(tmp_path):
    journal = Journal(tmp_path)
    for hour, action in enumerate(("VISIO", "RZ", "RÉUNION", "ANALYSE")):
        journal.add("A", "B", action, datetime(2026, 12, 21, hour), datetime(2026, 12, 21, hour, 30))
    names = ["VISIO", "RZ", "RÉUNION", "ANALYSE"]
    sheet = build_sheet(journal.read().slices, "A", "B", date.min, date.max, dict(zip(names, names)))
    assert list(sheet.days[date(2026, 12, 21)]) == ["ANALYSE", "RÉUNION", "RZ", "VISIO"]
