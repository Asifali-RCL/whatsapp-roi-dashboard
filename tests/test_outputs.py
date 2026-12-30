import io
import smtplib

import openpyxl
import pytest

from roi import emailer, reports
from roi.engine import Config, analyse
from roi.formatting import inr, pct
from roi.loader import detect_columns, find_mobile_column, read_table
from roi.sample import sample_files

CAMPAIGN = {"name": "Launch <b>", "tutor": "Dr. A", "date": "15 Dec 2026", "description": ""}


@pytest.fixture(scope="module")
def result():
    (bn, b), (sn, s) = sample_files()
    b, s = read_table(bn, b), read_table(sn, s)
    return analyse(b, s, find_mobile_column(b.df), detect_columns(s.df), Config()), s


def book(data):
    return openpyxl.load_workbook(io.BytesIO(data))


def test_formatting():
    assert inr(1234567) == "₹12,34,567" and inr(-4.72, 2) == "−₹4.72" and inr(0) == "₹0" and inr(999.6) == "₹1,000"
    assert pct(None) == "N/A" and pct(-3.456) == "−3.46%"


def test_every_report_opens_and_agrees(result):
    a, sales = result
    values = {r[0]: r[1] for r in book(reports.roi_summary(a, CAMPAIGN))["ROI Summary"].iter_rows(values_only=True) if r[0]}
    assert values["Gross revenue"] == pytest.approx(a.gross_revenue)
    assert values["ROI (net revenue ÷ broadcast cost)"] == pytest.approx(a.roi / 100)
    assert book(reports.matched_students(a))["Matched Students"].max_row == a.matched_students + 1
    assert book(reports.unmatched_broadcast(a))["Unmatched Numbers"].max_row == len(a.unmatched_broadcast) + 1
    assert book(reports.unmatched_sales(a))["Unmatched Sales"].max_row == len(a.unmatched_sales) + 1
    assert book(reports.complete_transactions(a, sales.df, []))["All Transactions"].max_row == a.sales_records + 1
    course = book(reports.course_revenue(a)).active
    assert sum(r[3] for r in course.iter_rows(min_row=2, values_only=True)) == pytest.approx(a.gross_revenue)


def test_formula_text_stays_text(result):
    view = reports.transactions_view(result[0].transactions).head(1).assign(**{"Student Name": '=HYPERLINK("http://x","y")'})
    cell = book(reports.view_to_excel(view)).active["A2"]
    assert cell.data_type == "s"


def test_mask_hides_numbers(result):
    view = reports.transactions_view(result[0].transactions, mask=True)
    assert not view["Mobile Number"].str.contains(r"\d{5}").any()


def test_email_content_escaping_and_net_toggle(result):
    a, _ = result
    html = emailer.render_html(a, CAMPAIGN, "Hi <script>", "Line\n\nTwo", "Bye")
    assert "<script>" not in html and "Launch &lt;b&gt;" in html
    for value in (inr(a.gross_revenue), inr(-a.campaign_cost), inr(a.net_revenue), pct(a.conversion_rate), pct(a.roi, 0)):
        assert value in html
    hidden = emailer.render_html(a, CAMPAIGN, "Hi", "x", "y", show_net=False)
    assert "Net revenue" not in hidden and "ROI before platform deductions" in hidden


def test_email_addresses():
    assert emailer.valid_email("a.b+c@school.co.in")
    assert not any(map(emailer.valid_email, ["", "a@b", "a b@c.com", "a@b.com, c@d.com", "a@b.com\nBcc: x@y.com"]))


class FakeSMTP:
    log: list = []
    fail = None

    def __init__(self, host, port, timeout, context=None):
        self.log.append((host, port))

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def starttls(self, context):
        self.log.append("tls")

    def login(self, user, password):
        if self.fail:
            raise self.fail
        self.log.append(("login", user))

    def send_message(self, msg):
        self.log.append(msg)


def test_email_delivery(monkeypatch):
    monkeypatch.setattr(smtplib, "SMTP", FakeSMTP)
    secrets = {"EMAIL_SENDER": "kam@example.com", "EMAIL_PASSWORD": "x"}
    s = emailer.SmtpSettings.from_lookup(lambda k: secrets.get(k, ""))
    msg = emailer.build_message(s, "t@example.com", "Hi\r\nBcc: evil@example.com", "<p>x</p>", "x", [("r.xlsx", b"PK")])
    assert msg["Bcc"] is None and "kam@example.com" in msg["From"]
    assert emailer.send(s, msg)[0] and FakeSMTP.log[1] == "tls" and FakeSMTP.log[-1] is msg
    assert [p.get_filename() for p in msg.iter_attachments()] == ["r.xlsx"]
    FakeSMTP.fail = smtplib.SMTPAuthenticationError(535, b"no")
    ok, note = emailer.send(s, msg)
    assert not ok and "rejected the login" in note
    assert emailer.SmtpSettings.from_lookup(lambda k: "") is None
