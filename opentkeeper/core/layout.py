"""The template made from the choices of the "Customize" screen.

The choices live in timesheet.json and the logo beside it, so that every Mac
shares them. The template stays an ordinary workbook, open to changes in Excel:
the fingerprint of the one written here tells whether it was changed since.
"""

import hashlib
import io
import re
from pathlib import Path

from openpyxl import Workbook
from openpyxl.cell.rich_text import CellRichText, TextBlock
from openpyxl.cell.text import InlineFont
from openpyxl.drawing.image import Image
from openpyxl.drawing.spreadsheet_drawing import AnchorMarker, OneCellAnchor
from openpyxl.drawing.xdr import XDRPositiveSize2D
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils.units import pixels_to_EMU
from PIL import Image as Picture
from PIL import ImageOps

from .files import read_bytes, write_bytes
from .registry import _JsonFile
from .text import CoreError
from .timesheet import TEMPLATE_NAME, _set_text, as_bytes, check_book, text_height

LOGO_NAME = "logo-timesheet.png"
FONTS = ("Arial", "Calibri", "Georgia", "Verdana")
TEXTS = {"coords": 600, "title": 80, "total_label": 40, "billed_label": 40, "footer": 600}
FLAGS = {
    "logo": False, "signature": False, "actions": False, "day_total": True, "recap": False,
    "total": True, "billed": True, "long_dates": False, "decimal": False,
}
WIDTHS = {"A": 44, "B": 14, "C": 16}
LOGO_BOX = 210, 72  # pixels, over the columns B and C
TEXT, MUTED, TINT, LINE = "18181B", "6B665F", "F7F4EF", "CFC8BD"


def defaults(labels):
    """`labels` holds the translated "template.*" strings."""
    return FLAGS | {
        "coords": "", "footer": "", "accent": "#18181b", "font": FONTS[0],
        "title": labels["template.title"],
        "total_label": labels["template.total"], "billed_label": labels["template.billed"],
    }


def _is_valid(name, value):
    if name in FLAGS:
        return isinstance(value, bool)
    if name in TEXTS:
        return (isinstance(value, str) and len(value) <= TEXTS[name]
                and not re.search(r"[\x00-\x09\x0b-\x1f]", value))
    if name == "accent":
        return isinstance(value, str) and bool(re.fullmatch(r"#[0-9a-fA-F]{6}", value))
    return name != "font" or value in FONTS  # unknown names are kept as they are


def _fingerprint(data):
    return hashlib.sha256(data).hexdigest()


class Layout(_JsonFile):
    name = "timesheet.json"
    empty = {"format": 1, "template_sha256": None, "options": {}}

    @staticmethod
    def _valid(data):
        return all(_is_valid(k, v) for k, v in data["options"].items())

    @property
    def template(self):
        return self.path.with_name(TEMPLATE_NAME)

    def options(self, labels):
        return defaults(labels) | self._load()["options"]

    def logo(self):
        return read_bytes(self.path.with_name(LOGO_NAME))

    def is_foreign(self):
        """There is a template, and it is not the one written here."""
        data = read_bytes(self.template)
        return data is not None and _fingerprint(data) != self._load().get("template_sha256")

    def create(self, labels):
        """Write the template if there is none. Return True if it was created."""
        if self.template.exists():
            return False
        self.save({}, None, labels, None)
        return True

    def save(self, options, logo, labels, today, replace=False):
        """Write the template and the choices. `logo` is a new image, or None.

        A template changed in Excel is only replaced with `replace`, once the
        user has agreed, and a copy is kept. Return the name of that copy.
        """
        with self._lock:
            data = self._load()
            chosen = defaults(labels) | data["options"] | options
            if not all(_is_valid(k, v) for k, v in options.items()):
                raise CoreError("template_option_invalid")
            image = None
            if chosen["logo"]:
                image = _as_png(logo) if logo else self.logo()
                if image is None:
                    raise CoreError("logo_missing", file=LOGO_NAME)
            book = _build(chosen, image, labels)
            check_book(book)  # a text may hold a marker, on purpose or not
            made = as_bytes(book)
            kept = None
            if self.is_foreign():
                kept = self._copy_path(today)
                if not replace:
                    raise CoreError("template_foreign", file=kept.name)
                write_bytes(kept, read_bytes(self.template))
            if image and logo:
                write_bytes(self.path.with_name(LOGO_NAME), image)
            # The fingerprint comes last: if it is missing, the user is only asked again.
            write_bytes(self.template, made)
            data["options"], data["template_sha256"] = chosen, _fingerprint(made)
            self._save(data)
            return kept and kept.name

    def _copy_path(self, today):
        stem = f"{Path(TEMPLATE_NAME).stem}-{today.isoformat()}"
        path, number = self.template.with_name(f"{stem}.xlsx"), 2
        while path.exists():
            path, number = self.template.with_name(f"{stem}-{number}.xlsx"), number + 1
        return path


def _as_png(data):
    """Whatever the user picked, as a reasonable PNG."""
    try:
        with Picture.open(io.BytesIO(data), formats=("PNG", "JPEG")) as picture:
            picture = ImageOps.exif_transpose(picture).convert("RGBA")
            picture.thumbnail((1200, 600))
            buffer = io.BytesIO()
            picture.save(buffer, "PNG")
    except (OSError, ValueError, SyntaxError, Picture.DecompressionBombError) as error:
        raise CoreError("logo_invalid") from error
    return buffer.getvalue()


def _build(options, logo, labels):
    """The workbook, row after row. Its markers are filled by timesheet.py."""
    book = Workbook()
    ws = book.active
    ws.title = labels["template.title"]
    for column, width in WIDTHS.items():
        ws.column_dimensions[column].width = width
    font, accent = options["font"], options["accent"][1:].upper()
    red, green, blue = (int(accent[i:i + 2], 16) for i in (0, 2, 4))
    on_accent = TEXT if (red * 299 + green * 587 + blue * 114) / 1000 > 150 else "FFFFFF"
    decimal = '0.00" h"'
    duration = decimal if options["decimal"] else "hh:mm"
    day = labels["template.long_date"] if options["long_dates"] else "dd/mm/yyyy"
    row = 0

    def add(height, texts=(None, None, None), size=11, bold=False, color=TEXT, fill=None,
            above=None, below=None, indent=0, wrap=False, fmts=("General", duration, duration)):
        nonlocal row
        row += 1
        ws.row_dimensions[row].height = height
        for column, text, fmt in zip("ABC", texts, fmts):
            cell = ws[f"{column}{row}"]
            if text:
                _set_text(cell, text)
            cell.font = Font(name=font, size=size, bold=bold, color=color)
            cell.number_format = fmt
            cell.alignment = Alignment(
                horizontal="left" if column == "A" else "right", vertical="center",
                indent=indent if column == "A" else 0, wrap_text=wrap and column == "A",
            )
            if fill:
                cell.fill = PatternFill("solid", fgColor=fill)
            cell.border = Border(top=above, bottom=below)

    thin, thick = Side(style="thin", color=LINE), Side(style="medium", color=accent)
    if options["coords"].strip() or logo:
        coords = options["coords"].strip()
        height = text_height(coords, WIDTHS["A"], 10)
        if logo:
            height = max(height, _place_logo(ws, logo) * 0.75 + 4)  # pixels to points
        add(height, (coords, None, None), 10, color=MUTED, wrap=True)
        ws["A1"].alignment = Alignment(vertical="top", wrap_text=True)
        add(14)
    add(18, (options["title"].strip(), None, None), 10, True, MUTED)
    add(28, ("{{client}}", None, None), 18, True)
    add(20, ("{{dossier}}", None, None), 13)
    add(22, (labels["template.period"], None, None), 10, color=MUTED, below=thick)
    add(10)
    add(18, tuple(labels[f"template.{k}"] for k in ("work", "duration", "sum")), 9, True, MUTED)
    add(24, ("{{jour}}", None, None), bold=True, fill=TINT, fmts=(day, "General", "General"))
    add(19, ("{{tag}}", "{{duree}}", None), bold=options["actions"], indent=2, wrap=True)
    if options["actions"]:
        add(16, ("{{action}}", "{{duree_action}}", None), 10, color=MUTED, indent=4, wrap=True)
    if options["day_total"]:
        add(21, (None, None, "{{total_jour}}"), bold=True)
    add(12)
    if options["recap"]:
        add(24, (labels["template.recap"], None, None), bold=True, fill=TINT)
        add(19, ("{{recap_tag}}", None, "{{recap_duree}}"), indent=2, wrap=True)
        add(12)
    if options["total"]:
        add(24, (options["total_label"].strip(), None, "{{total_reel}}"), bold=True, above=thin)
    if options["billed"]:
        # A plain number of hours, shown as 05:00 like the other rows.
        billed = decimal if options["decimal"] else '00":00"'
        add(30, (options["billed_label"].strip(), None, "{{total_facture}}"), 13, True,
            on_accent, accent, fmts=("General", "General", billed))
    footer = options["footer"].strip()
    if footer:
        add(12)
        add(text_height(footer, sum(WIDTHS.values()), 10), (footer, None, None), 10, color=MUTED,
            wrap=True)
        ws.merge_cells(f"A{row}:C{row}")
    if options["signature"]:
        add(16)
        add(72)
        box, edge = ws[f"A{row}"], Side(style="thin", color=LINE)
        box.value = CellRichText(
            TextBlock(InlineFont(rFont=font, sz=10, b=True), labels["template.approval"] + "\n"),
            TextBlock(InlineFont(rFont=font, sz=10), labels["template.signature"]),
        )
        box.border = Border(left=edge, right=edge, top=edge, bottom=edge)
        box.alignment = Alignment(vertical="top", wrap_text=True)
    ws.sheet_view.showGridLines = False
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    return book


def _place_logo(ws, data):
    """Against the right edge of the first row. Return its height in pixels."""
    image = Image(io.BytesIO(data))
    scale = min(LOGO_BOX[0] / image.width, LOGO_BOX[1] / image.height, 1)
    width, height = max(1, round(image.width * scale)), max(1, round(image.height * scale))
    room = {c: int(WIDTHS[c] * 7 + 5) for c in "BC"}
    column, left = 2, room["C"] - width
    if left < 0:  # Excel ignores an offset larger than the column
        column, left = 1, left + room["B"]
    image.anchor = OneCellAnchor(
        _from=AnchorMarker(col=column, colOff=pixels_to_EMU(left), row=0, rowOff=0),
        ext=XDRPositiveSize2D(pixels_to_EMU(width), pixels_to_EMU(height)),
    )
    ws.add_image(image)
    return height
