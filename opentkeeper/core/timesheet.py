"""Excel time sheets, filled from the user's own template.

The template holds a day block, from the row of {{jour}} to the row of
{{total_jour}}. It is repeated for each worked day and, inside it, the row of
{{tag}} is repeated for each tag of that day. Whatever lies below moves down.
"""

import io
import re
import zipfile
from copy import copy
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.cell import Cell, MergedCell
from openpyxl.cell.rich_text import CellRichText, TextBlock
from openpyxl.drawing.spreadsheet_drawing import OneCellAnchor, TwoCellAnchor
from openpyxl.formatting.formatting import ConditionalFormattingList
from openpyxl.formula import Tokenizer
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.styles.numbers import is_date_format
from openpyxl.utils import range_boundaries
from openpyxl.utils.exceptions import InvalidFileException
from openpyxl.worksheet.cell_range import CellRange, MultiCellRange
from openpyxl.worksheet.dimensions import RowDimension

from .files import read_bytes, write_bytes
from .text import CoreError

TEMPLATE_NAME = "modele-timesheet.xlsx"
MARKER = re.compile(r"\{\{\s*(\w+)\s*\}\}")
DAY_MARKERS = {"jour", "total_jour"}
TAG_MARKERS = {"tag", "duree"}
TOTAL_MARKERS = {"total_reel", "total_facture"}
MARKERS = (
    DAY_MARKERS | TAG_MARKERS | TOTAL_MARKERS
    | {"client", "dossier", "periode_debut", "periode_fin"}
)
DURATIONS = {"duree", "total_jour"} | TOTAL_MARKERS
MAX_ROW = 1048576


# --- Output path -----------------------------------------------------------


def _folder_name(label):
    name = re.sub(r"[/:]", "-", label)
    return "-" + name[1:] if name.startswith(".") else name


def sheet_path(root, client, dossier, first, last):
    """A period over two years is filed under the year of its end."""
    folder = Path(root) / str(last.year) / _folder_name(client) / _folder_name(dossier)
    return folder / f"{first.isoformat()}_{last.isoformat()}.xlsx"


# --- Default template ------------------------------------------------------


def create_default_template(root, labels):
    """Write a plain template if there is none. Return True if it was created.

    `labels` holds the translated "template.*" strings.
    """
    path = Path(root) / TEMPLATE_NAME
    if path.exists():
        return False
    book = Workbook()
    ws = book.active
    ws.title = labels["template.title"]
    text, muted = "18181B", "6B665F"
    line = Side(style="thin", color="E6E0D7")
    tint = PatternFill("solid", fgColor="F7F4EF")

    def put(ref, value, size=11, bold=False, color=text, fmt="General"):
        cell = ws[ref]
        cell.value = value
        cell.font = Font(name="Arial", size=size, bold=bold, color=color)
        cell.number_format = fmt

    put("A1", labels["template.title"], 10, True, muted)
    put("A2", "{{client}}", 18, True)
    put("A3", "{{dossier}}", 13)
    put("A4", labels["template.period"], 10, color=muted)
    put("A6", "{{jour}}", bold=True, fmt="dd/mm/yyyy")
    put("A7", "{{tag}}")
    put("B7", "{{duree}}", fmt="hh:mm")
    put("C8", "{{total_jour}}", bold=True, fmt="hh:mm")
    put("A10", labels["template.total"], bold=True)
    put("C10", "{{total_reel}}", bold=True, fmt="hh:mm")
    put("A11", labels["template.billed"], 13, True)
    # A plain number of hours, shown as 05:00 like the other rows.
    put("C11", "{{total_facture}}", 13, True, fmt='00":00"')
    for row, height in {5: 12, 6: 24, 7: 19, 8: 21, 9: 12, 10: 24, 11: 30}.items():
        ws.row_dimensions[row].height = height
        for column in "ABC":
            cell = ws[f"{column}{row}"]
            cell.alignment = Alignment(
                horizontal="left" if column == "A" else "right",
                vertical="center",
                indent=2 if cell.value == "{{tag}}" else 0,
                wrap_text=column == "A",
            )
            if row in (6, 10):
                cell.fill = tint
            if row in (8, 10, 11):
                cell.border = Border(bottom=line)
    ws.row_dimensions[2].height = 28
    for column, width in zip("ABC", (38, 14, 16)):
        ws.column_dimensions[column].width = width
    ws.sheet_view.showGridLines = False
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    _save(book, path)
    return True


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


def _locate_table(book):
    """Validate the markers. Return (sheet, first row, tag row, last row) of the day block."""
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
    for cell in places.get("total_jour", []):
        # On the row of the tag, it would be repeated under every tag.
        check(cell, "total_jour", cell.parent is ws and cell.row >= day.row
              and cell.row != tag_row)
    first = day.row
    last = max(tag_row, *(c.row for c in places.get("total_jour", [])), 0)
    for name in TOTAL_MARKERS:
        for cell in places.get(name, []):
            check(cell, name, cell.parent is not ws or not first <= cell.row <= last)
    for area in ws.merged_cells.ranges:
        for name in DAY_MARKERS | TAG_MARKERS:
            for cell in places.get(name, []):
                if cell.coordinate in area:
                    check(cell, name, first <= area.min_row and area.max_row <= last
                          and (name in DAY_MARKERS or area.min_row == area.max_row))
    if ws.tables:
        raise CoreError("template_excel_table", name=next(iter(ws.tables)))
    _check_formulas(book, ws, first)
    return ws, first, tag_row, last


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
    """Where the rows of the template go once the day block is repeated."""

    def __init__(self, first, tag_row, last, days):
        self.top, self.bottom, self.tag_row = first, last, tag_row
        self.days = []  # for each day, {template row: [(new row, tag), ...]}
        new = first
        for day, cells in days.items():
            block = {}
            for row in range(first, last + 1):
                block[row] = []
                for tag in cells if row == tag_row else (None,):
                    block[row].append((new, tag))
                    new += 1
            self.days.append((day, block))
        self.extra = new - 1 - last

    def copies(self, row):
        """(new row, day, tag) for each copy of a template row."""
        if not self.top <= row <= self.bottom:
            return [(self.first(row), None, None)]
        return [(new, day, tag) for day, block in self.days for new, tag in block[row]]

    def first(self, row):
        if row > self.bottom:
            return min(row + self.extra, MAX_ROW)
        return row if row < self.top else self.days[0][1][row][0][0]

    def last(self, row):
        return self.days[-1][1][row][-1][0] if self.top <= row <= self.bottom else self.first(row)

    def stretched(self, area):
        return _on_rows(area, self.first(area.min_row), self.last(area.max_row))

    def placed(self, area):
        """The copies of an area of the template: one a day if it lies in the block."""
        if area.min_row < self.top or area.max_row > self.bottom:
            return [self.stretched(area)]
        if area.min_row == area.max_row:
            return [_on_rows(area, new, new) for new, _, _ in self.copies(area.min_row)]
        return [_on_rows(area, block[area.min_row][0][0], block[area.max_row][-1][0])
                for _, block in self.days]


def _on_rows(area, first, last):
    return CellRange(min_row=first, max_row=last, min_col=area.min_col, max_col=area.max_col)


def _expand(ws, rows):
    """Repeat the day block. Return {new row: (day, tag)}."""
    merged = [CellRange(r.coord) for r in ws.merged_cells.ranges]
    source = sorted(ws._cells.items())
    # openpyxl's insert_rows() leaves styles, merges and sizes behind, so the
    # grid is rebuilt instead.
    ws.merged_cells = MultiCellRange()
    ws._cells = {}
    ws._hyperlinks = []
    origin = {}
    for (row, column), old in source:
        for new_row, day, tag in rows.copies(row):
            origin[new_row] = day, tag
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
        for new, _, _ in rows.copies(index):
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
            crosses = start.row < rows.bottom and end.row + 1 >= rows.top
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


def _save(book, path):
    # Without an author, openpyxl omits the field and macOS Quick Look then
    # refuses to preview the file. "openpyxl" is what it reads from a missing one.
    if book.properties.creator in (None, "", "openpyxl"):
        book.properties.creator = "OpenTKeeper"
    buffer = io.BytesIO()
    book.save(buffer)
    path.parent.mkdir(parents=True, exist_ok=True)
    write_bytes(path, buffer.getvalue())


def _load_template(root):
    data = _template_bytes(root)
    try:
        return load_workbook(io.BytesIO(data), rich_text=True)
    except (zipfile.BadZipFile, InvalidFileException, KeyError, ValueError, TypeError) as error:
        raise CoreError("template_invalid") from error


def check_template(root):
    """Raise what generate() would raise because of the template."""
    _locate_table(_load_template(root))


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
    ws, *block = _locate_table(book)
    origin = _expand(ws, _Rows(*block, sheet.days))
    common = {
        "client": client, "dossier": dossier,
        "periode_debut": first, "periode_fin": last,
        "total_reel": sheet.total, "total_facture": sheet.billed * 60,
    }
    for other in book.worksheets:
        for (row, _), cell in list(other._cells.items()):
            if isinstance(cell, MergedCell):
                continue
            day, tag = origin.get(row, (None, None)) if other is ws else (None, None)
            values = common
            if day:
                values = common | {
                    "jour": day, "total_jour": sheet.day_total(day),
                    "tag": tag, "duree": sheet.days[day].get(tag),
                }
            _fill(cell, values)
    _save(book, path)
    return path
