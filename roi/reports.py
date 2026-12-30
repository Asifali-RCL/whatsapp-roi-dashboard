"""Formatted Excel reports."""
from __future__ import annotations

import io

import pandas as pd
import xlsxwriter

from .engine import Analysis
from .phones import mask_mobile

NAVY, LINE = "#0F2147", "#E2E8F0"
MONEY = '[$₹-4009] #,##0.00;[Red]-[$₹-4009] #,##0.00'


class Workbook:
    """Text is always written as text, so a cell like '=HYPERLINK(...)' never becomes a formula."""

    def __init__(self) -> None:
        self.buffer = io.BytesIO()
        self.book = xlsxwriter.Workbook(self.buffer, {
            "in_memory": True, "strings_to_formulas": False, "strings_to_urls": False,
            "nan_inf_to_errors": False})
        f = self.book.add_format
        self.head = f({"bold": True, "font_color": "white", "bg_color": NAVY, "valign": "vcenter", "border": 0})
        self.title = f({"bold": True, "font_size": 16, "font_color": NAVY})
        self.sub = f({"font_color": "#475569"})
        self.label = f({"bottom": 1, "bottom_color": LINE})
        self.section = f({"bold": True, "font_color": NAVY, "bg_color": "#EFF4FF"})
        self.formats = {"money": f({"num_format": MONEY}), "int": f({"num_format": "#,##0"}),
                        "pct": f({"num_format": "0.00%"}), "date": f({"num_format": "dd mmm yyyy"}),
                        "text": f({})}

    def table(self, name: str, df: pd.DataFrame, kinds: dict[str, str] | None = None) -> "Workbook":
        kinds = kinds or {}
        ws = self.book.add_worksheet(name[:31])
        ws.hide_gridlines(2)
        ws.set_row(0, 22)
        for j, col in enumerate(df.columns):
            kind = kinds.get(col, "text")
            values = df[col].tolist()
            longest = max((len(str(v)) for v in values[:500]), default=0)
            ws.set_column(j, j, min(max(len(str(col)) + 4, longest + 2, 14 if kind != "text" else 10), 60))
            ws.write_string(0, j, str(col), self.head)
            fmt = self.formats[kind]
            for i, v in enumerate(values, start=1):
                if v is None or v != v or v == "":
                    continue
                if kind == "date":
                    ws.write_datetime(i, j, pd.Timestamp(v).to_pydatetime(), fmt)
                elif kind == "text":
                    ws.write_string(i, j, str(v))
                else:
                    ws.write_number(i, j, float(v), fmt)
        ws.freeze_panes(1, 0)
        if len(df):
            ws.autofilter(0, 0, len(df), max(len(df.columns) - 1, 0))
        else:
            ws.write_string(1, 0, "No records", self.sub)
        return self

    def summary(self, a: Analysis, campaign: dict) -> "Workbook":
        ws = self.book.add_worksheet("ROI Summary")
        ws.hide_gridlines(2)
        ws.set_column(0, 0, 44)
        ws.set_column(1, 1, 28)
        ws.write_string(0, 0, "WhatsApp Campaign ROI Report", self.title)
        ws.write_string(1, 0, "Classplus", self.sub)
        row = 3
        for title, lines in summary_sections(a, campaign):
            ws.write_string(row, 0, title, self.section)
            ws.write_blank(row, 1, None, self.section)
            row += 1
            for label, value, kind in lines:
                ws.write_string(row, 0, label, self.label)
                if value is None or kind == "text":
                    ws.write_string(row, 1, "N/A" if value is None else str(value))
                else:
                    ws.write_number(row, 1, value, self.formats[kind])
                row += 1
            row += 1
        return self

    def done(self) -> bytes:
        self.book.close()
        return self.buffer.getvalue()


def summary_sections(a: Analysis, c: dict) -> list[tuple[str, list[tuple]]]:
    share = lambda v: None if v is None else v / 100  # noqa: E731
    return [
        ("Campaign", [("Campaign name", c.get("name") or "—", "text"), ("Educator / tutor", c.get("tutor") or "—", "text"),
                      ("Campaign date", c.get("date") or "—", "text"),
                      ("Description", c.get("description") or "—", "text")]),
        ("Reach and conversion", [
            ("Total broadcast records", a.broadcast_records, "int"), ("Valid broadcast numbers", a.broadcast_valid, "int"),
            ("Unique students reached", a.broadcast_unique, "int"), ("Matched students", a.matched_students, "int"),
            ("Purchasing students", a.purchasing_students, "int"), ("Purchases counted", a.purchases, "int"),
            ("Conversion rate", share(a.conversion_rate), "pct")]),
        ("Revenue and ROI", [
            ("Gross revenue", a.gross_revenue, "money"),
            ("Messages billed", a.messages_billed, "int"), ("Broadcast cost", -a.campaign_cost, "money"),
            *[(f"Platform deduction: {k}", -v, "money") for k, v in a.deductions.items()],
            ("Total platform deductions", -a.total_deductions, "money"), ("Net revenue", a.net_revenue, "money"),
            ("ROI (net revenue ÷ broadcast cost)", share(a.roi), "pct"),
            ("Gross ROI (before platform deductions)", share(a.gross_roi), "pct")]),
        ("Data quality", [
            ("Duplicate broadcast numbers", a.broadcast_duplicates, "int"),
            ("Invalid broadcast numbers", sum(a.broadcast_invalid.values()), "int"),
            ("Sales records", a.sales_records, "int"), ("Invalid sales numbers", sum(a.sales_invalid.values()), "int"),
            *[(f"Matched transactions: {k}", v, "int") for k, v in a.status_counts.items()]]),
    ]


TXN_KINDS = {"Amount Paid": "money", "Date": "date"}


def transactions_view(t: pd.DataFrame, source: pd.DataFrame | None = None,
                      extra: list[str] | None = None, mask: bool = False) -> pd.DataFrame:
    """User-facing transaction columns, plus any extra source columns asked for."""
    out = pd.DataFrame({
        "Student Name": t["Student Name"],
        "Mobile Number": t["Mobile"].where(t["Mobile"] != "", t["Original Mobile"]),
        "Course Name": t["Course"], "Amount Paid": t["Amount"], "Date": t["Date"],
        "Matching Status": t["Match"], "ROI Treatment": t["Treatment"]})
    if not t["Date"].notna().any():
        out = out.drop(columns="Date")
    if mask:
        out["Mobile Number"] = [mask_mobile(m) for m in t["Mobile"]]
    for c in extra or []:
        if source is not None and c in source:
            out[c if c not in out else f"{c} (source)"] = source.loc[t.index, c]
    return out


def roi_summary(a: Analysis, campaign: dict) -> bytes:
    return Workbook().summary(a, campaign).table("Course-wise Revenue", course_table(a), COURSE_KINDS).done()


COURSE_KINDS = {"Purchases": "int", "Students": "int", "Revenue": "money", "Share of Revenue": "pct"}


def course_table(a: Analysis) -> pd.DataFrame:
    c = a.courses.rename(columns={"Course": "Course Name"})[["Course Name", "Purchases", "Students", "Revenue"]]
    return c.assign(**{"Share of Revenue": c["Revenue"] / a.gross_revenue if a.gross_revenue else 0.0})


def course_revenue(a: Analysis) -> bytes:
    return Workbook().table("Course-wise Revenue", course_table(a), COURSE_KINDS).done()


def matched_students(a: Analysis) -> bytes:
    m = a.matched
    paid = a.counted.groupby("Mobile")["Amount"].sum()
    buys = m[m["Treatment"] == "Counted"].groupby("Mobile").size()
    students = m.groupby("Mobile", sort=False).agg(**{"Student Name": ("Student Name", "first")}).reset_index()
    students["Purchases"] = students["Mobile"].map(buys).fillna(0)
    students["Total Paid"] = students["Mobile"].map(paid).fillna(0.0)
    students = students.rename(columns={"Mobile": "Mobile Number"}).sort_values("Total Paid", ascending=False)
    return (Workbook().table("Matched Students", students, {"Purchases": "int", "Total Paid": "money"})
            .table("Their Transactions", transactions_view(m), TXN_KINDS).done())


def unmatched_broadcast(a: Analysis) -> bytes:
    return (Workbook().table("Unmatched Numbers", a.unmatched_broadcast)
            .table("Invalid Numbers", a.invalid_broadcast).done())


def unmatched_sales(a: Analysis) -> bytes:
    u = a.unmatched_sales
    return Workbook().table("Unmatched Sales", transactions_view(u).assign(
        **{"Number Issue": u["Invalid Reason"]}), TXN_KINDS).done()


def complete_transactions(a: Analysis, source: pd.DataFrame, used: list[str]) -> bytes:
    extra = [c for c in source.columns if c not in used]
    return Workbook().table("All Transactions", transactions_view(a.transactions, source, extra), TXN_KINDS).done()


def view_to_excel(view: pd.DataFrame) -> bytes:
    return Workbook().table("Transactions", view, TXN_KINDS).done()
