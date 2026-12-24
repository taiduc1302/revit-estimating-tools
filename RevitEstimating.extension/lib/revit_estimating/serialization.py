# -*- coding: utf-8 -*-
"""Deterministic JSON and CSV serialization without third-party packages."""
from __future__ import absolute_import, print_function

import io
import json
import os
import re

from .utils import is_number, to_text, text_type, binary_type

NUMBER_TOLERANCE = 1e-11
_CSV_CELL = re.compile(u'("[^"]*(?:""[^"]*)*"|[^",\\n]*)([,\\n])')


def ensure_dir(path):
    if not os.path.isdir(path):
        os.makedirs(path)
    return path


def sanitize_filename(value, default="Model"):
    value = to_text(value).strip() or default
    value = re.sub(r"[<>:\\/?*\"|]+", "_", value)
    value = re.sub(r"\s+", "_", value).strip("._")
    return value or default


def canonical_json(data, pretty=True):
    text = json.dumps(data, ensure_ascii=False, sort_keys=True, allow_nan=False, indent=2 if pretty else None, separators=None if pretty else (",", ":"))
    return to_text(text) + u"\n"


def write_text(path, content):
    # Bytes, so that a text value keeps its own line breaks. Not io.open: on IronPython 2.7.12 it writes
    # the whole text twice when the garbage collector finalizes the stream while it is being closed.
    with open(path, "wb") as stream:
        stream.write(to_text(content).encode("utf-8"))


def write_json(path, data, pretty=True):
    write_text(path, canonical_json(data, pretty=pretty))


def read_text(path):
    with io.open(path, "r", encoding="utf-8-sig", newline="") as stream:
        return stream.read()


def without_windows_line_ends(text):
    """Undo text mode on Windows, with which earlier versions wrote: it put a CR before every LF, inside values too.

    One LF without a CR shows that the file was written without it; the text is then returned unchanged.
    """
    return text.replace(u"\r\n", u"\n") if text.count(u"\n") == text.count(u"\r\n") else text


def _reject_non_finite_json(value):
    raise ValueError("Non-finite JSON number is not allowed: %s" % value)


def read_json(path):
    return json.loads(read_text(path), parse_constant=_reject_non_finite_json)


def _spreadsheet_safe_text(text):
    """Prevent formula-like text values from being executed by spreadsheet applications."""
    candidate = text.lstrip(u" \t\r")
    if candidate[:1] in (u"=", u"+", u"-", u"@"):
        return u"'" + text
    return text


def _csv_cell(value):
    is_text_value = isinstance(value, (text_type, binary_type))
    if isinstance(value, (dict, list, tuple)):
        value = json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(",", ":"))
        is_text_value = False
    text = to_text(value)
    if is_text_value:
        text = _spreadsheet_safe_text(text)
    if any(ch in text for ch in [u",", u"\"", u"\n", u"\r"]):
        return u'"' + text.replace(u'"', u'""') + u'"'
    return text


def csv_text(rows, columns):
    lines = [u",".join([_csv_cell(column) for column in columns])]
    for row in rows:
        lines.append(u",".join([_csv_cell(row.get(column)) for column in columns]))
    return u"\n".join(lines) + u"\n"


def same_values(left, right):
    """Equal, apart from the last digits of a floating-point number.

    IronPython 2.7 and CPython write and read the same number differently: 0.92903000000000002
    against 0.92903, twelve digits in a CSV total, now and then another last binary digit.
    """
    if isinstance(left, dict) and isinstance(right, dict):
        return set(left) == set(right) and all(same_values(left[key], right[key]) for key in left)
    if isinstance(left, (list, tuple)) and isinstance(right, (list, tuple)):
        return len(left) == len(right) and all(same_values(a, b) for a, b in zip(left, right))
    if isinstance(left, float) or isinstance(right, float):
        if all(is_number(value) and not isinstance(value, (text_type, binary_type)) for value in (left, right)):
            return abs(left - right) <= NUMBER_TOLERANCE * max(1.0, abs(left), abs(right))
    return left == right


def _cell_matches(cell, value):
    if cell == _csv_cell(value):
        return True
    if not isinstance(value, (float, dict, list, tuple)):
        return False
    if cell.startswith(u'"'):
        cell = cell[1:-1].replace(u'""', u'"')
    try:
        return same_values(json.loads(cell, parse_constant=_reject_non_finite_json), value)
    except ValueError:
        return False


def csv_matches(text, rows, columns):
    """True when the text holds exactly these rows; only numbers may be written in another way."""
    header = csv_text([], columns)
    if not text.startswith(header):
        return False
    position = len(header)
    for row in rows:
        for index, column in enumerate(columns):
            match = _CSV_CELL.match(text, position)
            end = u"\n" if index == len(columns) - 1 else u","
            if match is None or match.group(2) != end or not _cell_matches(match.group(1), row.get(column)):
                return False
            position = match.end()
    return position == len(text)


def write_csv(path, rows, columns):
    write_text(path, csv_text(rows, columns))
