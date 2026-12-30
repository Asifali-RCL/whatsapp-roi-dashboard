"""Safe reading of CSV / XLSX uploads and column detection."""
from __future__ import annotations

import csv
import datetime as dt
import io
import re
import zipfile
from dataclasses import dataclass, field

import pandas as pd

from .phones import normalise_mobile, normalise_series

MAX_UPLOAD_MB = 50
MAX_UNZIPPED_MB = 800


class UploadError(Exception):
    """A problem the user can fix. The message is shown as is and never contains row data."""


@dataclass
class Table:
    name: str
    size: int
    df: pd.DataFrame
    notes: list[str] = field(default_factory=list)


ALIASES: dict[str, list[str]] = {
    "mobile": ["mobile", "mobilenumber", "mobileno", "phone", "phonenumber", "phoneno", "contact",
               "contactnumber", "contactno", "studentmobile", "studentnumber", "studentphone",
               "whatsapp", "whatsappnumber", "whatsappno", "registeredmobile", "customermobile",
               "customerphone", "userphone", "usermobile", "number", "cell", "msisdn", "recipient"],
    "name": ["name", "studentname", "fullname", "customername", "username", "learnername", "buyername"],
    "course": ["coursename", "course", "coursetitle", "batchname", "batch", "productname", "product",
               "packagename", "itemname"],
    "amount": ["amountpaid", "paidamount", "amount", "amountreceived", "totalamount", "totalpaid",
               "transactionamount", "saleamount", "feespaid", "fees", "fee", "revenue", "price"],
    "date": ["transdate", "transactiondate", "purchasedate", "paymentdate", "orderdate", "buydate",
             "transactiontime", "date"],
    "payment_id": ["paymentid", "orderid", "receiptid"],
    "transaction_id": ["transactionid", "txnid", "transid", "transactionnumber"],
    "status": ["paymentstatus", "transactionstatus", "orderstatus", "refundstatus", "txnstatus", "status",
               "isrefunded", "refunded"],
    "backend": ["backendtrans", "backendtransaction", "isbackend"],
}
_NOT_A_PHONE = re.compile(r"(id|amount|price|fee|gst|utr|invoice|url|date|share|ihc|tutornumber)$")


def key(name: object) -> str:
    return re.sub(r"[^a-z0-9]", "", str(name).lower())


# ── Reading ──────────────────────────────────────────────────────────────────
def read_table(name: str, data: bytes) -> Table:
    size = len(data)
    if not name.lower().endswith((".csv", ".xlsx")):
        raise UploadError("This file type is not supported. Please upload a .csv or .xlsx file.")
    if not data.strip():
        raise UploadError("This file is empty. Please export it again and re-upload.")
    if size > MAX_UPLOAD_MB * 1024 * 1024:
        raise UploadError(f"This file is larger than {MAX_UPLOAD_MB} MB. Remove unused columns or split it.")
    if data[:4] == b"\xd0\xcf\x11\xe0":
        raise UploadError("This is an old .xls or password-protected Excel file. "
                          "Open it in Excel, remove any password and save it as .xlsx.")
    try:
        rows, notes = _read_xlsx(data) if data[:2] == b"PK" else _read_csv(data)
    except UploadError:
        raise
    except Exception:  # corrupted files raise many different errors; never leak contents
        raise UploadError("This file could not be read. It may be damaged. "
                          "Open it in Excel, save a fresh copy and upload again.") from None
    df, more = _to_frame(rows)
    return Table(name, size, df, notes + more)


def _cell(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "Yes" if value else "No"
    if isinstance(value, float):
        if value != value:
            return ""
        return str(int(value)) if value.is_integer() and abs(value) < 1e18 else repr(value)
    if isinstance(value, dt.datetime):
        return value.strftime("%Y-%m-%d" if value.time() == dt.time() else "%Y-%m-%d %H:%M:%S")
    return str(value).strip()


def _read_xlsx(data: bytes) -> tuple[list[list[str]], list[str]]:
    from openpyxl import load_workbook

    with zipfile.ZipFile(io.BytesIO(data)) as z:
        if sum(i.file_size for i in z.infolist()) > MAX_UNZIPPED_MB * 1024 * 1024:
            raise UploadError("This workbook is too large to open safely. Save the data as CSV instead.")
    book = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    try:
        sheets = []
        for ws in book.worksheets:
            ws.reset_dimensions()
            rows = [[_cell(c) for c in r] for r in ws.iter_rows(values_only=True)]
            rows = [r for r in rows if any(r)]
            if rows:
                sheets.append((ws.title, rows))
    finally:
        book.close()
    if not sheets:
        raise UploadError("This workbook has no data. Please check the sheet and re-upload.")
    chosen = max(sheets, key=lambda s: (_header_score(s[1][:10]) > 0, len(s[1])))
    notes = [f"Workbook has {len(sheets)} sheets with data. Using “{chosen[0]}”."] if len(sheets) > 1 else []
    return chosen[1], notes


def _read_csv(data: bytes) -> tuple[list[list[str]], list[str]]:
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        text = data.decode("utf-16")
    else:
        if b"\x00" in data[:4096]:
            raise UploadError("This is not a valid CSV or Excel file. Please export it again.")
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = data.decode("cp1252", errors="replace")
    head = "\n".join(text.splitlines()[:5])
    delimiter = max(",\t;|", key=head.count)
    rows = [[c.strip() for c in r] for r in csv.reader(io.StringIO(text, newline=""), delimiter=delimiter)]
    return [r for r in rows if any(r)], []


def _header_score(rows: list[list[str]]) -> int:
    known = {a for aliases in ALIASES.values() for a in aliases}
    return max((sum(key(c) in known for c in r) for r in rows), default=0)


def _to_frame(rows: list[list[str]]) -> tuple[pd.DataFrame, list[str]]:
    if not rows:
        raise UploadError("This file has no data rows.")
    notes: list[str] = []
    width = max(len(r) for r in rows)
    first_has_mobile = any(normalise_mobile(c)[0] for c in rows[0])
    if first_has_mobile:
        header, body = [""] * width, rows
        notes.append("No header row found, so the first row was kept as data.")
    else:
        scores = [_header_score([r]) for r in rows[:10]]
        at = scores.index(max(scores)) if max(scores) else 0
        header, body = rows[at], rows[at + 1:]
        if at:
            notes.append(f"Skipped {at} title row(s) above the column headers.")
    if not body:
        raise UploadError("This file has column headers but no data rows.")

    names, seen = [], {}
    for i in range(width):
        base = (header[i] if i < len(header) else "") or f"Column {i + 1}"
        seen[base] = seen.get(base, 0) + 1
        names.append(base if seen[base] == 1 else f"{base} ({seen[base]})")
    df = pd.DataFrame([r + [""] * (width - len(r)) for r in body], columns=names, dtype=object)
    return df, notes


# ── Column detection ─────────────────────────────────────────────────────────
def find_column(df: pd.DataFrame, role: str) -> str | None:
    by_key: dict[str, str] = {}
    for c in df.columns:
        by_key.setdefault(key(c), c)
    return next((by_key[a] for a in ALIASES[role] if a in by_key), None)


def find_mobile_column(df: pd.DataFrame) -> str | None:
    """Prefer a recognised header that holds real numbers; otherwise judge by content."""
    sample = df if len(df) <= 2000 else df.sample(2000, random_state=0)

    def share_valid(col: str) -> float:
        return float((normalise_series(sample[col])["mobile"] != "").mean())

    named = [c for c in df.columns if key(c) in ALIASES["mobile"]]
    if named:
        ranked = [(share_valid(c), -ALIASES["mobile"].index(key(c)), c) for c in named]
        usable = [r for r in ranked if r[0] >= 0.5]
        if usable:  # several good columns: the most specific header wins
            return max(usable, key=lambda r: r[1])[2]
        best = max(ranked)
        if best[0] > 0:
            return best[2]
    others = [(share_valid(c), c) for c in df.columns if c not in named and not _NOT_A_PHONE.search(key(c))]
    if others and max(others)[0] >= 0.5:
        return max(others)[1]
    return named[0] if named else None


def detect_columns(df: pd.DataFrame) -> dict[str, str | None]:
    found = {role: find_column(df, role) for role in ALIASES if role != "mobile"}
    found["mobile"] = find_mobile_column(df)
    return found
