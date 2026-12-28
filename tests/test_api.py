import base64
import json
import re
import subprocess
import threading
from datetime import datetime
from pathlib import Path

import pytest

import opentkeeper
from opentkeeper.api import Api
from opentkeeper.config import Config

PACKAGE = Path(opentkeeper.__file__).parent


class Clock:
    def __init__(self, text):
        self.set(text)

    def set(self, text):
        self.now = datetime.fromisoformat(text)

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    return Clock("2026-12-21 09:00:30")


@pytest.fixture
def launch(tmp_path, clock):
    """Launch the application again on the same files."""
    root = tmp_path / "root"
    root.mkdir()
    Config(tmp_path / "config").set(root=str(root))
    return lambda: Api(Config(tmp_path / "config"), clock)


def test_a_day(launch, clock):
    api = launch()
    assert api.refresh()["state"]["selected"] is None
    assert api.create_dossier("dupont", "site")["state"]["selected"] == ("DUPONT", "SITE")
    main = api.start("DUPONT", "SITE", "dev")["state"]["main"]
    assert (main["action"], main["started_at"]) == ("DEV", "2026-12-21T09:00:30")
    clock.set("2026-12-21 10:30:40")
    state = api.start("DUPONT", "SITE", "compilation", True)["state"]
    clock.set("2026-12-21 11:00:30")
    state = api.pause(main["id"])["state"]
    assert (state["main"]["started_at"], state["main"]["elapsed"]) == (None, 7200)
    assert state["minutes"] == {"today": 150, "running": 30, "month": 150, "dossier": 150}
    assert state["actions"] == ["COMPILATION", "DEV"]
    assert [(s["start"], s["end"], s["minutes"]) for s in state["slices"]] == [
        ("09:00", "11:00", 120), ("10:30", None, None),
    ]
    json.dumps(state)  # what the page receives

    # Quit and launch again: the pause is back, the running task was left open.
    state = launch().refresh()["state"]
    assert (state["main"]["action"], state["parallel"]) == ("DEV", [])
    assert [s["action"] for s in state["left_open"]] == ["COMPILATION"]


def test_adopt(launch):
    api = launch()
    api.create_dossier("A", "B")
    api.start("A", "B", "C")
    api = launch()
    found = api.refresh()["state"]["left_open"][0]
    state = api.adopt(*[found[k] for k in ("client", "dossier", "action", "started_at")])["state"]
    assert (state["main"]["action"], state["left_open"]) == ("C", [])
    assert api.adopt("A", "B", "X", "2026-12-21T09:00:00")["error"]["code"] == "slice_gone"


def test_errors_are_answers(launch, tmp_path):
    api = launch()
    assert api.start("A", "B", "C")["error"] == {
        "code": "dossier_unknown", "params": {"client": "A", "dossier": "B"},
    }
    (tmp_path / "root" / "dossiers.json").write_text("{")
    assert api.refresh()["error"]["code"] == "json_invalid"


def test_missing_root_is_not_recreated(launch, tmp_path):
    (tmp_path / "root").rmdir()
    state = launch().refresh()["state"]
    assert state["root"] is None and state["missing_root"]
    assert not (tmp_path / "root").exists()


def test_choose_root(tmp_path, clock):
    api = Api(Config(tmp_path / "config"), clock)
    assert api.choose_root()["state"]["root"] is None  # dialog cancelled
    (tmp_path / "other").mkdir()
    api._pick_folder = lambda: str(tmp_path / "other")
    assert api.choose_root()["state"]["root"].endswith("other")
    assert Config(tmp_path / "config")["root"] == str(tmp_path / "other")
    api.create_dossier("A", "B")
    api.start("A", "B", "C")
    api._pick_folder = lambda: str(tmp_path)
    assert api.choose_root()["error"]["code"] == "timer_busy"


def test_translations():
    fr, en = (json.loads((PACKAGE / "ui/i18n" / f).read_text("utf-8")) for f in ("fr.json", "en.json"))
    assert fr.keys() == en.keys()
    helps = [json.loads((PACKAGE / "ui/i18n" / f"help.{code}.json").read_text("utf-8")) for code in ("fr", "en")]
    shape = lambda topics: [(t["id"], len(t["entries"])) for t in topics]
    assert shape(helps[0]) == shape(helps[1])
    def flat(value, path="help"):
        if isinstance(value, str):
            return {path: value}
        items = value.items() if isinstance(value, dict) else enumerate(value) if isinstance(value, list) else ()
        return {k: v for name, item in items for k, v in flat(item, f"{path}.{name}").items()}
    assert flat(helps[0]).keys() == flat(helps[1]).keys()
    for texts, topics in zip((fr, en), helps):
        texts |= flat(topics)
    texts = [*fr.values(), *en.values()]
    assert not [t for t in texts if "\u2014" in t]
    # French typography: non-breaking space before double punctuation.
    assert not [t for t in fr.values() if re.search(r"[^\u00a0][:;?!»](?=\s|$)|«[^\u00a0]", t)]
    placeholders = lambda t: sorted(re.findall(r"\{+\w+\}+", t))
    assert not [k for k in fr if placeholders(fr[k]) != placeholders(en[k])]

    source = "".join(p.read_text("utf-8") for p in PACKAGE.glob("**/*.py"))
    codes = set(re.findall(r'CoreError\(\s*"(\w+)"', source))
    codes |= {"dossier_exists", "dossier_exists_closed", "file_error", "unexpected"}
    assert not {f"error.{c}" for c in codes} - fr.keys()
    html = (PACKAGE / "ui/index.html").read_text("utf-8")
    assert set(re.findall(r'data-help="(\w+)"', html)) <= {t["id"] for t in helps[0]}
    page = "".join((PACKAGE / "ui" / f).read_text("utf-8") for f in ("index.html", "app.js"))
    used = set(re.findall(r'data-i18n(?:-label)?="([\w.]+)"|\bt\("([\w.]+)"', page))
    assert not {a or b for a, b in used} - fr.keys()


def test_left_open_choices(launch, clock):
    api = launch()
    api.create_dossier("A", "B")
    api.start("A", "B", "DEV")
    api.start("A", "B", "CALL", True)
    api = launch()
    clock.set("2026-12-22 08:00:00")

    def key(action):
        return ["A", "B", action, "2026-12-21T09:00:00"]

    state = api.postpone(*key("DEV"))["state"]
    assert {s["action"]: s["postponed"] for s in state["left_open"]} == {"DEV": True, "CALL": False}
    assert api.preview_close(key("DEV")[3], "2026-12-21", "10:30")["result"]["minutes"] == 90
    assert api.preview_close(key("DEV")[3], "2026-12-23", "10:00")["error"]["code"] == "end_in_future"
    assert api.close_left_open(*key("DEV"), "2026-12-23", "10:00")["error"]["code"] == "end_in_future"
    api.close_left_open(*key("DEV"), "2026-12-21", "10:30")
    assert api.close_left_open(*key("CALL"))["state"]["left_open"] == []
    rows = api.journal(None, "2026-12")["result"]["rows"]
    assert [(r["action"], r["date"], r["end"]) for r in rows] == [
        ("CALL", "2026-12-22", "08:00"), ("DEV", "2026-12-21", "10:30"), ("CALL", "2026-12-21", "23:59"),
    ]


def test_journal_screen(launch, tmp_path):
    api = launch()
    api.create_dossier("A", "B")
    path = tmp_path / "root" / "journal-2026.csv"
    path.write_bytes(b"client;dossier;action;date;debut;fin\nA;B;caf\xe9;2026-12-20;09:00;25:10\nC;D;X;2026-11-01;09:00;10:00\n")
    view = json.loads(json.dumps(api.journal(None, "2026-12")["result"]))
    assert (view["file"], view["lines"], view["rows"]) == ("journal-2026.csv", 2, [])
    assert view["months"] == ["2026-12", "2026-11"]
    assert view["dossiers"] == [["A", "B"], ["C", "D"]]
    assert len(api.journal(["C", "D"], "2026")["result"]["rows"]) == 1
    # An unreadable line, even badly encoded, comes back intact and can be fixed.
    [bad] = view["bad"]
    answer = api.save_slice(bad["line"], "A", "B", "café", "2026-12-20", "09:00", "10:10")
    assert "state" in answer
    assert path.read_text("utf-8").splitlines()[1] == "A;B;CAFÉ;2026-12-20;09:00;10:10"
    [row] = api.journal(None, "2026-12")["result"]["rows"]
    assert api.preview_slice(row["line"], "2026-12-20", "09:30", "09:10")["result"]["next_day"]
    api.delete_slice(row["line"])
    assert api.journal(None, "2026-12")["result"]["rows"] == []


def test_activity_screen(launch, tmp_path):
    api = launch()
    empty = json.loads(json.dumps(api.activity()["result"]))
    assert (empty["year"], empty["years"], empty["total"], empty["parts"]) == (2026, [2026], 0, [])
    api.create_dossier("A", "B")
    (tmp_path / "root" / "journal-2026.csv").write_text(
        "client;dossier;action;date;debut;fin\n"
        "A;B;DEV;2026-12-01;09:00;17:00\nA;C;DEV;2026-12-02;09:00;10:00\n"
    )
    api.close_dossier("A", "B")  # refused as long as DEV has no tag
    api.assign_tag("DEV", "DEV")
    assert "state" in api.close_dossier("A", "B")
    view = json.loads(json.dumps(api.activity(2026, "A", None, True, "2026-12-01")["result"]))
    assert view["days"] == {"2026-12-01": [480, 5], "2026-12-02": [60, 1]}
    assert [(p["key"], p["closed"], p["dossiers"]) for p in view["parts"]] == [
        (["A", "B"], True, 2), (["A", "C"], False, 2),
    ]
    assert view["parts"][0]["weeks"][48] == [480, 2]
    assert view["detail"] == [["A", "B", "DEV", 480]]


def test_sheet_screen(launch, clock, tmp_path):
    api = launch()
    assert api.sheet(None, "current")["result"]["dossier"] is None
    api.create_dossier("A", "B")
    api.save_slice(None, "A", "B", "dev", "2026-12-10", "09:00", "10:10")
    api.save_slice(None, "A", "B", "vieux", "2026-11-10", "09:00", "10:00")
    view = json.loads(json.dumps(api.sheet(None, "current")["result"]))
    assert (view["dossier"], view["missing"], view["total"]) == (["A", "B"], ["DEV"], 0)
    assert view["forgotten"] == {"minutes": 60, "first": "2026-11-10", "last": "2026-11-10"}
    args = ("A", "B", view["first"], view["last"])
    assert api.generate_sheet(*args)["error"]["params"] == {"actions": "DEV"}
    api.assign_tag("DEV", "développement")
    view = api.sheet(["A", "B"], "current")["result"]
    assert (view["days"], view["total"], view["billed"]) == (
        [["2026-12-10", [("DÉVELOPPEMENT", 70)], 70]], 70, 2)
    assert view["actions"][0]["since"] == "2026-12-21"
    answer = api.generate_sheet(*args)
    assert answer["result"]["path"] == "root/2026/A/B/2026-12-01_2026-12-31.xlsx"
    assert (tmp_path / answer["result"]["path"]).exists()
    assert api.generate_sheet(*args)["error"]["code"] == "timesheet_exists"
    assert api.sheet(["A", "B"], "custom", "2026-12-31", "2026-12-01")["error"]["code"] == "period_reversed"


def test_projects_screen(launch):
    api = launch()
    api.create_dossier("A", "B")
    api.start("A", "B", "DEV")
    api._journal.add("X", "Y", "DEV", datetime(2026, 12, 1, 9), datetime(2026, 12, 1, 10))
    api.set_note("A", "B", "Contact : DSI")
    view = json.loads(json.dumps(api.projects()["result"]))
    assert view["unknown"] == [["X", "Y"]]
    [project] = view["projects"]
    assert (project["running"], project["note"], project["active"]) == (True, "Contact : DSI", True)
    assert api.closing_plan("A", "B")["result"]["first"] is None
    answer = api.close_dossier("A", "B")
    assert (answer["result"], answer["state"]["main"], answer["state"]["dossiers"]) == (None, None, [])
    assert api.start("A", "B", "DEV")["error"]["code"] == "dossier_closed"
    assert api.reopen_dossier("A", "B")["state"]["dossiers"] == [("A", "B")]
    assert api.start("A", "B", "DEV")["state"]["main"]


def test_window_mode_is_remembered(launch, tmp_path):
    api, asked = launch(), []
    api._arrange = lambda *mode: asked.append(mode)
    assert api.refresh()["state"]["mini"] is False
    assert api.set_mini(True)["state"]["mini"] is True
    api.set_on_top(False)
    assert asked == [(True, True), (True, False)]
    assert launch()._window_mode() == (True, False)
    (tmp_path / "root").rmdir()  # choosing a folder takes the full window
    assert launch().refresh()["state"]["mini"] is False


def test_settings_screen(launch, tmp_path, monkeypatch):
    api, opened = launch(), []

    def run(command, **options):
        opened.append(command)
        return subprocess.CompletedProcess(command, 1 if "-b" in command else 0)

    monkeypatch.setattr(subprocess, "run", run)
    assert api.settings()["result"]["files"] == []
    api.create_dossier("A", "B")
    api.start("A", "B", "DEV")
    api.assign_tag("DEV", "développement")
    assert api.open_template()["result"] is None
    assert opened[-1] == ["/usr/bin/open", str(tmp_path / "root" / "modele-timesheet.xlsx")]
    view = json.loads(json.dumps(api.settings()["result"]))
    assert view["files"] == ["journal-2026.csv", "dossiers.json", "tags.json", "timesheet.json"]
    assert (view["tags"], view["has_template"], view["warnings"]) == ([["DÉVELOPPEMENT", 1]], True, [])
    assert api.set_theme("auto")["state"]["theme"] == "auto"
    assert api.set_theme("other")["state"]["theme"] == "auto"
    assert api.set_theme("paper")["state"]["theme"] == "paper"
    assert api.set_text_size("large")["state"]["text_size"] == "large"
    assert api.set_text_size("huge")["state"]["text_size"] == "large"


def test_customize_screen(launch, tmp_path):
    api = launch()
    view = json.loads(json.dumps(api.template_layout()["result"]))
    assert (view["options"]["total_label"], view["logo"], view["foreign"]) == ("TOTAL", False, False)
    assert api.save_template({"logo": True}, "data:image/png;base64,???")["error"]["code"] == "logo_invalid"
    dot = base64.b64encode((PACKAGE / "ui" / "icon.png").read_bytes()).decode()
    assert api.save_template({"logo": True, "title": "Relevé"}, "data:image/png;base64," + dot)["result"] is None
    view = launch().template_layout()["result"]
    assert view["options"]["title"] == "Relevé" and view["logo"].startswith("data:image/png;base64,iVBOR")
    template = tmp_path / "root" / "modele-timesheet.xlsx"
    template.write_bytes(b"changed in Excel")
    assert api.template_layout()["result"]["foreign"]
    kept = "modele-timesheet-2026-12-21.xlsx"
    assert api.save_template({})["error"] == {"code": "template_foreign", "params": {"file": kept}}
    assert template.read_bytes() == b"changed in Excel"
    assert api.save_template({}, None, True)["result"] == kept
    assert (tmp_path / "root" / kept).read_bytes() == b"changed in Excel"


def test_total_in_days(launch, tmp_path):
    api = launch()
    api.create_dossier("A", "B")
    api.save_slice(None, "A", "B", "DEV", "2026-12-18", "08:00", "18:00")
    assert api.refresh()["state"]["dossier_days"] == 1.25  # 8 hours by default
    assert api.set_day_hours(7.5)["state"]["dossier_days"] == 1.33
    for wrong in (0, -1, 25, None, "8"):
        assert api.set_day_hours(wrong)["error"]["code"] == "day_hours_invalid"
    assert launch().settings()["result"]["day_hours"] == 7.5
    Config(tmp_path / "config").set(day_hours=0)
    assert launch().refresh()["state"]["dossier_days"] == 1.25


def wait_for_checks():
    for thread in threading.enumerate():
        if thread is not threading.current_thread():
            thread.join(5)


def test_update_check(launch, clock):
    api, asked = launch(), []
    api._latest = lambda: asked.append(1) or "v99.9.0"
    assert api.refresh()["state"]["update"] is None  # the answer comes later
    wait_for_checks()
    update = api.refresh()["state"]["update"]
    assert (update["version"], update["hidden"], len(asked)) == ("99.9.0", False, 1)

    assert api.hide_update()["state"]["update"]["hidden"] is True
    api = launch()  # remembered, and not asked again on the same day
    api._latest = lambda: asked.append(1) or "v99.10.0"
    assert api.refresh()["state"]["update"]["hidden"] is True
    clock.set("2026-12-22 09:01:00")
    api.refresh()
    wait_for_checks()
    update = api.refresh()["state"]["update"]
    assert (update["version"], update["hidden"], len(asked)) == ("99.10.0", False, 2)


def test_update_check_failure_and_switch(launch, clock):
    api, asked = launch(), []
    api._latest = lambda: asked.append(1)
    for _ in range(3):
        assert "error" not in api.refresh()
        wait_for_checks()
    assert len(asked) == 1 and api.settings()["result"]["last_check"] is None
    assert api.check_updates_now()["error"]["code"] == "update_failed"

    api.set_check_updates(False)
    clock.set("2026-12-25 09:00:00")
    api.refresh()
    wait_for_checks()
    assert len(asked) == 2  # only the one asked by hand
    api._latest = lambda: "v0.1.0"
    assert api.check_updates_now()["state"]["update"] is None
    assert api.settings()["result"]["last_check"] == "2026-12-25T09:00"
