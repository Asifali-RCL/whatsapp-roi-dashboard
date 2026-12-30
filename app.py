"""WhatsApp Campaign ROI Dashboard: Streamlit entry point."""
import hmac

import streamlit as st

from ui import components, state, theme, views

st.set_page_config(page_title="WhatsApp Campaign ROI Dashboard", page_icon=":material/monitoring:", layout="wide")
theme.apply()
state.init()


def require_access() -> None:
    """Optional gate: active only when APP_ACCESS_CODE is set in the app secrets."""
    code = state.secret("APP_ACCESS_CODE")
    if not code or st.session_state.get("access_ok"):
        return
    with st.container(key="card_access", width=420):
        components.card_title("Team access", "Enter the access code shared by your Classplus admin.")
        with st.form("access", border=False):
            entered = st.text_input("Access code", type="password")
            if st.form_submit_button("Continue", type="primary"):
                if hmac.compare_digest(entered.encode(), code.encode()):
                    st.session_state["access_ok"] = True
                    st.rerun()
                st.error("That code is not correct.")
    st.stop()


require_access()

pages = {
    "overview": st.Page(views.overview, title="Overview", icon=":material/dashboard:", default=True),
    "analysis": st.Page(views.campaign_analysis, title="Campaign Analysis", icon=":material/query_stats:", url_path="analysis"),
    "students": st.Page(views.student_transactions, title="Student Transactions", icon=":material/receipt_long:", url_path="transactions"),
    "reports": st.Page(views.reports_page, title="Reports & Downloads", icon=":material/download:", url_path="reports"),
    "email": st.Page(views.email_page, title="Email Reports", icon=":material/mail:", url_path="email"),
    "settings": st.Page(views.settings_page, title="Campaign Settings", icon=":material/tune:", url_path="settings"),
}
st.session_state["pages"] = pages
page = st.navigation(list(pages.values()))
with st.sidebar:
    st.caption("Uploaded files stay in your browser session and are removed when it ends.")
page.run()
