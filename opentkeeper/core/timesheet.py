"""Excel time sheets, filled from the template, whoever made it (see layout.py).

The template holds a day block, from the row of {{jour}} to the row of
{{total_jour}}. It is repeated for each worked day and, inside it, the row of
{{tag}} is repeated for each tag of that day, along with the row of {{action}},
if any, for each action of that tag. Below, the row of {{recap_tag}} is repeated
for each tag of the period. Whatever lies below moves down.
"""

import io
import math
import re
import zipfile
from copy import copy
from dataclasses import dataclass
from pathlib import Path
from xml.etree import ElementTree

from openpyxl import load_workbook
from openpyxl.cell import Cell, MergedCell
from openpyxl.cell.rich_text import CellRichText, TextBlock
from openpyxl.drawing.spreadsheet_drawing import OneCellAnchor, TwoCellAnchor
from openpyxl.formatting.formatting import ConditionalFormattingList
from openpyxl.formula import Tokenizer
from openpyxl.styles.numbers import is_date_format
from openpyxl.utils import get_column_letter, range_boundaries
from openpyxl.utils.exceptions import InvalidFileException
from openpyxl.utils.units import pixels_to_EMU
from openpyxl.worksheet.cell_range import CellRange, MultiCellRange
from openpyxl.worksheet.dimensions import RowDimension
from openpyxl.xml.constants import DRAWING_NS, SHEET_DRAWING_NS

from .files import read_bytes, write_bytes
from .text import CoreError

TEMPLATE_NAME = "modele-timesheet.xlsx"
MARKER = re.compile(r"\{\{\s*(\w+)\s*\}\}")
DAY_MARKERS = {"jour", "total_jour"}
TAG_MARKERS = {"tag", "duree"}
ACTION_MARKERS = {"action", "duree_action"}
RECAP_MARKERS = {"recap_tag", "recap_duree"}
TOTAL_MARKERS = {"total_reel", "total_facture"}
MARKERS = (
    DAY_MARKERS | TAG_MARKERS | ACTION_MARKERS | RECAP_MARKERS | TOTAL_MARKERS
    | {"client", "dossier", "periode_debut", "periode_fin"}
)
DURATIONS = {"duree", "duree_action", "recap_duree", "total_jour"} | TOTAL_MARKERS
MAX_ROW = 1048576


# --- Output path -----------------------------------------------------------


def _folder_name(label):
    name = re.sub(r"[/:]", "-", label)
    return "-" + name[1:] if name.startswith(".") else name


def sheet_path(root, client, dossier, first, last):
    """A period over two years is filed under the year of its end."""
    folder = Path(root) / str(last.year) / _folder_name(client) / _folder_name(dossier)
    return folder / f"{first.isoformat()}_{last.isoformat()}.xlsx"


# --- Reading the template --------------------------------------------------


def template_warnings(root):
    """Codes for the template's contents that openpyxl cannot carry over."""
    found = set()
    data = _template_bytes(root)
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as package:
            for name in package.namelist():
                if re.fullmatch(r"xl/drawings/[^/]+\.xml", name):
                    xml = package.read(name)
                    if re.search(rb"<(\w+:)?(sp|grpSp|cxnSp|graphicFrame)[ >]", xml):
                        found.add("template_shapes_lost")
                    if re.search(rb"<(\w+:)?srcRect\s+\w", xml):
                        found.add("template_crop_lost")
                elif re.fullmatch(r"xl/worksheets/[^/]+\.xml", name):
                    if b"legacyDrawingHF" in package.read(name):
                        found.add("template_header_image_lost")
                elif re.search(r"\.(emf|wmf)$", name, re.I):
                    found.add("template_vector_image_lost")
    except zipfile.BadZipFile:
        raise CoreError("template_invalid") from None
    return sorted(found)


def _template_bytes(root):
    data = read_bytes(Path(root) / TEMPLATE_NAME)
    if data is None:
        raise CoreError("template_missing")
    return data


def _markers(value):
    return MARKER.findall(str(value).lower()) if isinstance(value, (str, CellRichText)) else []


@dataclass(frozen=True)
class _Table:
    """Rows of the template that are repeated: the day block, then the summary."""

    sheet: object
    first: int
    tag: int
    action: int | None
    last: int
    recap: int | None


def _locate_table(book):
    """Validate the markers and return the table."""
    places = {}
    for ws in book.worksheets:
        for row in ws.iter_rows():
            for cell in row:
                for name in _markers(cell.value):
                    if name == "total_tag":
                        # Before 1.0.0, templates had one column per tag.
                        raise CoreError("template_tag_columns")
                    if name not in MARKERS:
                        raise CoreError(
                            "template_unknown_marker", marker=name, cell=cell.coordinate
                        )
                    places.setdefault(name, []).append(cell)
    for name in ("jour", "tag", "duree"):
        if len(places.get(name, [])) != 1:
            raise CoreError(
                "template_marker_count", marker=name, count=len(places.get(name, []))
            )
    for name in ACTION_MARKERS | RECAP_MARKERS:
        if len(places.get(name, [])) > 1:
            raise CoreError("template_marker_count", marker=name, count=len(places[name]))
    day, tag = places["jour"][0], places["tag"][0]
    ws, tag_row = day.parent, tag.row
    if tag.parent is ws and tag_row < day.row:
        raise CoreError("template_tag_columns")

    def check(cell, name, valid):
        if not valid:
            raise CoreError("template_marker_position", marker=name, cell=cell.coordinate)

    check(tag, "tag", tag.parent is ws)
    duration = places["duree"][0]
    check(duration, "duree", duration.parent is ws and duration.row == tag_row)
    action_row = recap_row = None
    for cell in places.get("action", []):
        check(cell, "action", cell.parent is ws and cell.row == tag_row + 1)
        action_row = cell.row
    for cell in places.get("duree_action", []):
        check(cell, "duree_action", cell.parent is ws and cell.row == action_row)
    for cell in places.get("total_jour", []):
        # On the row of the tag, it would be repeated under every tag.
        check(cell, "total_jour", cell.parent is ws and cell.row >= day.row
              and cell.row not in (tag_row, action_row))
    first = day.row
    last = max(tag_row, action_row or 0, *(c.row for c in places.get("total_jour", [])), 0)
    for cell in places.get("recap_tag", []):
        check(cell, "recap_tag", cell.parent is ws and cell.row > last)
        recap_row = cell.row
    for cell in places.get("recap_duree", []):
        check(cell, "recap_duree", cell.parent is ws and cell.row == recap_row)
    for name in TOTAL_MARKERS:
        for cell in places.get(name, []):
            check(cell, name, cell.parent is not ws or not first <= cell.row <= last)
    for area in ws.merged_cells.ranges:
        for name in ACTION_MARKERS | RECAP_MARKERS:
            for cell in places.get(name, []):
                if cell.coordinate in area:
                    check(cell, name, area.min_row == area.max_row)
        for name in DAY_MARKERS | TAG_MARKERS:
            for cell in places.get(name, []):
                if cell.coordinate in area:
                    check(cell, name, first <= area.min_row and area.max_row <= last
                          and (name in DAY_MARKERS or area.min_row == area.max_row))
    if ws.tables:
        raise CoreError("template_excel_table", name=next(iter(ws.tables)))
    _check_formulas(book, ws, first)
    return _Table(ws, first, tag_row, action_row, last, recap_row)


def _check_formulas(book, table_sheet, first):
    """Refuse formulas reading cells that are about to move: they would be wrong."""
    for ws in book.worksheets:
        for row in ws.iter_rows():
            for cell in row:
                if cell.data_type != "f":
                    continue
                formula = getattr(cell.value, "text", cell.value)
                for token in Tokenizer(str(formula)).items:
                    if token.type != "OPERAND" or token.subtype != "RANGE":
                        continue
                    sheet, _, ref = token.value.rpartition("!")
                    if (sheet.strip("'").replace("''", "'") or ws.title) != table_sheet.title:
                        continue
                    try:
                        last_row = range_boundaries(ref)[3]
                    except ValueError:
                        continue  # a defined name
                    if (last_row or MAX_ROW) >= first:
                        raise CoreError("template_formula", cell=cell.coordinate)


# --- Repeating the day block -----------------------------------------------


class _Rows:
    """Where the rows of the template go once the repeated ones are copied.

    Each copy comes with the values of its own markers.
    """

    def __init__(self, table, sheet):
        self.top, self.bottom, self.recap = table.first, table.last, table.recap
        self.days = []  # for each day, {template row: [(new row, values), ...]}
        new = self.top
        for day, cells in sheet.days.items():
            common = {"jour": day, "total_jour": sheet.day_total(day)}
            block = {row: [] for row in range(self.top, self.bottom + 1)}

            def add(row, **values):
                nonlocal new
                block[row].append((new, common | values))
                new += 1

            for row in block:
                if row == table.tag:
                    for tag, minutes in cells.items():
                        add(row, tag=tag, duree=minutes)
                        if table.action:
                            for action, part in sheet.details.get((day, tag), {}).items():
                                add(table.action, action=action, duree_action=part)
                elif row != table.action:
                    add(row)
            self.days.append(block)
        self.extra = new - 1 - self.bottom
        self.tags = [
            ((self.recap or 0) + self.extra + index, {"recap_tag": tag, "recap_duree": minutes})
            for index, (tag, minutes) in enumerate(sheet.tags.items())
        ]

    def copies(self, row):
        """(new row, values) for each copy of a template row."""
        if self.top <= row <= self.bottom:
            return [copy for block in self.days for copy in block[row]]
        return self.tags if row == self.recap else [(self.first(row), {})]

    def first(self, row):
        if row < self.top:
            return row
        if row <= self.bottom:
            return self.days[0][row][0][0]
        more = len(self.tags) - 1 if self.recap and row > self.recap else 0
        return min(row + self.extra + more, MAX_ROW)

    def last(self, row):
        if self.top <= row <= self.bottom:
            return self.days[-1][row][-1][0]
        return self.copies(row)[-1][0]

    def stretched(self, area):
        return _on_rows(area, self.first(area.min_row), self.last(area.max_row))

    def placed(self, area):
        """The copies of an area of the template: one a day if it lies in the block."""
        in_block = self.top <= area.min_row and area.max_row <= self.bottom
        if area.min_row == area.max_row and (in_block or area.min_row == self.recap):
            return [_on_rows(area, new, new) for new, _ in self.copies(area.min_row)]
        if not in_block:
            return [self.stretched(area)]
        return [_on_rows(area, block[area.min_row][0][0], block[area.max_row][-1][0])
                for block in self.days]


def _on_rows(area, first, last):
    return CellRange(min_row=first, max_row=last, min_col=area.min_col, max_col=area.max_col)


def _expand(ws, rows):
    """Repeat the rows. Return {new row: values of its own markers}."""
    merged = [CellRange(r.coord) for r in ws.merged_cells.ranges]
    source = sorted(ws._cells.items())
    # openpyxl's insert_rows() leaves styles, merges and sizes behind, so the
    # grid is rebuilt instead.
    ws.merged_cells = MultiCellRange()
    ws._cells = {}
    ws._hyperlinks = []
    origin = {}
    for (row, column), old in source:
        for new_row, values in rows.copies(row):
            origin[new_row] = values
            cell = Cell(ws, new_row, column)
            cell._style = copy(old._style)
            ws._cells[new_row, column] = cell
            if isinstance(old, MergedCell):
                continue
            cell._value, cell.data_type = old._value, old.data_type
            if old.hyperlink:
                cell.hyperlink = copy(old.hyperlink)
                cell._style = copy(old._style)
            if old.comment:
                cell.comment = copy(old.comment)
    for area in merged:
        for target in rows.placed(area):
            ws.merge_cells(target.coord)

    old_rows = list(ws.row_dimensions.items())
    ws.row_dimensions.clear()
    for index, old in old_rows:
        for new, _ in rows.copies(index):
            dimension = RowDimension(
                ws, index=new, ht=old.ht, hidden=old.hidden,
                outlineLevel=old.outlineLevel, collapsed=old.collapsed,
            )
            dimension._style = copy(old._style)
            ws.row_dimensions[new] = dimension
    _move_images(ws, rows)

    def moved(areas):
        return " ".join(new.coord for area in areas for new in rows.placed(area))

    # ponytail: rule formulas are not translated, only their ranges move; use
    # Translator if a template needs relative references in conditional formats.
    formats, ws.conditional_formatting = ws.conditional_formatting, ConditionalFormattingList()
    for item in formats:
        for rule in item.rules:
            ws.conditional_formatting.add(moved(item.sqref.ranges), rule)
    for validation in ws.data_validations.dataValidation:
        validation.sqref = MultiCellRange(moved(validation.sqref.ranges))
    if ws.auto_filter.ref:
        ws.auto_filter.ref = rows.stretched(CellRange(ws.auto_filter.ref)).coord
    if ws.print_area:
        areas = [a.rpartition("!")[2].replace("$", "") for a in ws.print_area.split(",")]
        ws.print_area = ",".join(rows.stretched(CellRange(a)).coord for a in areas)
    return origin


def _move_images(ws, rows):
    for image in ws._images:
        anchor = image.anchor
        start = getattr(anchor, "_from", None)
        if start is None:
            continue  # absolute position on the page
        # Anchors count from zero.
        down = rows.first(start.row + 1) - 1 - start.row
        if isinstance(anchor, TwoCellAnchor):
            end = anchor.to
            crosses = any(
                start.row < bottom and end.row + 1 >= top
                for top, bottom in ((rows.top, rows.bottom), (rows.recap, rows.recap)) if top
            )
            shape = anchor.pic.spPr.xfrm if anchor.pic else None
            if crosses and shape is not None and shape.ext is not None:
                # Pinned to its real size, or the new rows would stretch it.
                image.anchor = OneCellAnchor(_from=start, ext=shape.ext)
            else:
                end.row += down
        start.row += down


# --- Filling ---------------------------------------------------------------


def _as_text(name, value):
    if name in DURATIONS:
        hours, minutes = divmod(value or 0, 60)
        return f"{hours} h {minutes:02d}" if minutes else f"{hours} h"
    return value if isinstance(value, str) else value.strftime("%d/%m/%Y")


def _is_decimal(fmt):
    """A format such as 0.00 asks for hours, 7.50, rather than a duration, 07:30."""
    return "0.0" in fmt and not is_date_format(fmt)


def _fill(cell, values):
    names = _markers(cell.value)
    if not names:
        return
    text = str(cell.value)
    name = names[0]
    if MARKER.fullmatch(text.strip()):
        value = values[name]
        if name == "total_facture":
            # A plain number of hours: macOS Quick Look shows 28:00 as 4:00.
            fmt = cell.number_format
            cell.value = value // 60
            cell.number_format = '0" h"' if fmt == "General" or is_date_format(fmt) else fmt
        elif name in DURATIONS and _is_decimal(cell.number_format):
            cell.value = None if value is None else value / 60
        elif name in DURATIONS:
            cell.value = None if value is None else value / 1440
            # Only [h] shows hours beyond 24, but macOS Quick Look misreads it:
            # it is left out of the cells that can do without.
            if (value or 0) >= 1440:
                needed, fmt = r"\[h+\]", "[h]:mm"
            else:
                needed, fmt = "h.*m", "hh:mm"
            if not re.search(needed, cell.number_format, re.I):
                cell.number_format = fmt
        elif isinstance(value, str):
            _set_text(cell, value)
        else:
            fmt = cell.number_format
            cell.value = value
            cell.number_format = fmt if is_date_format(fmt) else "dd/mm/yyyy"
        return

    def replace(part):
        return MARKER.sub(
            lambda m: _as_text(m[1].lower(), values[m[1].lower()]), str(part)
        )

    if isinstance(cell.value, CellRichText):
        parts = [
            TextBlock(p.font, replace(p.text)) if isinstance(p, TextBlock) else replace(p)
            for p in cell.value
        ]
        rich = CellRichText(parts)
        if not _markers(rich):
            cell.value = rich
            return
        # A marker split between two formats: plain text is the only way.
    _set_text(cell, replace(text))


def _set_text(cell, text):
    cell.value = text
    cell.data_type = "s"  # a label starting with "=" is not a formula


def text_height(text, width, size):
    """Height in points of a wrapped text, for a column `width` in Excel units.

    ponytail: an estimate that suits capitals, as Excel alone knows its fonts.
    """
    room = max(1, width * 0.8 * 11 / size)
    rows = sum(max(1, math.ceil(len(line) / room)) for line in str(text).split("\n"))
    return rows * size * 1.35 + 4


def _fit_rows(ws, repeated):
    """A long label must not be cut by the height of the row it was copied from."""
    for (row, column), cell in ws._cells.items():
        height = ws.row_dimensions[row].ht if row in repeated else None
        if height and cell.data_type == "s" and cell.alignment.wrap_text:
            width = ws.column_dimensions[get_column_letter(column)].width
            size = cell.font.sz or 11
            if text_height(cell.value, width, size) > text_height("", width, size):
                height = max(height, text_height(cell.value, width, size))
                ws.row_dimensions[row].height = height


def as_bytes(book):
    # Without an author, openpyxl omits the field and macOS Quick Look then
    # refuses to preview the file. "openpyxl" is what it reads from a missing one.
    if book.properties.creator in (None, "", "openpyxl"):
        book.properties.creator = "OpenTKeeper"
    buffer = io.BytesIO()
    book.save(buffer)
    return _with_image_sizes(book, buffer)


def _with_image_sizes(book, buffer):
    """Excel places an image by its cells, but macOS Quick Look, so also Mail, by
    its frame alone. openpyxl leaves it out, and the logo would not be shown."""
    drawings = {ws._drawing.path.lstrip("/"): ws for ws in book.worksheets if ws._images}
    if not drawings:
        return buffer.getvalue()
    result = io.BytesIO()
    with zipfile.ZipFile(buffer) as source, zipfile.ZipFile(result, "w", zipfile.ZIP_DEFLATED) as target:
        for name in source.namelist():
            data = source.read(name)
            if name in drawings:
                data = _framed(data, drawings[name])
            target.writestr(name, data)
    return result.getvalue()


def _framed(data, ws):
    root = ElementTree.fromstring(data)
    for anchor in root:
        start, end, size = (anchor.find(f"{{{SHEET_DRAWING_NS}}}{n}") for n in ("from", "to", "ext"))
        shape = anchor.find(f".//{{{SHEET_DRAWING_NS}}}spPr")
        if start is None or shape is None or shape.find(f"{{{DRAWING_NS}}}xfrm") is not None:
            continue
        x, y = _position(ws, start)
        if size is not None:
            width, height = int(size.get("cx")), int(size.get("cy"))
        else:
            right, bottom = _position(ws, end)
            width, height = right - x, bottom - y
        frame = ElementTree.Element(f"{{{DRAWING_NS}}}xfrm")
        ElementTree.SubElement(frame, f"{{{DRAWING_NS}}}off", x=str(x), y=str(y))
        ElementTree.SubElement(frame, f"{{{DRAWING_NS}}}ext", cx=str(width), cy=str(height))
        shape.insert(0, frame)
    return ElementTree.tostring(root, encoding="utf-8", xml_declaration=True)


def _position(ws, marker):
    """Left and top of a corner, in the units of the drawings."""
    column, left, row, top = (int(marker.find(f"{{{SHEET_DRAWING_NS}}}{n}").text)
                              for n in ("col", "colOff", "row", "rowOff"))
    widths = (ws.column_dimensions[get_column_letter(c)].width for c in range(1, column + 1))
    heights = (ws.row_dimensions[r].height or 15 for r in range(1, row + 1))
    return (left + sum(pixels_to_EMU(int(w * 7 + 5)) for w in widths),
            top + sum(int(h * 12700) for h in heights))


def _load_template(root):
    data = _template_bytes(root)
    try:
        return load_workbook(io.BytesIO(data), rich_text=True)
    except (zipfile.BadZipFile, InvalidFileException, KeyError, ValueError, TypeError) as error:
        raise CoreError("template_invalid") from error


def check_template(root):
    """Raise what generate() would raise because of the template."""
    check_book(_load_template(root))


def check_book(book):
    _locate_table(book)


def generate(root, sheet, client, dossier, first, last, overwrite=False):
    """Write the time sheet of a period and return its path.

    An existing file may have been edited in Excel: it is only replaced with
    `overwrite`, once the user has agreed.
    """
    if sheet.missing_actions:
        raise CoreError("actions_without_tag", actions=", ".join(sheet.missing_actions))
    if not sheet.days:
        raise CoreError("timesheet_empty")
    path = sheet_path(root, client, dossier, first, last)
    if path.exists() and not overwrite:
        raise CoreError("timesheet_exists", path=str(path))
    book = _load_template(root)
    table = _locate_table(book)
    ws = table.sheet
    origin = _expand(ws, _Rows(table, sheet))
    common = {
        "client": client, "dossier": dossier,
        "periode_debut": first, "periode_fin": last,
        "total_reel": sheet.total, "total_facture": sheet.billed * 60,
    }
    for other in book.worksheets:
        for (row, _), cell in list(other._cells.items()):
            if isinstance(cell, MergedCell):
                continue
            _fill(cell, common | (origin.get(row, {}) if other is ws else {}))
    _fit_rows(ws, {row for row, values in origin.items() if values})
    path.parent.mkdir(parents=True, exist_ok=True)
    write_bytes(path, as_bytes(book))
    return path
