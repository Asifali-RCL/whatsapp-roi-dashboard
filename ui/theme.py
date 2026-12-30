"""CSS on top of .streamlit/config.toml, which sets the base colours, font and radii."""
from pathlib import Path

import streamlit as st

LOGO = Path(__file__).parent / "classplus.svg"

CSS = """<style>
:root{--navy:#0F2147;--ink:#1E293B;--muted:#526077;--line:#E3E8F0;--blue:#1F5EFF;--tint:#EEF3FF;
--good:#0B7A4B;--bad:#C22F2F;--shadow:0 1px 2px rgba(15,33,71,.05),0 4px 14px rgba(15,33,71,.05)}
.block-container{padding:2.6rem 2.4rem 4rem;max-width:1320px}
h1,h2,h3,h4{color:var(--navy)!important;letter-spacing:-.01em}
[data-testid="stSidebar"]{border-right:1px solid var(--line)}
[data-testid="stSidebarNavLink"]{border-radius:8px;padding:.5rem .7rem}
[data-testid="stSidebarNavLink"] span{color:#42506A;font-weight:500}
[data-testid="stSidebarNavLink"][aria-current="page"]{background:var(--tint)}
[data-testid="stSidebarNavLink"][aria-current="page"] span{color:var(--blue);font-weight:600}
[data-testid="stHeader"]{background:transparent}
[data-testid="stCaptionContainer"],[data-testid="stCaptionContainer"] p{color:var(--muted)!important;opacity:1}
[data-testid="stWidgetLabel"] p{font-weight:500;color:var(--ink);font-size:.875rem}
.st-key-setup,.st-key-upload_broadcast,.st-key-upload_sales,[class*="st-key-card"]{background:#fff;
border:1px solid var(--line);border-radius:14px;padding:1.25rem 1.35rem;box-shadow:var(--shadow)}
[data-testid="stFileUploaderDropzone"]{background:#F8FAFF;border:1.5px dashed #B4C5EE;border-radius:12px}
[data-testid="stFileUploaderDropzone"]:hover{border-color:var(--blue);background:var(--tint)}
.cp-head{display:flex;justify-content:space-between;align-items:flex-end;gap:16px 32px;flex-wrap:wrap;margin-bottom:.4rem}
.cp-title{font-size:1.6rem;font-weight:700;color:var(--navy);letter-spacing:-.02em;line-height:1.25}
.cp-sub{color:var(--muted);font-size:.94rem;margin-top:4px;max-width:68ch}
.cp-camp{display:flex;gap:10px 28px;flex-wrap:wrap}
.cp-camp div{font-size:.94rem;font-weight:600;color:var(--navy)}
.cp-camp span{display:block;font-size:.78rem;color:var(--muted);font-weight:500}
.cp-card-title{font-size:1.02rem;font-weight:600;color:var(--navy)}
.cp-card-sub{font-size:.875rem;color:var(--muted);margin-top:2px}
.cp-kpis{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:14px}
.cp-kpi{background:#fff;border:1px solid var(--line);border-radius:14px;padding:16px 18px;box-shadow:var(--shadow);min-width:0}
.cp-kpi .l{display:flex;align-items:center;min-height:2.5em;line-height:1.25;gap:8px;font-size:.82rem;font-weight:500;color:var(--muted)}
.cp-kpi img{width:17px;height:17px;flex:none}
.cp-kpi .v{font-size:1.5rem;font-weight:700;color:var(--navy);margin-top:5px;letter-spacing:-.02em;font-variant-numeric:tabular-nums;overflow-wrap:anywhere}
.cp-kpi .n{font-size:.79rem;color:var(--muted);margin-top:3px}
.cp-kpi .good{color:var(--good)}.cp-kpi .bad{color:var(--bad)}
.cp-file{display:flex;gap:12px;align-items:center;background:#F3FAF6;border:1px solid #BFE3CF;border-radius:12px;padding:13px 15px}
.cp-file img{width:22px;height:22px;flex:none}
.cp-file b{color:var(--navy);font-weight:600;overflow-wrap:anywhere;font-size:.94rem}
.cp-file div div{color:#3F5A4C;font-size:.83rem;margin-top:1px}
.cp-file.warn{background:#FFF8EC;border-color:#F1D6A5}
.cp-list{width:100%;border-collapse:collapse;font-size:.92rem}
.cp-list td{padding:9px 0;border-bottom:1px solid var(--line);color:#42506A}
.cp-list tr:last-child td{border-bottom:0}
.cp-list td:last-child{text-align:right;font-weight:600;color:var(--navy);font-variant-numeric:tabular-nums;white-space:nowrap;padding-left:12px}
.cp-list tr.t td{font-weight:700;color:var(--navy)}
@media(max-width:1180px){.cp-kpis{grid-template-columns:repeat(3,minmax(0,1fr))}}
@media(max-width:760px){.block-container{padding:3.4rem 1rem 3rem}.cp-kpis{grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}
.cp-kpi{padding:13px}.cp-kpi .v{font-size:1.2rem}.cp-title{font-size:1.35rem}}
</style>"""


def apply() -> None:
    st.logo(str(LOGO), size="large")
    st.html(CSS)
