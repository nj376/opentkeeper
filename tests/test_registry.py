import json
from datetime import date

import pytest

from opentkeeper.core.registry import Dossiers, Tags, closing_start
from opentkeeper.core.text import CoreError

D = date(2026, 12, 21)


def test_create_and_close(tmp_path):
    dossiers = Dossiers(tmp_path)
    dossiers.create("martin sa", "audit sécurité", D)
    with pytest.raises(CoreError) as error:
        dossiers.create("MARTIN SA", "AUDIT SE\u0301CURITE\u0301", D)
    assert error.value.code == "dossier_exists"
    dossiers.set_note("MARTIN SA", "AUDIT SÉCURITÉ", " Contact : DSI ")
    dossiers.close("MARTIN SA", "AUDIT SÉCURITÉ", D)
    saved = dossiers.get("MARTIN SA", "AUDIT SÉCURITÉ")
    assert (saved["etat"], saved["cloture_le"], saved["note"]) == ("cloture", "2026-12-21", "Contact : DSI")
    for call, code in [
        (lambda: dossiers.create("MARTIN SA", "AUDIT SÉCURITÉ", D), "dossier_exists_closed"),
        (lambda: dossiers.close("MARTIN SA", "AUDIT SÉCURITÉ", D), "dossier_closed"),
        (lambda: dossiers.require_active("MARTIN SA", "AUDIT SÉCURITÉ"), "dossier_closed"),
        (lambda: dossiers.get("X", "Y"), "dossier_unknown"),
    ]:
        with pytest.raises(CoreError) as error:
            call()
        assert error.value.code == code
    dossiers.record_timesheet("MARTIN SA", "AUDIT SÉCURITÉ", D, D, D)
    dossiers.reopen("MARTIN SA", "AUDIT SÉCURITÉ")
    again = dossiers.require_active("MARTIN SA", "AUDIT SÉCURITÉ")
    assert (again["cloture_le"], again["note"], len(again["timesheets"])) == (None, "Contact : DSI", 1)


@pytest.mark.parametrize("text", ["", "{", "[]", "{}", '{"dossiers": [{"client": "A"}]}',
                                  '{"dossiers": {}}'])
def test_damaged_file_is_never_replaced(tmp_path, text):
    path = tmp_path / "dossiers.json"
    path.write_text(text)
    with pytest.raises(CoreError) as error:
        Dossiers(tmp_path).create("A", "B", D)
    assert error.value.code == "json_invalid"
    assert path.read_text() == text


def test_unknown_keys_survive(tmp_path):
    dossiers = Dossiers(tmp_path)
    dossiers.create("A", "B", D)
    data = json.loads(dossiers.path.read_text())
    data["perso"] = data["dossiers"][0]["contact"] = "É"
    dossiers.path.write_text(json.dumps(data))
    dossiers.set_note("A", "B", "x")
    after = json.loads(dossiers.path.read_text())
    assert after["perso"] == after["dossiers"][0]["contact"] == "É"


def test_closing_period(tmp_path):
    dossiers = Dossiers(tmp_path)
    dossiers.create("A", "B", D)

    def start():
        return closing_start(dossiers.get("A", "B"), date(2026, 9, 3))

    assert start() == (date(2026, 9, 3), False)
    dossiers.record_timesheet("A", "B", date(2026, 11, 1), date(2026, 11, 30), date(2026, 12, 1))
    assert start() == (date(2026, 12, 1), False)
    # Generated before the end of its period: the closing sheet starts over.
    dossiers.record_timesheet("A", "B", date(2026, 12, 1), date(2026, 12, 31), D)
    assert start() == (date(2026, 12, 1), True)
    # An older period generated again changes nothing.
    dossiers.record_timesheet("A", "B", date(2026, 10, 1), date(2026, 10, 31), D)
    assert start() == (date(2026, 12, 1), True)
    dossiers.record_timesheet("A", "B", date(2026, 12, 1), date(2026, 12, 31), date(2027, 1, 2))
    assert start() == (date(2027, 1, 1), False)
    assert [(s["debut"], s["generee_le"]) for s in dossiers.get("A", "B")["timesheets"]] == [
        ("2026-11-01", "2026-12-01"), ("2026-12-01", "2027-01-02"), ("2026-10-01", "2026-12-21"),
    ]


def test_tags(tmp_path):
    tags = Tags(tmp_path)
    assert tags.all() == {}
    tags.add("réunion")
    tags.assign("dev", "développement", D)
    tags.assign("compilation", "Développement", D)
    assert tags.all() == {"RÉUNION": 0, "DÉVELOPPEMENT": 2}
    tags.assign("dev", "développement", date(2027, 1, 1))  # unchanged, so is the date
    assert tags.associations()["DEV"] == {"tag": "DÉVELOPPEMENT", "range_le": "2026-12-21"}
    tags.assign("dev", "réunion", date(2027, 1, 1))
    assert tags.associations()["DEV"] == {"tag": "RÉUNION", "range_le": "2027-01-01"}
    assert tags.mapping() == {"DEV": "RÉUNION", "COMPILATION": "DÉVELOPPEMENT"}
