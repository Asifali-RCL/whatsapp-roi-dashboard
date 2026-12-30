"""Number formatting shared by the UI, the email and the reports."""
from __future__ import annotations


def group_indian(n: int) -> str:
    digits = str(abs(n))
    head, tail = digits[:-3], digits[-3:]
    parts = []
    while head:
        parts.insert(0, head[-2:])
        head = head[:-2]
    return ("−" if n < 0 else "") + ",".join(parts + [tail])


def inr(value: float, decimals: int = 0) -> str:
    """₹12,34,567 with Indian digit grouping."""
    scaled = round(abs(value) * 10**decimals)
    whole, frac = divmod(scaled, 10**decimals)
    sign = "−" if value < 0 and scaled else ""
    return f"{sign}₹{group_indian(int(whole))}" + (f".{int(frac):0{decimals}d}" if decimals else "")


def pct(value: float | None, decimals: int = 2) -> str:
    if value is None:
        return "N/A"
    text = f"{abs(value):,.{decimals}f}%"
    return ("−" if value < 0 and round(value, decimals) else "") + text
