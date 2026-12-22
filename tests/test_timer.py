from datetime import date, datetime

import pytest

from opentkeeper.core.journal import Journal
from opentkeeper.core.registry import Dossiers
from opentkeeper.core.text import CoreError
from opentkeeper.core.timer import Timer


def at(h, m=0, s=0, day=21):
    return datetime(2026, 12, day, h, m, s)


@pytest.fixture
def timer(tmp_path):
    dossiers = Dossiers(tmp_path)
    dossiers.create("DUPONT", "SITE", date(2026, 9, 1))
    return Timer(Journal(tmp_path), dossiers)


def rows(timer):
    return [
        (s.action, s.start.strftime("%H:%M"), s.end and s.end.strftime("%H:%M"))
        for s in timer.journal.read().slices
    ]


def test_gestures(timer):
    main = timer.start("dupont", "site", "dev", at(9, 0, 42))
    assert main.started_at == at(9, 0, 42)
    assert rows(timer) == [("DEV", "09:00", None)]
    side = timer.start("DUPONT", "SITE", "COMPILATION", at(9, 30), parallel=True)
    timer.pause(main.id, at(10))
    timer.resume(main.id, at(11))
    timer.stop(side.id, at(11, 5))
    timer.stop(main.id, at(12))
    assert rows(timer) == [
        ("DEV", "09:00", "10:00"), ("COMPILATION", "09:30", "11:05"), ("DEV", "11:00", "12:00"),
    ]
    assert timer.tracks == []


def test_refusals(timer):
    timer.start("DUPONT", "SITE", "DEV", at(9))
    for args, parallel, code in [
        (("DUPONT", "SITE", "CALL"), False, "timer_busy"),
        (("DUPONT", "SITE", "DEV"), True, "already_running"),
        (("DUPONT", "AUTRE", "DEV"), True, "dossier_unknown"),
    ]:
        with pytest.raises(CoreError) as error:
            timer.start(*args, at(9, 5), parallel=parallel)
        assert error.value.code == code
    assert len(rows(timer)) == len(timer.tracks) == 1


def test_clock_set_back(timer):
    track = timer.start("DUPONT", "SITE", "DEV", at(9))
    timer.stop(track.id, at(8, 30))
    assert rows(timer) == [("DEV", "09:00", "09:00")]


def test_left_open(timer):
    timer.start("DUPONT", "SITE", "DEV", at(17, 40, day=18))
    assert timer.left_open(timer.journal.read()) == []

    other = Timer(timer.journal, timer.dossiers)  # next launch, or the other Mac
    [(found, postponed)] = other.left_open(timer.journal.read())
    assert not postponed
    other.postpone(found)
    assert [p for _, p in other.left_open(timer.journal.read())] == [True]
    assert not other.adopt(found).parallel
    assert other.left_open(timer.journal.read()) == []

    # Closed by the other Mac: this session notices and stops showing it.
    timer.journal.close(found, at(19, 10, day=18))
    assert [t.action for t in timer.sync(timer.journal.read())] == ["DEV"]
    assert timer.tracks == []
    with pytest.raises(CoreError) as error:
        other.stop(other.tracks[0].id, at(9))
    assert error.value.code == "slice_gone"
    assert rows(timer) == [("DEV", "17:40", "19:10")]


def test_pause_survives_a_restart(timer):
    track = timer.start("DUPONT", "SITE", "DEV", at(9))
    timer.pause(track.id, at(10))
    again = Timer(timer.journal, timer.dossiers)
    again.restore(timer.paused())
    assert timer.sync(timer.journal.read()) == []  # a paused task is not a lost one
    again.resume(again.tracks[0].id, at(11))
    assert rows(timer)[-1] == ("DEV", "11:00", None)

    timer.dossiers.close("DUPONT", "SITE", date(2026, 12, 21))
    closed = Timer(timer.journal, timer.dossiers)
    closed.restore(timer.paused())
    assert closed.tracks == []
