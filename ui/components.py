"""Reusable pieces of the interface. Every dynamic value is HTML-escaped here."""
from __future__ import annotations

from base64 import b64encode
from html import escape

import streamlit as st

from roi.engine import Analysis
from roi.formatting import group_indian, inr, pct

from . import state

ICONS = {
    "send": '<path d="M21 3 10 14M21 3l-7 18-4-7-7-4z"/>',
    "users": '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20a6.5 6.5 0 0 1 13 0M16 4.8a3.5 3.5 0 0 1 0 6.4M18 14.5a6.5 6.5 0 0 1 3.5 5.5"/>',
    "link": '<path d="M9 15l6-6M8 11l-2.5 2.5a3.5 3.5 0 0 0 5 5L13 16M16 13l2.5-2.5a3.5 3.5 0 0 0-5-5L11 8"/>',
    "cart": '<circle cx="9" cy="20" r="1"/><circle cx="17" cy="20" r="1"/><path d="M3 4h2l2.5 11h10L20 7H6"/>',
    "percent": '<path d="M19 5 5 19"/><circle cx="7" cy="7" r="2.5"/><circle cx="17" cy="17" r="2.5"/>',
    "rupee": '<path d="M6 4h12M6 9h12M9 4c6 0 6 9 0 9H6l8 7"/>',
    "message": '<path d="M4 5h16v11H9l-5 4z"/>',
    "minus": '<circle cx="12" cy="12" r="9"/><path d="M8 12h8"/>',
    "wallet": '<path d="M4 7h16v12H4zM4 7l11-3v3M16 13h.01"/>',
    "trend": '<path d="M3 17l6-6 4 4 8-9M15 6h6v6"/>',
    "file": '<path d="M6 3h8l4 4v14H6zM14 3v4h4M9 14l2 2 4-4"/>',
}


def icon(name: str, color: str = "#1F5EFF") -> str:
    """Icons are data images because st.html removes inline SVG."""
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" '
           f'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">{ICONS[name]}</svg>')
    return f'<img alt="" src="data:image/svg+xml;base64,{b64encode(svg.encode()).decode()}">'


def header(title: str, subtitle: str) -> None:
    c = state.campaign()
    items = "".join(f"<div><span>{k}</span>{escape(v)}</div>" for k, v in
                    [("Campaign", c["name"]), ("Educator", c["tutor"]), ("Date", c["date"])] if v)
    st.html(f'<div class="cp-head"><div><div class="cp-title" role="heading" aria-level="1">{escape(title)}</div>'
            f'<div class="cp-sub">{escape(subtitle)}</div></div><div class="cp-camp">{items}</div></div>')
    if state.get("is_sample"):
        with st.container(horizontal=True, vertical_alignment="center"):
            st.info("You are viewing made-up sample data.", icon=":material/science:")
            st.button("Clear sample data", on_click=state.clear_all)


def card_title(title: str, subtitle: str = "") -> None:
    sub = f'<div class="cp-card-sub">{escape(subtitle)}</div>' if subtitle else ""
    st.html(f'<div class="cp-card-title" role="heading" aria-level="2">{escape(title)}</div>{sub}')


def rows(items: list[tuple], total_last: bool = False) -> None:
    body = "".join(f'<tr class="{"t" if total_last and i == len(items) - 1 else ""}"><td>{escape(str(k))}</td>'
                   f"<td>{escape(str(v))}</td></tr>" for i, (k, v) in enumerate(items))
    st.html(f'<table class="cp-list">{body}</table>')


def kpis(a: Analysis) -> None:
    tone = lambda v: "" if v is None else "good" if v >= 0 else "bad"  # noqa: E731
    n = group_indian
    cards = [
        ("send", "Total broadcast messages", n(a.broadcast_records), f"{n(a.broadcast_valid)} valid numbers", ""),
        ("users", "Unique students reached", n(a.broadcast_unique), f"{n(a.broadcast_duplicates)} duplicates removed", ""),
        ("link", "Matching students", n(a.matched_students), f"of {n(a.unique_buyers)} in the sales file", ""),
        ("cart", "Purchasing students", n(a.purchasing_students), f"{n(a.purchases)} purchases", ""),
        ("percent", "Conversion rate", pct(a.conversion_rate), "purchasing ÷ reached", ""),
        ("rupee", "Gross revenue", inr(a.gross_revenue), "from matched students", ""),
        ("message", "Campaign cost", inr(a.campaign_cost), f"{n(a.messages_billed)} × ₹{state.get('cost') or 0:.2f}", ""),
        ("minus", "Platform deductions", inr(a.total_deductions), " + ".join(a.deductions) or "none in file", ""),
        ("wallet", "Net revenue", inr(a.net_revenue), "after cost and deductions", tone(a.net_revenue)),
        ("trend", "ROI", pct(a.roi, 0), f"{pct(a.gross_roi, 0)} before deductions", tone(a.roi)),
    ]
    st.html('<div class="cp-kpis">' + "".join(
        f'<div class="cp-kpi"><div class="l">{icon(i)}{escape(l)}</div><div class="v {t}">{escape(v)}</div>'
        f'<div class="n">{escape(s)}</div></div>' for i, l, v, s, t in cards) + "</div>")


# ── Setup ────────────────────────────────────────────────────────────────────
def campaign_fields() -> None:
    with st.container(key="setup"):
        card_title("Campaign setup", "These details appear on the dashboard, reports and tutor email.")
        a, b = st.columns(2)
        with a:
            state.bound(st.text_input, "name", "Campaign name", placeholder="e.g. NEET Crash Course launch", max_chars=120)
        with b:
            state.bound(st.text_input, "tutor", "Educator / tutor name", placeholder="e.g. Dr. Sharma", max_chars=120)
        c, d = st.columns(2)
        with c:
            state.bound(st.date_input, "date", "Campaign date", format="DD/MM/YYYY")
        with d:
            state.bound(st.number_input, "cost", "Broadcast cost per message (₹)", min_value=0.0, step=0.01, format="%.2f")
        state.bound(st.text_area, "description", "Campaign description (optional)", height=80, max_chars=600)


UPLOADS = {
    "broadcast": ("WhatsApp broadcast list", "Upload the list of students who received WhatsApp campaign messages.",
                  "Needs a mobile number column."),
    "sales": ("Sales transactions", "Upload student purchase transaction records.",
              "Needs mobile and amount paid. Name, course, date and deduction columns are used when present."),
}


def _on_upload(kind: str, wkey: str) -> None:
    f = st.session_state.get(wkey)
    if f is not None:
        if state.get("is_sample"):
            state.clear_all()
        state.load(kind, f.name, f.getvalue())


def upload_card(kind: str) -> None:
    title, sub, need = UPLOADS[kind]
    with st.container(key=f"upload_{kind}", height="stretch"):
        card_title(title, sub)
        t = state.table(kind)
        error = st.session_state.get(f"error_{kind}")
        if error:
            st.error(error, icon=":material/error:")
        if t:
            size = f"{t.size / 1048576:.1f} MB" if t.size >= 1048576 else f"{max(t.size / 1024, 0.1):.1f} KB"
            missing = state.missing_columns(kind)
            verdict = "needs a column" if missing else "file is valid"
            st.html(f'<div class="cp-file{" warn" if missing else ""}">{icon("file", "#9A5B00" if missing else "#0B7A4B")}<div><b>{escape(t.name)}</b>'
                    f"<div>{size}, {group_indian(len(t.df))} rows, {verdict}</div></div></div>")
            if missing:
                st.error(f"No {' or '.join(missing)} column was found. Upload a file that has it, or pick the column "
                         "in Campaign Settings.", icon=":material/error:")
            for note in t.notes:
                st.caption(note)
            with st.container(horizontal=True):
                with st.popover("Replace file", icon=":material/sync:"):
                    _uploader(kind, title)
                st.button("Remove file", key=f"remove_{kind}", icon=":material/delete:", on_click=state.remove, args=(kind,))
        else:
            _uploader(kind, title)
            st.caption(need)


def _uploader(kind: str, title: str) -> None:
    wkey = f"up_{kind}_{st.session_state['upload_round']}"
    st.file_uploader(title, type=["csv", "xlsx"], key=wkey, label_visibility="collapsed",
                     on_change=_on_upload, args=(kind, wkey))


def uploads() -> None:
    a, b = st.columns(2)
    with a:
        upload_card("broadcast")
    with b:
        upload_card("sales")


def require_analysis() -> Analysis:
    """Return the analysis, or explain what is missing and stop the page."""
    a, error = state.analysis()
    if error:
        st.error(error, icon=":material/error:")
        st.stop()
    if a is None:
        with st.container(key="card_empty"):
            card_title("Upload both files to see this page",
                       "Add the broadcast list and the sales transactions on the Overview page.")
            st.page_link(st.session_state["pages"]["overview"], label="Go to Overview", icon=":material/arrow_forward:")
        st.stop()
    return a


def warnings(a: Analysis) -> None:
    if not a.warnings:
        return
    if a.matched_students == 0:
        for w in a.warnings[:2]:
            st.warning(w, icon=":material/warning:")
        return
    with st.expander(f"Data checks: {len(a.warnings)} to review", icon=":material/fact_check:"):
        for w in a.warnings:
            st.markdown("- " + w.replace("$", "\\$"))
