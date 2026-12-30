"""Session state. Uploaded data lives only in the user's own session, never in a shared cache or on disk."""
from __future__ import annotations

import datetime as dt
import os
from collections.abc import Mapping

import streamlit as st

from roi.engine import Analysis, Config, analyse
from roi.loader import Table, UploadError, detect_columns, read_table
from roi.sample import sample_files

DEFAULTS = {
    "name": "", "tutor": "", "date": None, "description": "", "cost": 1.18,
    "cost_basis": "unique", "include_backend": True, "use_date_filter": False,
    "deductions": None, "courses": [], "map_broadcast": None, "map_sales": {}, "is_sample": False,
    "tutor_email": "",
}
KINDS = {"broadcast": "Broadcast list", "sales": "Sales transactions"}


def init() -> None:
    for k, v in DEFAULTS.items():
        st.session_state.setdefault(f"c_{k}", v)
    st.session_state.setdefault("upload_round", 0)


def get(name: str):
    return st.session_state[f"c_{name}"]


def put(name: str, value) -> None:
    st.session_state[f"c_{name}"] = value


def bound(widget, name: str, *args, **kwargs):
    """Render a widget whose value survives page changes (Streamlit drops off-page widget state)."""
    wkey = f"w_{name}"
    if wkey not in st.session_state:
        st.session_state[wkey] = get(name)
    value = widget(*args, key=wkey, **kwargs)
    put(name, value)
    return value


def table(kind: str) -> Table | None:
    return st.session_state.get(f"table_{kind}")


def load(kind: str, name: str, data: bytes) -> None:
    st.session_state.pop(f"error_{kind}", None)
    try:
        parsed = read_table(name, data)
    except UploadError as e:
        remove(kind)
        st.session_state[f"error_{kind}"] = f"{name}: {e}"
        return
    st.session_state[f"table_{kind}"] = parsed
    detected = detect_columns(parsed.df)
    if kind == "broadcast":
        _reset("map_broadcast", detected["mobile"])
    else:
        _reset("map_sales", detected)
        _reset("deductions", None)
        _reset("courses", [])
    st.session_state["upload_round"] += 1


def _reset(name: str, value) -> None:
    put(name, value)
    for k in [k for k in st.session_state if str(k).startswith(f"w_{name}")]:
        del st.session_state[k]


def remove(kind: str) -> None:
    st.session_state.pop(f"table_{kind}", None)
    st.session_state.pop(f"error_{kind}", None)
    st.session_state["upload_round"] += 1
    if kind == "sales":
        _reset("courses", [])
    if get("is_sample"):  # never mix sample data with a real file
        put("is_sample", False)
        for other in KINDS:
            st.session_state.pop(f"table_{other}", None)


def load_sample() -> None:
    (b_name, b), (s_name, s) = sample_files()
    load("broadcast", b_name, b)
    load("sales", s_name, s)
    for k, v in {"name": "Sample campaign", "tutor": "Sample Educator", "date": dt.date(2026, 12, 15)}.items():
        _reset(k, v)
    put("is_sample", True)


def clear_all() -> None:
    for kind in KINDS:
        remove(kind)
    for k, v in DEFAULTS.items():
        _reset(k, v)


def config() -> Config:
    ded = get("deductions")
    return Config(
        cost_per_message=float(get("cost") or 0), cost_basis=get("cost_basis"),
        deductions=None if ded is None else tuple(ded), include_backend=get("include_backend"),
        from_date=get("date") if get("use_date_filter") else None, courses=tuple(get("courses")))


def analysis() -> tuple[Analysis | None, str]:
    """(result, error). Recomputed only when a file, mapping or setting changes."""
    b, s = table("broadcast"), table("sales")
    if not b or not s:
        return None, ""
    cols = dict(get("map_sales"))
    signature = (st.session_state["upload_round"], get("map_broadcast"), tuple(sorted(cols.items())), config())
    if st.session_state.get("result_signature") != signature:
        try:
            with st.spinner("Matching students and calculating ROI…"):
                result = (analyse(b, s, get("map_broadcast"), cols, config()), "")
        except UploadError as e:
            result = (None, str(e))
        st.session_state["result"] = result
        st.session_state["result_signature"] = signature
    return st.session_state["result"]


def campaign() -> dict:
    d = get("date")
    return {"name": (get("name") or "").strip(), "tutor": (get("tutor") or "").strip(),
            "date": d.strftime("%d %b %Y") if d else "", "description": (get("description") or "").strip()}


def secret(name: str) -> str:
    """Read a secret, forgiving a different case or a line placed under a [section]."""
    def wanted(key: object) -> bool:
        return str(key).strip().upper() == name

    try:
        top = dict(st.secrets)
    except Exception:  # no secrets file configured
        top = {}
    found = [v for k, v in top.items() if wanted(k) and not isinstance(v, Mapping)]
    found += [v for section in top.values() if isinstance(section, Mapping) for k, v in section.items()
              if wanted(k) and not isinstance(v, Mapping)]
    return next((text for v in [*found, os.environ.get(name, "")] if (text := str(v).strip())), "")


def missing_columns(kind: str) -> list[str]:
    """Required columns that are not mapped yet, so the upload card can say so straight away."""
    if kind == "broadcast":
        return [] if get("map_broadcast") else ["mobile number"]
    mapping = get("map_sales")
    return [label for role, label in [("mobile", "mobile number"), ("amount", "amount paid")] if not mapping.get(role)]
