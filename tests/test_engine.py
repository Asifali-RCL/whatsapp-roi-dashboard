import datetime as dt

import pytest

from roi.engine import Config, analyse, classify_status, parse_amount
from roi.loader import UploadError, detect_columns, find_mobile_column, read_table

HEAD = ["name", "mobile", "CourseName", "Amount_Paid", "PaymentID", "transactionid", "cpshare", "IHC",
        "HandlingFee", "Payment Status", "TransDate", "Backend Trans?"]


def row(name, mobile, course, amount, pay="", txn="", cp=0, ihc=0, status="Success", date="2026-12-10", backend="No"):
    return [name, mobile, course, amount, pay, txn, cp, ihc, ihc, status, date, backend]


def run(make, broadcast, sales, head=HEAD, ext="csv", **cfg):
    b = read_table(f"b.{ext}", make([["name", "mobile"], *broadcast]))
    s = read_table(f"s.{ext}", make([head, *sales]))
    return analyse(b, s, find_mobile_column(b.df), detect_columns(s.df), Config(**cfg))


BROADCAST = [["Asha", "919000000001"], ["Ravi", "+91 90000 00002"], ["Meena", "9000000003.0"],
             ["Asha", "9000000001"], ["Kiran", "9000000004"], ["Bad", "123"], ["None", ""]]


def test_hand_worked_campaign(make_csv):
    """Worked by hand. 4 unique students x 1.18 = 4.72 cost.
    Counted: 1000 + 500 (Asha, two courses) + 200 (Ravi) = 1700. Deductions: 50+25+10 cpshare, 24+12+5 IHC = 126.
    Net = 1700 - 4.72 - 126 = 1569.28. ROI = 1569.28 / 4.72 = 33247.4576%. Conversion = 2/4 = 50%."""
    a = run(make_csv, BROADCAST, [
        row("Asha", 919000000001, "Physics", "₹1,000.00", "p1", "t1", 50, 24),
        row("Asha", 9000000001, "Maths", "500", "p2", "t2", 25, 12),
        row("Ravi", "09000000002", "Maths", "200/-", "p3", "t3", 10, 5),
        row("Ravi", "9000000002", "Maths", "200", "p3", "t3", 10, 5),                       # repeated record
        row("Meena", "9000000003", "Physics", "1000", "p4", "t4", 50, 24, "Refunded"),
        row("Outside", "9555555555", "Physics", "1000", "p5", "t5", 50, 24),
        row("Broken", "555", "Physics", "1000", "p6", "t6", 50, 24)])
    assert (a.broadcast_records, a.broadcast_valid, a.broadcast_unique, a.broadcast_duplicates) == (7, 5, 4, 1)
    assert (a.sales_records, a.unique_buyers, a.matched_students, a.purchasing_students, a.purchases) == (7, 4, 3, 2, 3)
    assert a.conversion_rate == 50
    assert a.gross_revenue == 1700 and a.campaign_cost == pytest.approx(4.72)
    assert a.deductions == {"cpshare": 85, "IHC": 41}
    assert a.net_revenue == pytest.approx(1569.28)
    assert a.roi == pytest.approx(33247.45763, abs=1e-4)
    assert a.gross_roi == pytest.approx((1700 - 4.72) / 4.72 * 100)
    assert a.status_counts == {"Counted": 3, "Duplicate record": 1, "Refunded or cancelled": 1}
    assert len(a.unmatched_sales) == 2 and list(a.unmatched_broadcast["Mobile Number"]) == ["9000000004"]
    assert a.courses.set_index("Course")["Revenue"].to_dict() == {"Physics": 1000, "Maths": 700}


def test_zero_match_regression_blank_cell_makes_column_decimal(make_xlsx):
    """Reproduces the reported failure: one blank cell makes Excel numbers decimals."""
    import io, re
    import pandas as pd
    data = make_xlsx([["name", "mobile"], ["A", 919000000001], ["B", None], ["C", 919000000003]])
    old = pd.read_excel(io.BytesIO(data))["mobile"].dropna().map(lambda v: re.sub(r"\D", "", str(v))[-10:])
    assert not set(old) & {"9000000001", "9000000003"}  # the old rule matched nobody
    a = run(make_xlsx, [["A", 919000000001], ["B", None], ["C", 919000000003]],
            [row("A", 9000000001, "X", 100), row("C", "9000000003", "X", 100)], ext="xlsx")
    assert a.matched_students == 2


def test_backend_students_sharing_one_transaction_id_all_count(make_csv):
    sales = [row(n, m, "X", 100, "", "BACKEND_1", backend="Yes") for n, m in [("A", "9000000001"), ("R", "9000000002")]]
    assert run(make_csv, BROADCAST, sales).gross_revenue == 200
    assert run(make_csv, BROADCAST, sales, include_backend=False).gross_revenue == 0


def test_one_payment_for_two_courses_counts_both(make_csv):
    a = run(make_csv, BROADCAST, [row("A", "9000000001", c, 100, "p1", "t1") for c in ("X", "Y")])
    assert a.gross_revenue == 200 and a.purchasing_students == 1 and a.purchases == 2


def test_paid_then_refunded_rows_net_to_zero(make_csv):
    a = run(make_csv, BROADCAST, [row("A", "9000000001", "X", 100, "p1"), row("A", "9000000001", "X", 100, "p1", status="Refunded")])
    assert a.gross_revenue == 0 and a.purchasing_students == 0


def test_negative_refund_entry_is_deducted(make_csv):
    a = run(make_csv, BROADCAST, [row("A", "9000000001", "X", 500, "p1"), row("A", "9000000001", "X", -200, "p1", status="Refund")])
    assert a.gross_revenue == 300 and a.purchases == 1


def test_rows_without_ids_are_duplicates_only_when_identical(make_csv):
    head = ["name", "mobile", "course", "amount"]
    a = run(make_csv, BROADCAST, [["A", "9000000001", "X", 5], ["A", "9000000001", "X", 5], ["A", "9000000001", "X", 7]], head)
    assert a.gross_revenue == 12


def test_missing_and_bad_amounts(make_csv):
    a = run(make_csv, BROADCAST, [row("A", "9000000001", "X", ""), row("R", "9000000002", "X", "abc"), row("M", "9000000003", "X", 0)])
    assert a.matched_students == 3 and a.purchasing_students == 0 and a.gross_revenue == 0
    assert any("2 matched transactions have a missing" in w for w in a.warnings)


def test_zero_matches_do_not_crash(make_csv):
    a = run(make_csv, BROADCAST, [row("Z", "9555555555", "X", 100)])
    assert a.matched_students == 0 and a.roi == pytest.approx(-100) and "No buyer" in a.warnings[0]


def test_zero_cost_and_cost_basis(make_csv):
    sales = [row("A", "9000000001", "X", 100)]
    assert run(make_csv, BROADCAST, sales, cost_per_message=0).roi is None
    assert run(make_csv, BROADCAST, sales, cost_per_message=1, cost_basis="all").campaign_cost == 5


def test_date_course_filters(make_csv):
    sales = [row("A", "9000000001", "X", 100, date="01/12/2026"), row("R", "9000000002", "Y", 50, date="2026-12-20")]
    assert run(make_csv, BROADCAST, sales, from_date=dt.date(2026, 12, 10)).gross_revenue == 50
    assert run(make_csv, BROADCAST, sales, courses=("X",)).gross_revenue == 100


def test_missing_columns(make_csv):
    with pytest.raises(UploadError, match="Amount_Paid"):
        run(make_csv, BROADCAST, [["A", "9000000001"]], ["name", "mobile"])
    with pytest.raises(UploadError, match="Mobile, Amount_Paid"):
        run(make_csv, BROADCAST, [["A", "B"]], ["name", "city"])


def test_lost_digits_are_reported(make_csv):
    a = run(make_csv, [["A", "9.19877E+11"]], [row("A", "9.19877E+11", "X", 100)])
    assert a.matched_students == 0 and "deletes digits" in a.warnings[0]


@pytest.mark.parametrize("raw,value", [("₹1,29,900.50", 129900.5), ("Rs. 499/-", 499), ("INR 20", 20), ("(500)", -500),
                                       ("-5", -5), ("", None), ("free", None), ("12-13", None), ("1.2.3", None)])
def test_amounts(raw, value):
    assert parse_amount(raw) == value


@pytest.mark.parametrize("raw,value", [("Success", ""), ("Refunded", "reversed"), ("CANCELLED", "reversed"), ("Failed", "reversed"),
                                       ("Not refunded", ""), ("non-refundable", ""), ("Partially refunded", "partial")])
def test_status(raw, value):
    assert classify_status(raw) == value
