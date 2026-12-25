import json
from datetime import date, datetime

import pytest
from openpyxl import load_workbook

from opentkeeper.core import billing as module
from opentkeeper.core.billing import Billing, forgotten, month
from opentkeeper.core.journal import Journal
from opentkeeper.core.registry import Dossiers, Tags
from opentkeeper.core.text import CoreError
from opentkeeper.core.timer import Timer
from opentkeeper.core.layout import Layout
from opentkeeper.core.timesheet import TEMPLATE_NAME
from test_timesheet import LABELS

D = date


def at(day, hour, minute=0, month=12):
    return datetime(2026, month, day, hour, minute)


@pytest.fixture
def billing(tmp_path):
    dossiers = Dossiers(tmp_path)
    dossiers.create("A", "B", D(2026, 11, 1))
    journal, tags = Journal(tmp_path), Tags(tmp_path)
    tags.assign("DEV", "DÉVELOPPEMENT", D(2026, 11, 1))
    Layout(tmp_path).create(LABELS)
    return Billing(tmp_path, journal, dossiers, tags, Timer(journal, dossiers))


def work(billing, day, hours=1, action="DEV", month=12):
    billing.journal.add("A", "B", action, at(day, 9, 0, month), at(day, 9 + hours, 0, month))


def code(call, *args):
    with pytest.raises(CoreError) as error:
        call(*args)
    return error.value.code


def test_month():
    assert month(D(2026, 12, 21)) == (D(2026, 12, 1), D(2026, 12, 31))
    assert month(D(2027, 1, 3), -1) == (D(2026, 12, 1), D(2026, 12, 31))
    assert month(D(2028, 2, 29)) == (D(2028, 2, 1), D(2028, 2, 29))


def test_forgotten_hours(billing):
    for day in (10, 21, 28):
        work(billing, day)
    billing.generate("A", "B", D(2026, 12, 1), D(2026, 12, 31), D(2026, 12, 21))
    entry = lambda: billing.dossiers.get("A", "B")
    slices = billing.journal.read().slices
    found = forgotten(entry(), slices, D(2027, 1, 1))
    assert (found.minutes, found.first, found.last) == (120, D(2026, 12, 21), D(2026, 12, 28))
    assert forgotten(entry(), slices, D(2026, 12, 21)) is None
    billing.generate("A", "B", D(2026, 12, 1), D(2026, 12, 31), D(2027, 1, 2), True)
    assert forgotten(entry(), slices, D(2027, 1, 1)) is None


def test_close_with_a_running_timer(billing):
    work(billing, 10)
    billing.timer.start("A", "B", "DEV", at(21, 14))
    paused = billing.timer.start("A", "B", "CALL", at(21, 14), parallel=True)
    billing.timer.stop(paused.id, at(21, 14))  # zero minute: needs no tag
    now = at(21, 15, 30)
    before = billing.journal.read()
    plan = billing.plan_closing("A", "B", now)
    assert (plan.first, plan.last, plan.sheet.total, plan.running) == (D(2026, 12, 10), D(2026, 12, 21), 150, 1)
    assert billing.journal.read() == before
    path = billing.close("A", "B", now)
    assert path.name == "2026-12-10_2026-12-21.xlsx"
    assert load_workbook(path).active["C15"].value == 3
    assert billing.timer.tracks == [] and not any(s.is_open for s in billing.journal.read().slices)
    entry = billing.dossiers.get("A", "B")
    assert (entry["etat"], entry["cloture_le"], len(entry["timesheets"])) == ("cloture", "2026-12-21", 1)
    assert code(billing.close, "A", "B", now) == "dossier_closed"
    # A closed project can still get a time sheet.
    billing.generate("A", "B", D(2026, 12, 1), D(2026, 12, 31), D(2026, 12, 22))


def test_close_refused_before_any_change(billing):
    work(billing, 10, action="CALL")
    billing.timer.start("A", "B", "DEV", at(21, 14))
    root = billing.root
    read = lambda: [p.read_bytes() for p in (root / "journal-2026.csv", root / "dossiers.json")]
    before = read()
    assert code(billing.close, "A", "B", at(21, 15)) == "actions_without_tag"
    billing.tags.assign("CALL", "RÉUNION", D(2026, 12, 21))
    (root / TEMPLATE_NAME).write_text("damaged")
    assert code(billing.close, "A", "B", at(21, 15)) == "template_invalid"
    assert read() == before and len(billing.timer.tracks) == 1


def test_close_interrupted_leaves_the_project_active(billing, monkeypatch):
    work(billing, 10)

    def fail(*args):
        raise OSError("disk full")

    monkeypatch.setattr(module, "generate", fail)
    with pytest.raises(OSError):
        billing.close("A", "B", at(21, 15))
    assert billing.dossiers.get("A", "B")["etat"] == "actif"


def test_close_refuses_a_timer_left_open(billing):
    billing.journal.add("A", "B", "DEV", at(18, 17, 40))
    assert code(billing.plan_closing, "A", "B", at(21, 10)) == "left_open_first"


def test_close_starts_over_an_unfinished_sheet(billing):
    work(billing, 10)
    billing.generate("A", "B", D(2026, 12, 1), D(2026, 12, 31), D(2026, 12, 21))
    work(billing, 27, hours=2)
    plan = billing.plan_closing("A", "B", at(28, 10))
    assert (plan.first, plan.replaces, plan.sheet.total) == (D(2026, 12, 1), True, 180)


def test_close_without_anything_to_bill(billing):
    assert billing.close("A", "B", at(21, 10)) is None
    assert billing.dossiers.get("A", "B")["etat"] == "cloture"


def test_refused_generation_records_nothing(billing):
    work(billing, 10)
    assert code(billing.generate, "A", "B", D(2026, 12, 31), D(2026, 12, 1), D(2026, 12, 21)) == "period_reversed"
    assert code(billing.generate, "A", "X", D(2026, 12, 1), D(2026, 12, 31), D(2026, 12, 21)) == "dossier_unknown"
    assert billing.dossiers.get("A", "B")["timesheets"] == []
    assert not (billing.root / "2026").exists()


def test_close_asks_before_replacing_a_file(billing):
    work(billing, 10)
    path = billing.generate("A", "B", D(2026, 12, 10), D(2026, 12, 21), D(2026, 12, 21))
    path.write_text("edited in Excel")
    assert code(billing.close, "A", "B", at(21, 15)) == "timesheet_exists"
    assert path.read_text() == "edited in Excel"
    assert billing.dossiers.get("A", "B")["etat"] == "actif"
    billing.close("A", "B", at(21, 15), overwrite=True)
    assert billing.dossiers.get("A", "B")["etat"] == "cloture"
