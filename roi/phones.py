"""Indian mobile number normalisation.

A number is only returned when it is certainly a 10-digit Indian mobile. Anything else
comes back with a reason, so it is reported to the user instead of silently mismatching.
"""
from __future__ import annotations

import re
import unicodedata
from decimal import Decimal, InvalidOperation

import pandas as pd

BLANK = "Blank"
PRECISION_LOST = "Digits lost (scientific notation)"
WRONG_LENGTH = "Wrong number of digits"
NOT_INDIAN_MOBILE = "Not an Indian mobile number"

_MOBILE = re.compile(r"[6-9][0-9]{9}")
_SCIENTIFIC = re.compile(r"[+]?[0-9]+(?:\.[0-9]+)?[eE][+]?[0-9]{1,2}")
_DECIMAL_TAIL = re.compile(r"^([+]?[0-9]+)\.0*$")
_BLANKS = {"", "nan", "none", "null", "na", "n/a", "-", "nat", "<na>"}


def _expand_scientific(text: str) -> str | None:
    """'9.19876543210E+11' -> '919876543210'; None when digits were rounded away."""
    try:
        value = Decimal(text)
    except InvalidOperation:
        return None
    if value != value.to_integral_value():
        return None
    mantissa = re.split("[eE]", text)[0]
    written = len(re.sub(r"[^0-9]", "", mantissa))
    whole = str(int(value))
    # Excel's "9.19877E+11" keeps 6 of 12 digits: the zeros it expands to are not real.
    # One missing digit is allowed, because full-precision writers drop one trailing zero.
    return whole if len(whole) - written <= 1 else None


def normalise_mobile(value: object) -> tuple[str, str]:
    """Return (ten_digit_number, "") or ("", reason)."""
    if value is None or (isinstance(value, float) and value != value):
        return "", BLANK
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    text = unicodedata.normalize("NFKC", str(value)).strip().strip("'\"").strip()
    if text.lower() in _BLANKS:
        return "", BLANK

    compact = text.replace(" ", "")
    if _SCIENTIFIC.fullmatch(compact):
        expanded = _expand_scientific(compact)
        if expanded is None:
            return "", PRECISION_LOST
        text = expanded
    else:
        tail = _DECIMAL_TAIL.match(compact)
        if tail:
            text = tail.group(1)

    # A cell may hold two numbers ("98xxxxxxxx / 97xxxxxxxx"): use the first valid one.
    parts = [p for p in re.split(r"[/,;|\n]+", text) if p.strip()]
    reason = WRONG_LENGTH
    for part in parts or [text]:
        number, reason = _normalise_digits(part)
        if number:
            return number, ""
    return "", reason


def _normalise_digits(text: str) -> tuple[str, str]:
    digits = "".join(str(unicodedata.digit(c)) for c in text if c.isdigit())
    international = "+" in text or digits.startswith("00")
    digits = digits.lstrip("0")
    if len(digits) >= 12 and digits.startswith("91"):
        digits = digits[2:].lstrip("0")
    elif international:
        return "", NOT_INDIAN_MOBILE
    if len(digits) != 10:
        return "", WRONG_LENGTH
    if not _MOBILE.fullmatch(digits):
        return "", NOT_INDIAN_MOBILE
    return digits, ""


def normalise_series(series: pd.Series) -> pd.DataFrame:
    """Normalise a column. Works on distinct values only, so large lists stay fast."""
    results = {v: normalise_mobile(v) for v in series.unique()}
    pairs = [results[v] for v in series]
    return pd.DataFrame(pairs, columns=["mobile", "reason"], index=series.index, dtype=object)


def mask_mobile(number: str) -> str:
    return f"{number[:2]}••••••{number[-2:]}" if len(number) == 10 else ("—" if not number else "••••")
