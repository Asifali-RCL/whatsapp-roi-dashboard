"""The six pages of the dashboard."""
from __future__ import annotations

import re

import streamlit as st

from roi import emailer, reports
from roi.engine import MATCHED, deduction_columns
from roi.formatting import group_indian as n
from roi.formatting import inr, pct

from . import charts, state
from .components import (campaign_fields, card_title, header, kpis, require_analysis, rows, uploads,
                         warnings)

SUBTITLE = ("Measure campaign performance, student conversions and revenue generated through WhatsApp campaigns.")
XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _slug() -> str:
    return re.sub(r"[^A-Za-z0-9]+", "_", state.campaign()["name"]).strip("_")[:50] or "campaign"


# ── Overview ─────────────────────────────────────────────────────────────────
def overview() -> None:
    header("WhatsApp Campaign ROI Dashboard", SUBTITLE)
    a, error = state.analysis()
    if a is None:
        if error:
            st.error(error, icon=":material/error:")
        uploads()
        campaign_fields()
        with st.container(horizontal=True, vertical_alignment="center"):
            st.button("Try it with sample data", icon=":material/science:", on_click=state.load_sample)
            st.caption("Uses made-up students, so you can see how the dashboard works.")
        return

    if not state.get("name"):
        st.page_link(st.session_state["pages"]["settings"], label="Add campaign name, educator and date",
                     icon=":material/edit:")
    _course_filter()
    a, error = state.analysis()
    if a is None:
        st.error(error, icon=":material/error:")
        return
    warnings(a)
    kpis(a)
    left, right = st.columns([3, 2])
    with left, st.container(key="card_funnel", height="stretch"):
        card_title("Broadcast to purchase", "Percentages are of unique students reached.")
        charts.funnel(a)
    with right, st.container(key="card_buyers", height="stretch"):
        card_title("Purchasing and non-purchasing students", "Share of unique students reached.")
        charts.buyers(a)
    if a.counted.empty:
        return
    left, right = st.columns(2)
    with left, st.container(key="card_money", height="stretch"):
        card_title("Campaign cost and revenue", "Gross revenue less cost and deductions.")
        charts.money(a)
    with right, st.container(key="card_daily", height="stretch"):
        card_title("Revenue generated", "By purchase date.")
        if a.daily.empty:
            st.caption("The sales file has no purchase dates, so revenue by day is not available.")
        else:
            charts.daily(a)
    with st.container(key="card_courses"):
        card_title("Course-wise revenue", "Highest earning courses from matched students.")
        charts.courses(a)


def _course_filter() -> None:
    a, _ = state.analysis()
    options = sorted(a.matched["Course"].unique())
    if len(options) > 1:
        state.bound(st.multiselect, "courses", "Filter by course", options, placeholder="All courses")
        if state.get("courses"):
            st.caption("Revenue, purchases and ROI cover the selected courses only, on every page. "
                       "Campaign cost still covers the full broadcast.")


# ── Campaign Analysis ────────────────────────────────────────────────────────
def campaign_analysis() -> None:
    header("Campaign Analysis", "Check file quality, number matching and how ROI was calculated.")
    uploads()
    a = require_analysis()
    warnings(a)
    left, right = st.columns(2)
    with left, st.container(key="card_bval", height="stretch"):
        card_title("Broadcast list validation")
        rows([("Total broadcast records", n(a.broadcast_records)), ("Valid broadcast numbers", n(a.broadcast_valid)),
              ("Unique broadcast numbers", n(a.broadcast_unique)), ("Duplicate numbers", n(a.broadcast_duplicates)),
              *[(f"Invalid: {k}", n(v)) for k, v in a.broadcast_invalid.items()],
              ("Unmatched broadcast numbers", n(len(a.unmatched_broadcast)))])
    with right, st.container(key="card_sval", height="stretch"):
        card_title("Sales transactions validation")
        outside = int((a.transactions["Match"] == "Not in broadcast").sum())
        rows([("Total transactions", n(a.sales_records)), ("Unique purchasing students in file", n(a.unique_buyers)),
              ("Matching students", n(a.matched_students)), ("Matched transactions", n(len(a.matched))),
              *[(f"Invalid: {k}", n(v)) for k, v in a.sales_invalid.items()],
              ("Unmatched sales records", n(len(a.unmatched_sales))), ("of which not in broadcast list", n(outside))])
    left, right = st.columns(2)
    with left, st.container(key="card_treat", height="stretch"):
        card_title("Matched transactions", "Only “Counted” rows, less refunds, make up revenue.")
        rows([(k, n(v)) for k, v in a.status_counts.items()] or [("No matched transactions", "0")])
    with right, st.container(key="card_calc", height="stretch"):
        card_title("ROI calculation")
        rows([("Gross revenue", inr(a.gross_revenue, 2)),
              (f"Broadcast cost ({n(a.messages_billed)} × ₹{state.get('cost') or 0:.2f})", inr(-a.campaign_cost, 2)),
              *[(f"Deduction: {k}", inr(-v, 2)) for k, v in a.deductions.items()],
              ("Net revenue", inr(a.net_revenue, 2)),
              ("ROI before platform deductions", pct(a.gross_roi)), ("ROI = net revenue ÷ broadcast cost", pct(a.roi))],
             total_last=True)
    with st.container(key="card_unm"):
        card_title("Unmatched records", "These files contain full mobile numbers.")
        with st.container(horizontal=True):
            _download("Unmatched broadcast numbers", lambda: reports.unmatched_broadcast(a), "unmatched_broadcast", "an_ub")
            _download("Unmatched sales records", lambda: reports.unmatched_sales(a), "unmatched_sales", "an_us")


def _download(label: str, build, suffix: str, key: str, primary: bool = False) -> None:
    st.download_button(label, data=build, file_name=f"{_slug()}_{suffix}.xlsx", mime=XLSX_MIME, key=key,
                       icon=":material/download:", on_click="ignore", type="primary" if primary else "secondary")


# ── Student Transactions ─────────────────────────────────────────────────────
def student_transactions() -> None:
    header("Student Transactions", "Search and filter every purchase in the sales file.")
    a = require_analysis()
    source = state.table("sales").df
    t = a.transactions
    with st.container(key="card_filters"):
        c1, c2, c3, c4 = st.columns([3, 3, 2, 2])
        query = c1.text_input("Search name or mobile", placeholder="Name or number")
        picked = c2.multiselect("Course", sorted(t["Course"].unique()), placeholder="All courses")
        status = c3.selectbox("Matching status", ["All", *sorted(t["Match"].unique())],
                              index=1 + sorted(t["Match"].unique()).index(MATCHED) if a.matched_students else 0)
        order = c4.selectbox("Sort by", ["Highest amount", "Lowest amount", "Student name", "File order"])
        used = {v for v in state.get("map_sales").values() if v}
        c5, c6 = st.columns([6, 4], vertical_alignment="bottom")
        extra = c5.multiselect("Extra columns from your file", [c for c in source.columns if c not in used],
                               placeholder="Add columns to the table and download")
        full = c6.toggle("Show full mobile numbers", help="Off by default to protect student privacy.")

    if query.strip():
        q = query.strip().lower()
        digits = re.sub(r"\D", "", q)
        hit = t["Student Name"].str.lower().str.contains(q, regex=False)
        if len(digits) >= 3:
            hit |= t["Mobile"].str.contains(digits[-10:], regex=False)
        t = t[hit]
    if picked:
        t = t[t["Course"].isin(picked)]
    if status != "All":
        t = t[t["Match"] == status]
    if order != "File order":
        by, asc = {"Highest amount": ("Amount", False), "Lowest amount": ("Amount", True),
                   "Student name": ("Student Name", True)}[order]
        t = t.sort_values(by, ascending=asc, kind="stable")

    view = reports.transactions_view(t, source, extra, mask=not full)
    paid = t.loc[(t["Match"] == MATCHED) & t["Treatment"].isin(["Counted", "Refund deducted"]), "Amount"].sum()
    st.markdown(f"**{n(len(view))}** transactions shown, **{inr(paid)}** counted as campaign revenue")
    if view.empty:
        st.info("No transactions match these filters. Clear the search or choose another course.")
        return
    st.dataframe(view, width="stretch", hide_index=True, height=min(38 * len(view) + 42, 560), column_config={
        "Amount Paid": st.column_config.NumberColumn("Amount Paid (₹)", format="localized"),
        "Date": st.column_config.DateColumn(format="DD MMM YYYY")})
    with st.container(horizontal=True):
        _download("Download Excel", lambda: reports.view_to_excel(view), "transactions", "tx_x", primary=True)
        st.download_button("Download CSV", data=lambda: _safe_csv(view), file_name=f"{_slug()}_transactions.csv",
                           mime="text/csv", key="tx_c", icon=":material/download:", on_click="ignore")
    st.caption("Downloads contain what the table shows" + (", with full mobile numbers." if full else ", with mobile numbers masked."))


def _safe_csv(view) -> bytes:
    """Prefix text that a spreadsheet would run as a formula."""
    out = view.copy()
    for c in out.columns:
        if out[c].dtype == object or str(out[c].dtype) in ("str", "string"):
            out[c] = [f"'{v}" if isinstance(v, str) and v[:1] in "=+-@\t" and v[:1] else v for v in out[c]]
    return out.to_csv(index=False).encode("utf-8-sig")


# ── Reports ──────────────────────────────────────────────────────────────────
def reports_page() -> None:
    header("Reports & Downloads", "Formatted Excel files for this campaign.")
    a = require_analysis()
    sales, campaign = state.table("sales").df, state.campaign()  # read now: downloads run without session state
    used = [v for v in state.get("map_sales").values() if v]
    items = [
        ("Campaign ROI summary", "Reach, conversion, revenue, cost, deductions, ROI and data quality.",
         lambda: reports.roi_summary(a, campaign), "roi_summary", False),
        ("Matched students", f"{n(a.matched_students)} students with their purchases.",
         lambda: reports.matched_students(a), "matched_students", True),
        ("Unmatched broadcast numbers", f"{n(len(a.unmatched_broadcast))} reached students who are not in the sales file, plus invalid numbers.",
         lambda: reports.unmatched_broadcast(a), "unmatched_broadcast", True),
        ("Unmatched sales transactions", f"{n(len(a.unmatched_sales))} transactions from people outside the broadcast list.",
         lambda: reports.unmatched_sales(a), "unmatched_sales", True),
        ("Course-wise revenue", f"{n(len(a.courses))} courses with purchases, students and revenue.",
         lambda: reports.course_revenue(a), "course_revenue", False),
        ("Complete transactions", f"All {n(a.sales_records)} records with matching status and every original column.",
         lambda: reports.complete_transactions(a, sales, used), "all_transactions", True),
    ]
    for i in range(0, len(items), 2):
        for j, (col, item) in enumerate(zip(st.columns(2), items[i:i + 2])):
            title, text, build, suffix, personal = item
            with col, st.container(key=f"card_rep{i + j}", height="stretch"):
                card_title(title, text)
                _download("Download Excel", build, suffix, f"rep_{suffix}", primary=i + j == 0)
                if personal:
                    st.caption("Contains full mobile numbers. Share with care.")


# ── Email ────────────────────────────────────────────────────────────────────
def email_page() -> None:
    header("Email Reports", "Preview, edit and send the campaign results to the tutor.")
    a = require_analysis()
    c = state.campaign()
    try:
        settings = emailer.SmtpSettings.from_lookup(state.secret)
        config_error = ""
    except ValueError:
        settings, config_error = None, " SMTP_PORT must be a number."
    if settings is None:
        st.warning("Sending is off because no email account is connected. An admin needs to add EMAIL_SENDER and "
                   "EMAIL_PASSWORD to the app secrets. You can still preview the email and download it." + config_error,
                   icon=":material/mail_lock:")

    protected = bool(state.secret("APP_ACCESS_CODE"))
    if settings and not protected:  # otherwise anyone with the link could send from the connected account
        st.warning("Sending is off because the app has no access code. An admin needs to add APP_ACCESS_CODE to the "
                   "app secrets. You can still preview the email and download it.", icon=":material/lock_open:")
        settings = None

    left, right = st.columns([2, 3])
    with left, st.container(key="card_compose"):
        card_title("Compose")
        state.bound(st.text_input, "tutor", "Tutor name", max_chars=120)
        c = state.campaign()
        to = state.bound(st.text_input, "tutor_email", "Tutor email address", placeholder="tutor@example.com")
        signature = (st.session_state["upload_round"], tuple(c.values()))
        if st.session_state.get("draft_for") != signature:  # new campaign details: refresh the draft
            st.session_state["draft_for"] = signature
            state._reset("subject", emailer.default_subject(c))
            state._reset("greeting", f"Hello {c['tutor']}," if c["tutor"] else "Hello,")
            state._reset("message", emailer.default_message(c))
            state._reset("closing", "Regards,\nTeam Classplus")
        subject = state.bound(st.text_input, "subject", "Subject", max_chars=200)
        greeting = state.bound(st.text_input, "greeting", "Greeting", max_chars=200)
        message = state.bound(st.text_area, "message", "Message", height=170, max_chars=4000)
        closing = state.bound(st.text_area, "closing", "Closing", height=80, max_chars=1000)
        show_net = st.checkbox("Include platform deductions and net revenue", value=True,
                               help="When off, the email shows ROI before platform deductions.")
        att_sum = st.checkbox("Attach ROI summary (Excel)", value=True, disabled=not show_net,
                              help="The summary includes net revenue, so it is available only when net revenue is shown.")
        att_students = st.checkbox("Attach matched student list (Excel)", value=False,
                                   help="Contains student names and full mobile numbers.")
        if att_students:
            st.caption("The student list has full mobile numbers. Send it only to the tutor who owns these students.")

        html = emailer.render_html(a, c, greeting, message, closing, show_net)
        text = emailer.render_text(a, c, greeting, message, closing, show_net)

        slug = _slug()  # read now: the download button runs this function without session state

        def attachments() -> list[tuple[str, bytes]]:
            files = []
            if att_sum and show_net:
                files.append((f"{slug}_roi_summary.xlsx", reports.roi_summary(a, c)))
            if att_students:
                files.append((f"{slug}_matched_students.xlsx", reports.matched_students(a)))
            return files

        ok_address = emailer.valid_email(to or "")
        if to and not ok_address:
            st.error("This email address does not look right. Check it for typos.")
        sample = state.get("is_sample")
        confirmed = st.checkbox(f"I have checked the preview and want to send it to {to}", key=f"confirm_{to}") if (
            settings and ok_address and not sample) else False
        with st.container(horizontal=True):
            if st.button("Send report", type="primary", icon=":material/send:",
                         disabled=not (settings and ok_address and confirmed and subject.strip())):
                with st.spinner("Sending…"):
                    ok, note = emailer.send(settings, emailer.build_message(settings, to, subject, html, text, attachments()))
                (st.success if ok else st.error)(note)
            st.download_button("Download email", key="eml", on_click="ignore", icon=":material/download:",
                               data=lambda: emailer.build_message(None, to if ok_address else "", subject, html, text,
                                                                  attachments()).as_bytes(),
                               file_name=f"{_slug()}_report.eml", mime="message/rfc822",
                               help="Opens in Outlook or Apple Mail.")
        if sample:
            st.caption("Sending is off for sample data.")
    with right, st.container(key="card_preview"):
        card_title("Preview", f"Subject: {subject}")
        st.html(html)


# ── Settings ─────────────────────────────────────────────────────────────────
def settings_page() -> None:
    header("Campaign Settings", "Campaign details, cost rules and column mapping.")
    campaign_fields()
    b, s = state.table("broadcast"), state.table("sales")
    with st.container(key="card_rules"):
        card_title("ROI rules")
        state.bound(st.radio, "cost_basis", "Messages charged", ["unique", "all"], horizontal=True,
                    format_func={"unique": "One per unique valid number", "all": "Every valid row, including duplicates"}.get)
        state.bound(st.toggle, "include_backend", "Count backend additions as purchases",
                    help="Rows with “Backend Trans?” = Yes were added manually, not bought in the app.")
        state.bound(st.toggle, "use_date_filter", "Count only purchases on or after the campaign date",
                    help="Purchases made before the message was sent cannot have come from it.")
        if state.get("use_date_filter") and not state.get("date"):
            st.warning("Set a campaign date above for this rule to apply.")
        if s:
            default, choices = deduction_columns(s.df)
            if choices:
                if state.get("deductions") is None:
                    state.put("deductions", default)
                state.bound(st.multiselect, "deductions", "Platform deduction columns", choices,
                            help="Subtracted from gross revenue. IHC and HandlingFee are normally the same charge, so choose one.")
            else:
                st.caption("The sales file has no recognised deduction columns.")
    if b or s:
        with st.container(key="card_map"):
            card_title("Column mapping", "Detected automatically. Change a column if it was read wrongly.")
            if b:
                state.bound(st.selectbox, "map_broadcast", "Broadcast list: mobile number", [None, *b.df.columns],
                            format_func=lambda v: v or "Not selected")
            if s:
                labels = {"mobile": "mobile number", "amount": "amount paid", "name": "student name", "course": "course",
                          "date": "purchase date", "status": "payment status", "payment_id": "payment ID",
                          "transaction_id": "transaction ID", "backend": "backend addition"}
                mapping, cols = dict(state.get("map_sales")), st.columns(3)
                for i, (role, label) in enumerate(labels.items()):
                    options = [None, *s.df.columns]
                    mapping[role] = cols[i % 3].selectbox(
                        f"Sales: {label}", options, index=options.index(mapping.get(role)),
                        format_func=lambda v: v or "Not selected", key=f"w_map_sales_{role}")
                state.put("map_sales", mapping)
    with st.expander("How the numbers are calculated", icon=":material/functions:"):
        st.markdown("""
- **Unique students reached**: distinct valid 10-digit Indian mobile numbers in the broadcast list.
- **Matching students**: reached students who appear in the sales file.
- **Purchasing students**: matching students with at least one counted purchase above ₹0.
- **Conversion rate** = purchasing students ÷ unique students reached.
- **Gross revenue** = amount paid on counted transactions, less refund entries.
- **Campaign cost** = messages charged × cost per message.
- **Net revenue** = gross revenue − campaign cost − platform deductions.
- **ROI** = net revenue ÷ campaign cost.
- **ROI before deductions** = (gross revenue − campaign cost) ÷ campaign cost. The earlier version showed this as “ROI”.

Several purchases by one student all count. Repeated records, refunds and cancellations do not.""")
    if b or s:
        st.button("Clear campaign and files", icon=":material/restart_alt:", on_click=state.clear_all)
