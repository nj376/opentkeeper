from datetime import date, datetime

import pytest

from opentkeeper.core.editing import Editor, find, preview
from opentkeeper.core.journal import Journal
from opentkeeper.core.registry import Dossiers
from opentkeeper.core.text import CoreError
from opentkeeper.core.timer import Timer


@pytest.fixture
def editor(tmp_path):
    dossiers = Dossiers(tmp_path)
    dossiers.create("A", "B", date(2026, 9, 1))
    dossiers.create("A", "FINI", date(2026, 9, 1))
    journal = Journal(tmp_path)
    journal.add("A", "FINI", "DEV", datetime(2026, 9, 2, 9), datetime(2026, 9, 2, 10))
    dossiers.close("A", "FINI", date(2026, 9, 3))
    return Editor(journal, dossiers, Timer(journal, dossiers))


def lines(editor, year=2026):
    return (editor.journal.root / f"journal-{year}.csv").read_text("utf-8").splitlines()[1:]


def code(call, *args):
    with pytest.raises(CoreError) as error:
        call(*args)
    return error.value.code


def test_add_past_midnight(editor):
    editor.save(None, "a", "b", "dev", "2026-12-31", "22:30", "01:10")
    assert lines(editor)[-1] == "A;B;DEV;2026-12-31;22:30;23:59"
    assert lines(editor, 2027) == ["A;B;DEV;2027-01-01;00:00;01:10"]


def test_refusals_write_nothing(editor):
    before = lines(editor)
    for args, expected in [
        (("A", "B", "DEV", "2026-02-30", "09:00", "10:00"), "date_invalid"),
        (("A", "B", "DEV", "", "09:00", "10:00"), "date_invalid"),
        (("A", "B", "DEV", "2026-12-01", "9:00", "10:00"), "time_invalid"),
        (("A", "B", "DEV", "2026-12-01", "09:00", ""), "end_required"),
        (("A", "B", "", "2026-12-01", "09:00", "10:00"), "label_empty"),
        (("A", "FINI", "DEV", "2026-12-01", "09:00", "10:00"), "dossier_closed"),
        (("X", "Y", "DEV", "2026-12-01", "09:00", "10:00"), "dossier_unknown"),
    ]:
        assert code(editor.save, None, *args) == expected
    assert lines(editor) == before


def test_correct_slice_of_a_closed_project(editor):
    line = editor.journal.read().slices[0].line
    editor.save(line, "A", "FINI", "CALL", "2026-09-02", "09:00", "09:30")
    assert lines(editor) == ["A;FINI;CALL;2026-09-02;09:00;09:30"]
    assert code(editor.delete, line) == "line_changed"
    line = editor.journal.read().slices[0].line
    assert code(editor.save, line, "A", "FINI", "CALL", "2026-09-02", "09:00", "") == "end_required"
    editor.delete(line)
    assert lines(editor) == []


def test_correcting_a_running_slice_keeps_the_timer(editor):
    timer, journal = editor.timer, editor.journal
    timer.start("A", "B", "DEV", datetime(2026, 12, 21, 9, 0, 30))
    line = journal.read().slices[-1].line
    editor.save(line, "A", "B", "CALL", "2026-12-21", "08:45", "")
    assert timer.sync(journal.read()) == [] and timer.left_open(journal.read()) == []
    assert (timer.tracks[0].action, timer.tracks[0].started_at) == ("CALL", datetime(2026, 12, 21, 8, 45))
    editor.save(journal.read().slices[-1].line, "A", "B", "CALL", "2026-12-21", "08:45", "09:15")
    assert timer.tracks == []

    timer.start("A", "B", "DEV", datetime(2026, 12, 21, 10))
    editor.delete(journal.read().slices[-1].line)
    assert timer.tracks == []


def test_close_left_open(editor):
    editor.journal.add("A", "B", "DEV", datetime(2026, 12, 18, 17, 40))
    item, now = editor.journal.read().slices[-1], datetime(2026, 12, 21, 10, 12)
    assert code(editor.close, item, datetime(2026, 12, 21, 10, 13), now) == "end_in_future"
    assert code(editor.close, item, datetime(2026, 12, 18, 17, 39), now) == "end_before_start"
    editor.close(item, datetime(2026, 12, 19, 0, 30), now)
    assert lines(editor)[-2:] == ["A;B;DEV;2026-12-18;17:40;23:59", "A;B;DEV;2026-12-19;00:00;00:30"]


def test_preview(examples):
    snap = Journal(examples).read()
    recette = next(s for s in snap.slices if s.action == "RECETTE CLIENT")
    found = preview(snap.slices, datetime(2026, 12, 17, 14), datetime(2026, 12, 17, 16, 30), recette.line)
    assert (found.minutes, found.lines, [s.action for s in found.overlaps]) == (150, 1, ["COMPILATION"])
    found = preview(snap.slices, datetime(2026, 12, 5, 23), datetime(2026, 12, 6, 1))
    assert (found.minutes, found.lines) == (59 + 60, 2)
    assert find(snap, snap.bad_lines[0].line) is snap.bad_lines[0]
