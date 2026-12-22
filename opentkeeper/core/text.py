"""Labels (client, project, action, tag) and errors shared by the core."""

import unicodedata


class CoreError(Exception):
    """A refused operation. The interface translates `code`, using `params`."""

    def __init__(self, code, **params):
        super().__init__(f"{code} {params}" if params else code)
        self.code = code
        self.params = params


def normalize(value):
    """Upper case, trimmed, composed accents, so that equal labels compare equal."""
    return unicodedata.normalize("NFC", value).strip().upper()


def clean_label(value, field):
    """Validate a label typed by the user and return its stored form."""
    label = normalize(value)
    if not label:
        raise CoreError("label_empty", field=field)
    if ";" in label:
        raise CoreError("label_semicolon", field=field)
    # Line breaks would split the CSV line; Zl/Zp are the Unicode ones.
    if any(unicodedata.category(c) in ("Cc", "Zl", "Zp") for c in label):
        raise CoreError("label_control_character", field=field)
    return label
