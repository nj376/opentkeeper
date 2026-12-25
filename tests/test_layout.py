import io
from datetime import date

import pytest
from openpyxl import load_workbook
from PIL import Image as Picture
from test_timesheet import FIRST, LABELS, LAST, december, make

from opentkeeper.core.files import conflicted_copies
from opentkeeper.core.layout import LOGO_NAME, Layout
from opentkeeper.core.text import CoreError
from opentkeeper.core.timesheet import TEMPLATE_NAME, template_warnings
from opentkeeper.core.totals import Sheet

TODAY = date(2026, 12, 26)
EVERYTHING = {
    "logo": True, "signature": True, "actions": True, "recap": True, "long_dates": True,
    "decimal": True, "coords": "Votre société\n75000 Paris", "footer": "Merci.\n=1+1",
    "accent": "#1d4e89", "font": "Georgia", "title": "=Relevé",
}


def picture(size=(3000, 1000), kind="PNG", mode="RGB"):
    buffer = io.BytesIO()
    Picture.new(mode, size, "red" if mode == "RGB" else 0).save(buffer, kind)
    return buffer.getvalue()


def column(ws, letter):
    return [cell.value for cell in ws[letter]]


def refused(*args, **options):
    with pytest.raises(CoreError) as error:
        Layout(args[0]).save(*args[1:], **options)
    return error.value.code


def test_everything(examples):
    assert Layout(examples).save(EVERYTHING, picture(), LABELS, TODAY) is None
    assert template_warnings(examples) == []
    ws = make(examples)
    assert column(ws, "A")[:8] == [
        "Votre société\n75000 Paris", None, "=Relevé", "DUPONT", "REFONTE SITE",
        "Du 01/12/2026 au 31/12/2026", None, "Travail"]
    assert ws["A3"].data_type == "s"
    assert column(ws, "A")[9:14] == ["DÉVELOPPEMENT", "DEV", "RÉUNION", "CALL AVEC LE DSI", None]
    assert "COMPILATION" in column(ws, "A")
    assert ws["A9"].is_date and ws["A9"].number_format == "[$-40C]dddd d mmmm yyyy"
    # 1 December: 3 h 20 and 1 h, in hours.
    assert column(ws, "B")[9:13] == pytest.approx([200 / 60, 200 / 60, 1, 1])
    recap = column(ws, "A").index("PAR TAG")
    assert column(ws, "A")[recap + 1:recap + 4] == ["DÉVELOPPEMENT", "RECETTE", "RÉUNION"]
    total = column(ws, "A").index("TOTAL")
    assert sum(column(ws, "C")[recap + 1:recap + 4]) == pytest.approx(919 / 60)
    assert column(ws, "C")[total:total + 2] == [pytest.approx(919 / 60), 16]
    assert {ws.cell(total + n, 3).number_format for n in (1, 2)} == {'0.00" h"'}
    assert ws.cell(total + 2, 1).fill.fgColor.rgb == "001D4E89"
    assert column(ws, "A")[total + 3] == "Merci.\n=1+1"
    assert str(column(ws, "A")[-1]) == "Bon pour accord\nDate et signature du client"
    [image] = ws._images
    assert (image.width, image.height) == (1200, 400)  # shown smaller
    assert (image.anchor.ext.width, image.anchor.ext.height) == (210 * 9525, 70 * 9525)
    assert (image.anchor._from.row, image.anchor._from.col) == (0, 1)


def test_bare_sheet(examples):
    off = {k: False for k in ("day_total", "total", "billed")}
    Layout(examples).save(off, None, LABELS, TODAY)
    ws = make(examples, Sheet({FIRST: {"A": 1}, LAST: {"A": 2}}, (), ()))
    assert column(ws, "A")[6:] == [
        ws["A7"].value, "A", ws["A9"].value, "A", None]
    assert set(column(ws, "C")) == {None, "Total"}


def test_choices_are_kept(examples):
    layout = Layout(examples)
    layout.save(EVERYTHING, picture((60, 60), "JPEG"), LABELS, TODAY)
    layout.save({"title": "Autre"}, None, LABELS, TODAY)
    options = Layout(examples).options(LABELS)
    assert (options["title"], options["font"], options["logo"]) == ("Autre", "Georgia", True)
    layout.save({"logo": False}, None, LABELS, TODAY)
    assert (examples / LOGO_NAME).exists() and not load_workbook(examples / TEMPLATE_NAME).active._images
    # A missing template comes back as it was chosen.
    (examples / TEMPLATE_NAME).unlink()
    assert layout.create(LABELS) and not layout.is_foreign()
    assert load_workbook(examples / TEMPLATE_NAME).active["A3"].value == "Autre"


def test_changes_made_in_excel_are_not_lost(examples):
    layout, template = Layout(examples), examples / TEMPLATE_NAME
    template.write_bytes(b"mine")
    assert layout.is_foreign()
    assert refused(examples, {}, None, LABELS, TODAY) == "template_foreign"
    assert template.read_bytes() == b"mine" and not (examples / "timesheet.json").exists()
    assert layout.save({}, None, LABELS, TODAY, replace=True) == "modele-timesheet-2026-12-26.xlsx"
    assert not layout.is_foreign()
    template.write_bytes(b"mine again")
    assert layout.save({}, None, LABELS, TODAY, replace=True) == "modele-timesheet-2026-12-26-2.xlsx"
    assert [(examples / f"modele-timesheet-2026-12-26{n}.xlsx").read_bytes() for n in ("", "-2")] == [
        b"mine", b"mine again"]


@pytest.mark.parametrize("options, code", [
    ({"font": "Comic"}, "template_option_invalid"),
    ({"accent": "red"}, "template_option_invalid"),
    ({"title": "x" * 81}, "template_option_invalid"),
    ({"title": "a\x00"}, "template_option_invalid"),
    ({"recap": 1}, "template_option_invalid"),
    ({"footer": "{{nom}}"}, "template_unknown_marker"),
    ({"footer": "{{jour}}"}, "template_marker_count"),
    ({"logo": True}, "logo_missing"),
])
def test_refusals(examples, options, code):
    assert refused(examples, options, None, LABELS, TODAY) == code
    assert not (examples / TEMPLATE_NAME).exists() and not (examples / "timesheet.json").exists()


def test_refused_logo_and_damaged_choices(examples):
    assert refused(examples, {"logo": True}, b"not an image", LABELS, TODAY) == "logo_invalid"
    assert refused(examples, {"logo": True}, picture((9, 9), "GIF"), LABELS, TODAY) == "logo_invalid"
    for damaged in ("{", '{"options": {"font": "Comic"}}', '{"options": 3}'):
        (examples / "timesheet.json").write_text(damaged)
        assert refused(examples, {}, None, LABELS, TODAY) == "json_invalid"
        assert (examples / "timesheet.json").read_text() == damaged


def test_marker_in_a_text_and_light_accent(examples):
    Layout(examples).save({"footer": "Total : {{total_facture}}", "accent": "#ffe08a"}, None, LABELS, TODAY)
    ws = make(examples, december(examples))
    assert column(ws, "A")[-1] == "Total : 16 h"
    assert ws.cell(ws.max_row - 2, 1).font.color.rgb == "0018181B"


def test_conflicted_copy_of_the_choices(tmp_path):
    for name in ("timesheet.json", "timesheet (conflicted copy).json"):
        (tmp_path / name).touch()
    assert conflicted_copies(tmp_path) == ["timesheet (conflicted copy).json"]
