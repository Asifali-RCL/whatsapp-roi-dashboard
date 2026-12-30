"""Runs the real Streamlit app headlessly."""
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parent.parent / "app.py")
PAGES = ["overview", "campaign_analysis", "student_transactions", "reports_page", "email_page", "settings_page"]


def page(name):
    def script(name):
        import streamlit as st
        from ui import state, views
        state.init()
        st.session_state.setdefault("pages", {"overview": st.Page(views.overview, default=True),
                                              "settings": st.Page(views.settings_page)})
        st.navigation(list(st.session_state["pages"].values()))
        if st.session_state.get("t_sample"):
            state.load_sample()
            st.session_state["t_sample"] = False
        getattr(views, name)()
    return AppTest.from_function(script, args=(name,), default_timeout=60)


def test_app_starts_and_sample_loads():
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception
    next(b for b in at.button if "sample" in b.label).click().run()
    assert not at.exception and at.multiselect[0].label == "Filter by course"


@pytest.mark.parametrize("name", PAGES)
@pytest.mark.parametrize("sample", [True, False])
def test_every_page_with_and_without_data(name, sample):
    at = page(name)
    at.session_state["t_sample"] = sample
    at.run()
    assert not at.exception
    if sample:
        assert not at.error


def test_search_and_filters():
    at = page("student_transactions")
    at.session_state["t_sample"] = True
    at.run()
    everything = len(at.dataframe[0].value)
    at.text_input[0].set_value("walk-in").run()
    assert not at.dataframe  # walk-ins are not matched
    at.selectbox[0].set_value("All").run()
    assert 0 < len(at.dataframe[0].value) < everything
    assert not at.dataframe[0].value["Mobile Number"].str.contains(r"\d{5}").any()


def test_access_code_gate(monkeypatch):
    monkeypatch.setenv("APP_ACCESS_CODE", "letmein")
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not any("sample" in b.label for b in at.button)
    at.text_input[0].set_value("wrong")
    at.button[0].click().run()
    assert at.error
    at.text_input[0].set_value("letmein")
    at.button[0].click().run()
    assert any("sample" in b.label for b in at.button)


def test_deferred_downloads_do_not_read_session_state():
    """Streamlit builds downloads outside the session, where session state is empty."""
    import inspect
    from ui import views
    source = inspect.getsource(views)
    for line in source.splitlines():
        if "lambda" in line and ("reports." in line or "emailer." in line):
            assert "state." not in line.split("lambda", 1)[1], line
    body = source.split("def attachments()")[1].split("ok_address")[0]
    assert "state." not in body and "_slug()" not in body


def test_missing_column_is_flagged_on_the_upload_card():
    def script():
        import streamlit as st
        from ui import components, state
        state.init()
        if not state.table("broadcast"):
            state.load("broadcast", "a.csv", b"name,city\nA,Delhi\n")
            state.load("sales", "b.pdf", b"x")
        components.uploads()
    at = AppTest.from_function(script).run()
    messages = " ".join(e.value for e in at.error)
    assert not at.exception and "No mobile number column" in messages and "not supported" in messages


@pytest.mark.parametrize("secrets", [
    {"APP_ACCESS_CODE": "abc"}, {"app_access_code": "abc"}, {"email": {"APP_ACCESS_CODE": "abc"}}, {"APP_ACCESS_CODE": 12345}])
def test_access_code_is_found_wherever_it_was_pasted(secrets):
    at = AppTest.from_file(APP, default_timeout=60)
    for k, v in secrets.items():
        at.secrets[k] = v
    at.run()
    assert not at.exception and not any("sample" in b.label for b in at.button)


@pytest.mark.parametrize("code", ["", "abc"])
def test_email_sending_needs_an_access_code(monkeypatch, code):
    for k, v in {"EMAIL_SENDER": "a@example.com", "EMAIL_PASSWORD": "x", "APP_ACCESS_CODE": code}.items():
        monkeypatch.setenv(k, v)
    at = page("email_page")
    at.session_state["t_sample"] = True
    at.run()
    assert not at.exception and any("no access code" in w.value for w in at.warning) == (not code)
