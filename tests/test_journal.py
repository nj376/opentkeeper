import os
from datetime import date, datetime, time

import pytest

from opentkeeper.core import files
from opentkeeper.core.journal import Journal, manual_period, split_at_midnight
from opentkeeper.core.text import CoreError

HEADER = "client;dossier;action;date;debut;fin\n"


def dt(text):
    return datetime.fromisoformat(text)


def write(root, text, year=2026):
    (root / f"journal-{year}.csv").write_bytes(text.encode())


def content(root, year=2026):
    return (root / f"journal-{year}.csv").read_bytes().decode()


def test_examples(examples):
    snap = Journal(examples).read()
    assert len(snap.slices) == 13
    [bad] = snap.bad_lines
    assert (bad.line.year, bad.line.number, bad.reason, bad.value) == (2026, 12, "end", "25:10")
    assert [s.line.number for s in snap.slices if s.is_open] == [13]


@pytest.mark.parametrize("line, reason", [
    ("A;B;C;2026-01-01;09:00", "field_count"),
    ("A;B;C;2026-01-01;09:00;10:00;x", "field_count"),
    ("A;;C;2026-01-01;09:00;10:00", "empty_field"),
    ("A;B;C;2026-02-30;09:00;10:00", "date"),
    ("A;B;C;20260101;09:00;10:00", "date"),
    ("A;B;C;2026-01-01;9:00;10:00", "start"),
    ("A;B;C;2026-01-01;09:00;24:00", "end"),
    ("A;B;C;2026-01-01;09:00;08:59", "end_before_start"),
])
def test_unreadable_lines(tmp_path, line, reason):
    write(tmp_path, HEADER + line + "\n")
    snap = Journal(tmp_path).read()
    assert not snap.slices
    assert [b.reason for b in snap.bad_lines] == [reason]


def test_writes_leave_every_other_byte_alone(tmp_path):
    before = b"\xef\xbb\xbf" + HEADER.encode() + b"caf\xe9;?\r\n\n a ; b;c;2026-01-01;09:00;\nlast;bad"
    (tmp_path / "journal-2026.csv").write_bytes(before)
    journal = Journal(tmp_path)
    snap = journal.read()
    assert [b.reason for b in snap.bad_lines] == ["encoding", "field_count"]
    journal.close(snap.slices[0], dt("2026-01-01 10:00"))
    journal.add("x", "y", "z", dt("2026-01-02 08:00"))
    after = (tmp_path / "journal-2026.csv").read_bytes()
    assert after == before.replace(
        b" a ; b;c;2026-01-01;09:00;\n", b"A;B;C;2026-01-01;09:00;10:00\n"
    ) + b"\nX;Y;Z;2026-01-02;08:00;\n"


def test_new_file_and_labels(tmp_path):
    Journal(tmp_path).add(" dupont ", "site", "re\u0301union", dt("2026-12-21 09:15:42"))
    assert content(tmp_path) == HEADER + "DUPONT;SITE;RÉUNION;2026-12-21;09:15;\n"


@pytest.mark.parametrize("action, code", [
    ("a;b", "label_semicolon"), ("  ", "label_empty"), ("a\nb", "label_control_character"),
])
def test_refused_labels(tmp_path, action, code):
    with pytest.raises(CoreError) as error:
        Journal(tmp_path).add("A", "B", action, dt("2026-12-21 09:15"))
    assert error.value.code == code
    assert not list(tmp_path.iterdir())


def test_split():
    d = date
    assert split_at_midnight(dt("2026-12-18 22:30"), dt("2026-12-20 01:10")) == [
        (d(2026, 12, 18), time(22, 30), time(23, 59)),
        (d(2026, 12, 19), time(0), time(23, 59)),
        (d(2026, 12, 20), time(0), time(1, 10)),
    ]
    assert split_at_midnight(dt("2026-12-18 23:00"), dt("2026-12-19 00:00")) == [
        (d(2026, 12, 18), time(23), time(23, 59))
    ]
    with pytest.raises(CoreError):
        split_at_midnight(dt("2026-12-18 23:00"), dt("2026-12-18 22:00"))


def test_manual_period():
    day = date(2026, 12, 18)
    assert manual_period(day, time(22, 30), time(1, 10))[1] == dt("2026-12-19 01:10")
    assert manual_period(day, time(9), time(9))[1] == dt("2026-12-18 09:00")


def test_close_over_new_year(tmp_path):
    journal = Journal(tmp_path)
    journal.add("A", "B", "C", dt("2026-12-31 23:00"))
    journal.close(journal.read().slices[0], dt("2027-01-01 00:45"))
    assert content(tmp_path) == HEADER + "A;B;C;2026-12-31;23:00;23:59\n"
    assert content(tmp_path, 2027) == HEADER + "A;B;C;2027-01-01;00:00;00:45\n"


def test_interruption_over_new_year_never_loses_time(tmp_path, monkeypatch):
    journal = Journal(tmp_path)
    journal.add("A", "B", "C", dt("2026-12-31 23:00"))
    real = os.replace

    def fail_on_2026(src, dst):
        if "2026" in str(dst):
            raise OSError("disk")
        real(src, dst)

    monkeypatch.setattr(files.os, "replace", fail_on_2026)
    with pytest.raises(OSError):
        journal.close(journal.read().slices[0], dt("2027-01-01 00:45"))
    assert content(tmp_path) == HEADER + "A;B;C;2026-12-31;23:00;\n"
    assert "00:45" in content(tmp_path, 2027)
    assert not list(tmp_path.glob(".otk-*"))


def test_line_moved_or_changed_by_hand(tmp_path):
    line = "A;B;C;2026-01-01;09:00;10:00\n"
    write(tmp_path, HEADER + line)
    journal = Journal(tmp_path)
    ref = journal.read().slices[0].line
    write(tmp_path, HEADER + "X;Y;Z;2026-01-01;07:00;08:00\n" + line)
    journal.delete(ref)
    assert content(tmp_path) == HEADER + "X;Y;Z;2026-01-01;07:00;08:00\n"
    with pytest.raises(CoreError) as error:
        journal.replace(ref, "A", "B", "D", dt("2027-01-01 09:00"), dt("2027-01-01 10:00"))
    assert error.value.code == "line_changed"
    assert not (tmp_path / "journal-2027.csv").exists()


def test_correct_unreadable_line(examples):
    journal = Journal(examples)
    bad = journal.read().bad_lines[0]
    journal.replace(bad.line, *bad.fields[:3], dt("2026-12-20 09:00"), dt("2026-12-20 10:10"))
    snap = journal.read()
    assert not snap.bad_lines
    assert content(examples).splitlines()[11].endswith("2026-12-20;09:00;10:10")


def test_unreadable_file_is_not_an_empty_one(tmp_path):
    (tmp_path / "journal-2026.csv").mkdir()  # reading it raises an OSError
    with pytest.raises(OSError):
        Journal(tmp_path).add("A", "B", "C", dt("2026-01-01 09:00"))


def test_conflicted_copies(examples):
    (examples / "journal-2026 (Copie en conflit de Mac).csv").touch()
    (examples / "dossiers.json").touch()
    assert files.conflicted_copies(examples) == ["journal-2026 (Copie en conflit de Mac).csv"]


def test_missing_header_with_bom(tmp_path):
    write(tmp_path, "\ufeffA;B;C;2026-01-01;09:00;10:00\n")
    assert [s.client for s in Journal(tmp_path).read().slices] == ["A"]
