import io
import json
import zipfile
from datetime import date, datetime
from pathlib import Path

import pytest
from openpyxl import Workbook, load_workbook
from openpyxl.cell.rich_text import CellRichText, TextBlock
from openpyxl.cell.text import InlineFont
from openpyxl.drawing.image import Image
from openpyxl.formatting.rule import CellIsRule
from openpyxl.styles import Alignment, Font, PatternFill
from PIL import Image as Picture

import opentkeeper
from opentkeeper.core.journal import Journal
from opentkeeper.core.layout import Layout
from opentkeeper.core.text import CoreError
from opentkeeper.core.timesheet import (
    TEMPLATE_NAME, generate, sheet_path, template_warnings,
)
from opentkeeper.core.totals import Sheet, build_sheet

TAGS = {
    "CALL AVEC LE DSI": "RÉUNION", "DEV": "DÉVELOPPEMENT",
    "COMPILATION": "DÉVELOPPEMENT", "RECETTE CLIENT": "RECETTE",
}
FIRST, LAST = date(2026, 12, 1), date(2026, 12, 31)
I18N = Path(opentkeeper.__file__).parent / "ui" / "i18n"
LABELS = json.loads((I18N / "fr.json").read_text("utf-8"))


def december(root, tags=TAGS):
    slices = Journal(root).read().slices
    return build_sheet(slices, "DUPONT", "REFONTE SITE", FIRST, LAST, tags)


def make(root, sheet=None, **options):
    path = generate(root, sheet or december(root), "DUPONT", "REFONTE SITE", FIRST, LAST, **options)
    return load_workbook(path, rich_text=True).active


def hm(cell):
    """Duration cell to minutes, checking that it is a real Excel duration."""
    if cell.value is None:
        return None
    value = cell.value
    # openpyxl reads [h]:mm cells back as timedelta (or time/datetime).
    if hasattr(value, "total_seconds"):
        minutes = value.total_seconds() / 60
    elif hasattr(value, "hour"):
        minutes = value.hour * 60 + value.minute
    else:
        minutes = value * 1440
    assert ("[h]" if minutes >= 1440 else "h:mm") in cell.number_format
    return round(minutes)


def lines(ws, first=1):
    """The rows as shown: text, date, or minutes."""
    def shown(cell):
        if cell.value is None or isinstance(cell.value, (str, int)):
            return cell.value
        return cell.value.date() if cell.is_date and "y" in cell.number_format else hm(cell)
    return [tuple(map(shown, row)) for row in ws.iter_rows(min_row=first)]


def plain_template(root, change=lambda ws: None):
    """A day block on rows 5 to 7, then saved after `change(ws)`."""
    book = Workbook()
    ws = book.active
    for ref, value in {
        "A1": "Client", "B1": "{{client}}",
        "A5": "{{jour}}", "A6": "{{tag}}", "B6": "{{duree}}", "C7": "{{total_jour}}",
        "A8": "Total", "C8": "{{total_reel}}",
        "A9": "Facturé", "C9": "{{total_facture}}", "A11": "Merci",
    }.items():
        ws[ref] = value
    change(ws)
    book.save(root / TEMPLATE_NAME)


def test_default_template(examples):
    """The layout asked for: a block per day, a line per tag, the day total aside."""
    assert Layout(examples).create(LABELS)
    assert not Layout(examples).create(LABELS)
    assert template_warnings(examples) == []
    ws = make(examples, Sheet({
        date(2026, 12, 21): {"ANALYSE": 1, "RÉUNION": 60},
        date(2026, 12, 22): {"ANALYSE": 50, "RÉUNION": 60, "VISIO": 120},
    }, (), ()))
    assert [ws[r].value for r in ("A1", "A2", "A3", "A4")] == [
        "Feuille de temps", "DUPONT", "REFONTE SITE", "Du 01/12/2026 au 31/12/2026",
    ]
    assert lines(ws, 6) == [
        ("Travail", "Durée", "Total"),
        (date(2026, 12, 21), None, None),
        ("ANALYSE", 1, None),
        ("RÉUNION", 60, None),
        (None, None, 61),
        (date(2026, 12, 22), None, None),
        ("ANALYSE", 50, None),
        ("RÉUNION", 60, None),
        ("VISIO", 120, None),
        (None, None, 230),
        (None, None, None),
        ("TOTAL", None, 291),
        ("FACTURÉ", None, 5),
    ]
    assert (ws["B8"].number_format, ws["C18"].number_format) == ("hh:mm", '00":00"')
    assert [ws.row_dimensions[r].height for r in (7, 9, 11, 14, 15, 18)] == [24, 19, 24, 19, 21, 30]
    assert ws["A14"].alignment.indent == 2


def test_figures_of_december(examples):
    Layout(examples).create(LABELS)
    shown = lines(make(examples), 7)
    assert shown[:4] == [
        (date(2026, 12, 1), None, None), ("DÉVELOPPEMENT", 200, None), ("RÉUNION", 60, None), (None, None, 260),
    ]
    assert [r[2] for r in shown if r[2]] == [260, 310, 190, 89, 70, 919, 16]


def test_many_tags(examples):
    Layout(examples).create(LABELS)
    tags = {f"TAG {n:02d}": 10 for n in range(30)}
    ws = make(examples, Sheet({FIRST: tags, LAST: tags}, (), ()))
    assert ws.max_column == 3
    assert [r[0] for r in lines(ws, 8)[:30]] == list(tags)
    assert lines(ws)[-2:] == [("TOTAL", None, 600), ("FACTURÉ", None, 10)]


def test_style_sizes_and_neighbours(examples):
    fill = PatternFill("solid", fgColor="FFCC00")

    def change(ws):
        ws["B6"].fill = fill
        ws["B6"].font = Font(name="Courier", bold=True)
        ws["B6"].number_format = "h:mm"
        ws["A5"].number_format = "d mmmm yyyy"
        ws.column_dimensions["B"].width = 30
        ws.row_dimensions[6].height = 33
        for area in ("A2:C2", "A5:C5", "A7:B7", "A9:B9", "A11:A12"):
            ws.merge_cells(area)
        ws.conditional_formatting.add("B6", CellIsRule(operator="greaterThan", formula=["0"], fill=fill))
        ws.print_area = "A1:C11"

    plain_template(examples, change)
    days = {FIRST: {"A": 1, "B": 2}, LAST: {"C": 3}}
    ws = make(examples, Sheet(days, (), ()))
    # 5 date, 6 A, 7 B, 8 total, 9 date, 10 C, 11 total, 12 total, 13 billed, 15 thanks
    assert [ws.cell(r, 2).fill.fgColor.rgb == "00FFCC00" for r in range(5, 12)] == [
        False, True, True, False, False, True, False]
    assert ws["B10"].font.name == "Courier" and ws["B10"].font.b
    assert ws["B6"].number_format == "h:mm"
    assert ws["A9"].number_format == "d mmmm yyyy"
    assert ws.column_dimensions["B"].width == 30
    assert [ws.row_dimensions[r].height for r in (5, 6, 7, 8, 10)] == [None, 33, 33, None, 33]
    assert {str(r) for r in ws.merged_cells.ranges} == {
        "A2:C2", "A5:C5", "A9:C9", "A8:B8", "A11:B11", "A13:B13", "A15:A16"}
    assert {str(f.sqref) for f in ws.conditional_formatting} == {"B6 B7 B10"}
    assert ws["A15"].value == "Merci"
    assert ws.print_area == "'Sheet'!$A$1:$C$15"


def test_block_without_total_and_merged_date(examples):
    def change(ws):
        ws["C7"] = None
        ws["A5"], ws["A6"], ws["B6"], ws["C6"] = "{{jour}}", None, "{{tag}}", "{{duree}}"
        ws.merge_cells("A5:A6")

    plain_template(examples, change)
    ws = make(examples, Sheet({FIRST: {"A": 1, "B": 2}, LAST: {"C": 3}}, (), ()))
    assert {str(r) for r in ws.merged_cells.ranges} == {"A5:A7", "A8:A9"}
    assert [(ws.cell(r, 2).value, hm(ws.cell(r, 3))) for r in (6, 7, 9)] == [("A", 1), ("B", 2), ("C", 3)]


@pytest.mark.parametrize("anchor, expected", [("A1", (0, 0)), ("C1", (0, 2)), ("A11", (24, 0))])
def test_logo(examples, anchor, expected):
    buffer = io.BytesIO()
    Picture.new("RGBA", (90, 30), (226, 0, 26, 128)).save(buffer, "PNG")

    def change(ws):
        ws.add_image(Image(io.BytesIO(buffer.getvalue())), anchor)

    plain_template(examples, change)
    path = generate(examples, december(examples), "DUPONT", "REFONTE SITE", FIRST, LAST)
    with zipfile.ZipFile(path) as package:
        [name] = [n for n in package.namelist() if n.startswith("xl/media/")]
        assert package.read(name) == buffer.getvalue()
        drawing = package.read("xl/drawings/drawing1.xml").decode()
    # Without its size, macOS Quick Look would not show it.
    assert f'<a:ext cx="{90 * 9525}" cy="{30 * 9525}"' in drawing.replace(" />", "/>")
    ws = load_workbook(path).active
    [image] = ws._images
    assert (image.anchor._from.row, image.anchor._from.col) == expected
    if anchor == "A11":
        assert ws.cell(expected[0] + 1, 1).value == "Merci"


def test_one_tag_one_day(examples):
    plain_template(examples)
    ws = make(examples, Sheet({FIRST: {"DEV": 1700}}, (), ()))
    assert (hm(ws["B6"]), hm(ws["C7"]), hm(ws["C8"])) == (1700, 1700, 1700)
    assert (ws["C9"].value, ws["C9"].number_format) == (29, '0" h"')
    assert ws.dimensions == "A1:C11"


def test_actions_and_summary(examples):
    """A row per action under each tag, and one per tag below the days."""
    logo = io.BytesIO()
    Picture.new("RGB", (40, 40)).save(logo, "PNG")

    def change(ws):
        ws.insert_rows(7)
        ws["A7"], ws["B7"] = "{{action}}", "{{duree_action}}"
        ws["A11"], ws["C11"] = "{{recap_tag}}", "{{recap_duree}}"
        ws["B6"].number_format = "0.00"
        ws["A7"].alignment = Alignment(wrap_text=True)
        ws.row_dimensions[7].height = 15
        ws.merge_cells("A11:B11")
        ws.add_image(Image(logo), "A12")

    plain_template(examples, change)
    long_label = "UNE ACTION AU LIBELLÉ VRAIMENT TROP LONG POUR TENIR SUR UNE LIGNE"
    ws = make(examples, Sheet(
        {FIRST: {"A": 3, "B": 4}, LAST: {"A": 90}}, (), (),
        details={(FIRST, "A"): {"X": 1, "Y": 2}, (FIRST, "B"): {long_label: 4}, (LAST, "A"): {"X": 90}},
    ))
    shown = [tuple(c.value for c in row) for row in ws.iter_rows(min_row=5)]
    assert [r[0] for r in shown] == [
        datetime(2026, 12, 1), "A", "X", "Y", "B", long_label, None,
        datetime(2026, 12, 31), "A", "X", None, "Total", "Facturé", "A", "B", "Merci"]
    assert (ws["B13"].value, ws["B13"].number_format) == (1.5, "0.00")
    assert [hm(ws[r]) for r in ("B7", "B8", "B10", "B14", "C18", "C19")] == [1, 2, 4, 90, 93, 4]
    assert {str(r) for r in ws.merged_cells.ranges} == {"A18:B18", "A19:B19"}
    assert ws.row_dimensions[7].height == 15 < ws.row_dimensions[10].height
    assert ws._images[0].anchor._from.row == 19


def test_text_around_markers(examples):
    def change(ws):
        ws["A2"] = "{{ Client }} : {{total_reel}}, soit {{total_facture}}"
        ws["A3"] = CellRichText("Dossier ", TextBlock(InlineFont(b=True), "{{dossier}}"))

    plain_template(examples, change)
    ws = make(examples, Sheet({FIRST: {"=1+1": 1635}}, (), ()))
    assert ws["A2"].value == "DUPONT : 27 h 15, soit 28 h"
    assert ws["A3"].value[1].font.b and str(ws["A3"].value) == "Dossier REFONTE SITE"
    assert (ws["A6"].value, ws["A6"].data_type) == ("=1+1", "s")


@pytest.mark.parametrize("cells, code", [
    ({"A5": None}, "template_marker_count"),
    ({"A10": "{{jour}}"}, "template_marker_count"),
    ({"A10": "{{clien}}"}, "template_unknown_marker"),
    ({"B6": None, "B7": "{{duree}}"}, "template_marker_position"),
    ({"B7": "{{total_facture}}"}, "template_marker_position"),
    ({"C6": "{{total_jour}}"}, "template_marker_position"),
    ({"A1": "{{total_jour}}"}, "template_marker_position"),
    ({"A1": "{{action}}"}, "template_marker_position"),
    ({"B7": "{{duree_action}}"}, "template_marker_position"),
    ({"A2": "{{recap_tag}}"}, "template_marker_position"),
    ({"A10": "{{recap_tag}}", "A11": "{{recap_duree}}"}, "template_marker_position"),
    ({"A10": "{{recap_tag}}", "B10": "{{recap_tag}}"}, "template_marker_count"),
    ({"A10": "=C8*50"}, "template_formula"),
    ({"A10": "=SUM(A:A)"}, "template_formula"),
    # Templates of the former layout, with one column per tag.
    ({"A10": "{{total_tag}}"}, "template_tag_columns"),
    ({"A6": None, "B4": "{{tag}}"}, "template_tag_columns"),
])
def test_refused_templates(examples, cells, code):
    def change(ws):
        for ref, value in cells.items():
            ws[ref] = value

    plain_template(examples, change)
    with pytest.raises(CoreError) as error:
        make(examples)
    assert error.value.code == code
    assert not (examples / "2026").exists()


def test_refused_merge_and_harmless_formula(examples):
    plain_template(examples, lambda ws: ws.merge_cells("A6:A8"))
    with pytest.raises(CoreError) as error:
        make(examples)
    assert error.value.code == "template_marker_position"

    def change(ws):
        ws["C1"] = "=TODAY()"
        ws["C2"] = "=A1&A2"

    plain_template(examples, change)
    ws = make(examples)
    assert (ws["C1"].value, ws["C2"].value) == ("=TODAY()", "=A1&A2")


def test_refusals_before_writing(examples):
    def code(*args, **options):
        with pytest.raises(CoreError) as error:
            make(*args, **options)
        return error.value.code

    assert code(examples) == "template_missing"
    (examples / TEMPLATE_NAME).write_text("not a workbook")
    assert code(examples) == "template_invalid"
    create = examples / TEMPLATE_NAME
    create.unlink()
    Layout(examples).create(LABELS)
    assert code(examples, december(examples, {"DEV": "X"})) == "actions_without_tag"
    assert code(examples, Sheet({}, (), ())) == "timesheet_empty"
    make(examples)
    path = sheet_path(examples, "DUPONT", "REFONTE SITE", FIRST, LAST)
    path.write_text("edited by hand")
    assert code(examples) == "timesheet_exists"
    assert path.read_text() == "edited by hand"
    make(examples, overwrite=True)


def test_paths(tmp_path):
    path = sheet_path(tmp_path, "MARTIN SA", "AUDIT SÉCURITÉ", date(2026, 12, 15), date(2027, 1, 15))
    assert path == tmp_path / "2027/MARTIN SA/AUDIT SÉCURITÉ/2026-12-15_2027-01-15.xlsx"
    assert sheet_path(tmp_path, "A/B", "..", FIRST, LAST).parent == tmp_path / "2026/A-B/-."


def test_translations_have_the_same_keys():
    english = json.loads((I18N / "en.json").read_text("utf-8"))
    assert english.keys() == LABELS.keys()
    assert "\u2014" not in "".join([*english.values(), *LABELS.values()])


@pytest.mark.parametrize("author, expected", [
    (None, "OpenTKeeper"), ("", "OpenTKeeper"), ("U-CIE", "U-CIE"),
])
def test_author_is_always_set(examples, author, expected):
    """macOS Quick Look refuses to preview a workbook without an author."""
    plain_template(examples, lambda ws: setattr(ws.parent.properties, "creator", author))
    path = generate(examples, december(examples), "DUPONT", "REFONTE SITE", FIRST, LAST)
    assert load_workbook(path).properties.creator == expected
