"""Matching and ROI calculation. Formulas are documented in docs/METHODOLOGY.md."""
from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass, field

import pandas as pd

from .loader import Table, UploadError, key
from .phones import PRECISION_LOST, normalise_series

# Same list as the original app. IHC equals HandlingFee in Classplus exports, so HandlingFee
# is deliberately not a default: counting both would deduct the same money twice.
DEFAULT_DEDUCTIONS = ["cpshare", "ihc", "tutorshare", "razorpayshare", "platformfee"]
OPTIONAL_DEDUCTIONS = ["handlingfee", "taxgstvalue", "gst", "gatewayfee"]

MATCHED, NOT_IN_BROADCAST, INVALID = "Matched", "Not in broadcast", "Invalid number"

COUNTED = "Counted"
REFUND_ADJUSTMENT = "Refund deducted"
DUPLICATE = "Duplicate record"
REFUNDED = "Refunded or cancelled"
NO_AMOUNT = "Amount missing"
FREE = "Free (₹0)"
BEFORE_CAMPAIGN = "Before campaign date"
BACKEND_EXCLUDED = "Backend addition excluded"
COURSE_FILTERED = "Other course (filtered)"

NOT_PROVIDED = "Not provided"


@dataclass(frozen=True)
class Config:
    cost_per_message: float = 1.18
    cost_basis: str = "unique"                    # "unique" or "all" valid rows
    deductions: tuple[str, ...] | None = None     # None = detect default columns
    include_backend: bool = True
    from_date: dt.date | None = None
    courses: tuple[str, ...] = ()


@dataclass
class Analysis:
    broadcast_records: int
    broadcast_valid: int
    broadcast_unique: int
    broadcast_duplicates: int
    broadcast_invalid: dict[str, int]
    sales_records: int
    sales_invalid: dict[str, int]
    unique_buyers: int
    matched_students: int
    purchasing_students: int
    purchases: int
    messages_billed: int
    conversion_rate: float | None
    gross_revenue: float
    campaign_cost: float
    deductions: dict[str, float]
    total_deductions: float
    net_revenue: float
    roi: float | None
    gross_roi: float | None
    transactions: pd.DataFrame
    courses: pd.DataFrame
    daily: pd.DataFrame
    unmatched_broadcast: pd.DataFrame
    invalid_broadcast: pd.DataFrame
    status_counts: dict[str, int]
    has_dates: bool
    warnings: list[str] = field(default_factory=list)

    @property
    def matched(self) -> pd.DataFrame:
        return self.transactions[self.transactions["Match"] == MATCHED]

    @property
    def counted(self) -> pd.DataFrame:
        t = self.transactions
        return t[(t["Match"] == MATCHED) & t["Treatment"].isin([COUNTED, REFUND_ADJUSTMENT])]

    @property
    def unmatched_sales(self) -> pd.DataFrame:
        return self.transactions[self.transactions["Match"] != MATCHED]


# ── Field parsing ────────────────────────────────────────────────────────────
def parse_amount(value: object) -> float | None:
    """'₹1,299.00', 'Rs. 499/-', '(500)', 499.0 -> number; None when there is no clear number."""
    text = str(value).strip()
    negative = text.startswith("(") and text.endswith(")")
    text = re.sub(r"(?i)₹|rs\.?|inr|/-|[,\s()]", "", text)
    if not re.fullmatch(r"[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d{1,2})?", text):
        return None
    number = float(text)
    return -number if negative else number


def _amounts(series: pd.Series) -> pd.Series:
    lookup = {v: parse_amount(v) for v in series.unique()}
    return pd.Series([lookup[v] for v in series], index=series.index, dtype="float64")


def parse_dates(series: pd.Series) -> pd.Series:
    """ISO dates first, then Indian day-first dates."""
    text = series.astype(str).str.strip()
    out = pd.to_datetime(text, format="ISO8601", errors="coerce", utc=True)
    rest = out.isna() & (text != "")
    if rest.any():
        out[rest] = pd.to_datetime(text[rest], format="mixed", dayfirst=True, errors="coerce", utc=True)
    return out.dt.tz_localize(None).dt.normalize()


def classify_status(value: object, column: str = "status") -> str:
    """'' (nothing wrong), 'reversed' (exclude) or 'partial' (count, but warn)."""
    text = str(value).strip().lower()
    if not text:
        return ""
    if key(column) in {"isrefunded", "refunded"}:
        return "reversed" if text in {"yes", "true", "1", "y", "refunded"} else ""
    if re.search(r"\b(no|not|non)\b[\s_-]*(refund|cancel)", text):
        return ""
    if "partial" in text:
        return "partial"
    if re.search(r"refund|cancel|fail|revers|chargeback|declin|void|pending|abandon", text):
        return "reversed"
    return ""


def deduction_columns(df: pd.DataFrame) -> tuple[list[str], list[str]]:
    """(columns deducted by default, columns the user may choose from)."""
    default = [c for c in df.columns if key(c) in DEFAULT_DEDUCTIONS]
    return default, default + [c for c in df.columns if key(c) in OPTIONAL_DEDUCTIONS]


# ── Engine ───────────────────────────────────────────────────────────────────
def analyse(broadcast: Table, sales: Table, broadcast_mobile: str | None,
            cols: dict[str, str | None], cfg: Config) -> Analysis:
    if not broadcast_mobile or broadcast_mobile not in broadcast.df:
        raise UploadError("Broadcast list: no mobile number column was found. "
                          "Name the column “Mobile” or choose it in Campaign Settings.")
    missing = [label for role, label in [("mobile", "Mobile"), ("amount", "Amount_Paid")]
               if not cols.get(role) or cols[role] not in sales.df]
    if missing:
        raise UploadError(f"Sales transactions: missing column(s): {', '.join(missing)}. "
                          "Rename the header(s) or choose them in Campaign Settings.")
    warnings: list[str] = []

    # Broadcast list
    b = normalise_series(broadcast.df[broadcast_mobile])
    valid = b["mobile"] != ""
    unique_numbers = b.loc[valid, "mobile"].drop_duplicates()
    reached = set(unique_numbers)
    b_invalid = b.loc[~valid, "reason"].value_counts().to_dict()

    # Sales transactions
    t = _prepare_sales(sales.df, cols)
    t["Match"] = [INVALID if not m else MATCHED if m in reached else NOT_IN_BROADCAST for m in t["Mobile"]]
    t["Treatment"] = _treatment(t, cfg)
    s_invalid = t.loc[t["Mobile"] == "", "Invalid Reason"].value_counts().to_dict()

    is_match = t["Match"] == MATCHED
    counted = t[is_match & t["Treatment"].isin([COUNTED, REFUND_ADJUSTMENT])]
    buys = counted[counted["Treatment"] == COUNTED]

    # Money
    names = list(cfg.deductions) if cfg.deductions is not None else deduction_columns(sales.df)[0]
    names = [c for c in names if c in sales.df]
    deductions, gaps = {}, 0
    for c in names:
        values = _amounts(sales.df.loc[counted.index, c])
        gaps = max(gaps, int(values.isna().sum()))
        deductions[c] = float(values.sum())
    gross = float(counted["Amount"].sum())
    billed = len(unique_numbers) if cfg.cost_basis == "unique" else int(valid.sum())
    cost = billed * cfg.cost_per_message
    total_ded = sum(deductions.values())
    net = gross - cost - total_ded
    purchasing = buys["Mobile"].nunique()

    # Warnings, all phrased as something the user can act on
    lost = b_invalid.get(PRECISION_LOST, 0) + s_invalid.get(PRECISION_LOST, 0)
    if lost:
        warnings.append(f"{lost:,} mobile numbers were saved by Excel like 9.19877E+11, which deletes digits. "
                        "They cannot be recovered. Format the column as Text or Number and export again.")
    if not is_match.any():
        warnings.append("No buyer in the sales file appears in the broadcast list. Check that both files belong "
                        "to the same campaign and that the right mobile columns are selected in Campaign Settings.")
    no_amount = int((is_match & (t["Treatment"] == NO_AMOUNT)).sum())
    if no_amount:
        warnings.append(f"{no_amount:,} matched transactions have a missing or unreadable amount and are not counted.")
    if gaps:
        warnings.append(f"{gaps:,} counted transactions have no platform deduction value in the file, "
                        "so net revenue may be slightly overstated.")
    if not names:
        warnings.append("No platform deduction columns (such as cpshare or IHC) were found or selected, "
                        "so deductions are ₹0.")
    if {"ihc", "handlingfee"} <= {key(c) for c in names}:
        warnings.append("IHC and HandlingFee are normally the same charge. Deducting both counts it twice.")
    backend = int((counted["Backend"]).sum())
    if backend:
        amount = counted.loc[counted["Backend"], "Amount"].sum()
        warnings.append(f"{backend:,} counted transactions worth ₹{amount:,.0f} are backend additions, not app "
                        "purchases. You can exclude them in Campaign Settings.")
    partial = int((counted["Status Class"] == "partial").sum())
    if partial:
        warnings.append(f"{partial:,} transactions are marked partially refunded. The refund amount is not in the "
                        "file, so the full amount is counted.")
    for role, label in [("name", "student name"), ("course", "course name")]:
        if not cols.get(role):
            warnings.append(f"The sales file has no {label} column, so it shows as “{NOT_PROVIDED}”.")
    if cfg.from_date and not t["Date"].notna().any():
        warnings.append("The campaign date filter is on, but the sales file has no readable dates, "
                        "so no transactions were filtered.")

    courses = (counted.groupby("Course", as_index=False)
               .agg(Revenue=("Amount", "sum"))
               .merge(buys.groupby("Course", as_index=False)
                      .agg(Purchases=("Amount", "size"), Students=("Mobile", "nunique")), how="left")
               .fillna({"Purchases": 0, "Students": 0})
               .astype({"Purchases": int, "Students": int})
               .sort_values("Revenue", ascending=False, ignore_index=True))
    dated = counted[counted["Date"].notna()]
    daily = dated.groupby("Date", as_index=False).agg(Revenue=("Amount", "sum"))

    buyers = set(t.loc[t["Mobile"] != "", "Mobile"])
    unmatched = unique_numbers[~unique_numbers.isin(buyers)]
    invalid_rows = pd.DataFrame({
        "Original Value": broadcast.df.loc[~valid, broadcast_mobile], "Reason": b.loc[~valid, "reason"]})

    return Analysis(
        broadcast_records=len(b), broadcast_valid=int(valid.sum()), broadcast_unique=len(unique_numbers),
        broadcast_duplicates=int(valid.sum()) - len(unique_numbers), broadcast_invalid=b_invalid,
        sales_records=len(t), sales_invalid=s_invalid, unique_buyers=len(buyers),
        matched_students=t.loc[is_match, "Mobile"].nunique(), purchasing_students=purchasing,
        purchases=len(buys), messages_billed=billed,
        conversion_rate=purchasing / len(unique_numbers) * 100 if len(unique_numbers) else None,
        gross_revenue=gross, campaign_cost=cost, deductions=deductions, total_deductions=total_ded,
        net_revenue=net, roi=net / cost * 100 if cost else None,
        gross_roi=(gross - cost) / cost * 100 if cost else None,
        transactions=t, courses=courses, daily=daily,
        unmatched_broadcast=unmatched.rename("Mobile Number").to_frame().reset_index(drop=True),
        invalid_broadcast=invalid_rows.reset_index(drop=True),
        status_counts=t.loc[is_match, "Treatment"].value_counts().to_dict(),
        has_dates=bool(t["Date"].notna().any()), warnings=warnings)


def _prepare_sales(df: pd.DataFrame, cols: dict[str, str | None]) -> pd.DataFrame:
    def column(role: str, default: str = "") -> pd.Series:
        name = cols.get(role)
        return df[name] if name and name in df else pd.Series(default, index=df.index, dtype=object)

    phones = normalise_series(column("mobile"))
    t = pd.DataFrame(index=df.index)
    t["Student Name"] = column("name").replace("", NOT_PROVIDED)
    t["Mobile"] = phones["mobile"]
    t["Invalid Reason"] = phones["reason"]
    t["Original Mobile"] = column("mobile")
    t["Course"] = column("course").replace("", NOT_PROVIDED)
    t["Amount"] = _amounts(column("amount"))
    t["Date"] = parse_dates(column("date"))
    status_col = cols.get("status") or "status"
    t["Status Class"] = [classify_status(v, status_col) for v in column("status")]
    t["Backend"] = column("backend").str.lower().isin(["yes", "true", "1", "y"])
    t["Is Duplicate"], t["Fully Refunded"] = _duplicates(df, t, column("payment_id"), column("transaction_id"))
    return t


def _duplicates(df: pd.DataFrame, t: pd.DataFrame, pay: pd.Series, txn: pd.Series
                ) -> tuple[pd.Series, pd.Series]:
    """Find repeated records without dropping real purchases.

    An ID alone is not enough: backend additions share one transaction ID across many students,
    and one payment can cover several courses. So the key is ID + student + course.
    Rows with no ID are duplicates only when every column is identical.
    """
    who = t["Mobile"].where(t["Mobile"] != "", t["Original Mobile"])
    ident = ("P:" + pay).where(pay != "", ("T:" + txn).where(txn != "", ""))
    has_id = ident != ""
    group = ident + "|" + who + "|" + t["Course"]

    # A payment listed once as paid and again as refunded is one refunded payment.
    refunded = (t["Status Class"] == "reversed") & ~(t["Amount"] < 0)
    fully_refunded = refunded | (has_id & group.isin(set(group[has_id & refunded])))

    sign = (t["Amount"] < 0).map({True: "-", False: "+"})
    dup_id = has_id & (group + sign).duplicated()
    dup_row = ~has_id & df.duplicated()
    return dup_id | dup_row, fully_refunded


def _treatment(t: pd.DataFrame, cfg: Config) -> pd.Series:
    """One reason per row. Later assignments take priority over earlier ones."""
    out = pd.Series(COUNTED, index=t.index, dtype=object)
    out[t["Amount"] < 0] = REFUND_ADJUSTMENT
    out[t["Amount"] == 0] = FREE
    out[t["Amount"].isna()] = NO_AMOUNT
    if cfg.courses:
        out[~t["Course"].isin(cfg.courses)] = COURSE_FILTERED
    if cfg.from_date:
        out[t["Date"].notna() & (t["Date"] < pd.Timestamp(cfg.from_date))] = BEFORE_CAMPAIGN
    if not cfg.include_backend:
        out[t["Backend"]] = BACKEND_EXCLUDED
    out[t["Is Duplicate"]] = DUPLICATE
    # A lone negative row is the refund entry itself: it stays and nets off the original sale.
    out[t["Fully Refunded"]] = REFUNDED
    return out
