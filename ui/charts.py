"""Plotly charts. One blue for data, grey for context; categories are named on the axis."""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from roi.engine import Analysis
from roi.formatting import group_indian, inr, pct

BLUE, GREY, RED, INK, MUTED, GRID = "#1F5EFF", "#CBD5E4", "#C22F2F", "#0F2147", "#526077", "#EDF1F7"


def _show(fig: go.Figure, key: str, height: int) -> None:
    fig.update_layout(
        height=height, margin=dict(l=8, r=8, t=8, b=8), paper_bgcolor="white", plot_bgcolor="white",
        font=dict(family="Inter, sans-serif", color=INK, size=13), showlegend=False, bargap=0.4,
        hoverlabel=dict(bgcolor=INK, font=dict(color="white", family="Inter, sans-serif", size=13), bordercolor=INK))
    st.plotly_chart(fig, key=key, width="stretch", theme=None, config={"displayModeBar": False, "responsive": True})


def _bars(labels: list[str], values: list[float], texts: list[str], hover: list[str], key: str,
          colors: list[str] | str = BLUE, height: int = 280) -> None:
    top, low = max(max(values, default=0), 0), min(min(values, default=0), 0)
    span = (top - low) or 1
    fig = go.Figure(go.Bar(x=values, y=labels, orientation="h", marker=dict(color=colors, cornerradius=4), text=texts,
                           textposition="outside", cliponaxis=False, hovertext=hover, hoverinfo="text",
                           textfont=dict(color=INK, size=13)))
    fig.update_xaxes(visible=False, range=[low - span * (.3 if low else 0), top + span * .5])
    fig.update_yaxes(autorange="reversed", automargin=True, tickfont=dict(color=INK, size=13), ticks="", showgrid=False,
                     type="category", ticklabelstandoff=8)
    _show(fig, key, height)


def funnel(a: Analysis) -> None:
    steps = [("Broadcast records", a.broadcast_records), ("Unique students reached", a.broadcast_unique),
             ("Matching students", a.matched_students), ("Purchasing students", a.purchasing_students)]
    base = a.broadcast_unique or 1
    share = ["" if i == 0 else f" ({pct(v / base * 100, 2 if v / base < .1 else 0)})" for i, (_, v) in enumerate(steps)]
    share[1] = ""
    _bars([s for s, _ in steps], [v for _, v in steps], [group_indian(v) + p for (_, v), p in zip(steps, share)],
          [f"{s}: {group_indian(v)}" for s, v in steps], "funnel")


def money(a: Analysis) -> None:
    steps = [("Gross revenue", a.gross_revenue), ("Campaign cost", a.campaign_cost),
             ("Platform deductions", a.total_deductions), ("Net revenue", a.net_revenue)]
    colors = [BLUE, GREY, GREY, BLUE if a.net_revenue >= 0 else RED]
    _bars([s for s, _ in steps], [v for _, v in steps], [inr(v) for _, v in steps],
          [f"{s}: {inr(v, 2)}" for s, v in steps], "money", colors)


def courses(a: Analysis, limit: int = 10) -> None:
    c = a.courses
    shown = c.head(limit)
    labels = [str(n) for n in shown["Course"]]
    values, students = shown["Revenue"].tolist(), shown["Students"].tolist()
    if len(c) > limit:
        rest = c.iloc[limit:]
        labels.append(f"{len(rest)} other courses")
        values.append(rest["Revenue"].sum())
        students.append(None)
    short, used = [], set()
    for name in labels:
        s = name if len(name) <= 30 else name[:28] + "…"
        while s in used:  # keep shortened names distinct, or Plotly stacks their bars
            s += "\u200b"
        used.add(s)
        short.append(s)
    hover = [f"{n}<br>{inr(v)}" + (f"<br>{s} students" if s is not None else "")
             for n, v, s in zip([x.replace("<", "&lt;") for x in labels], values, students)]
    _bars([s.replace("<", "&lt;") for s in short], values, [inr(v) for v in values], hover, "courses",
          height=max(220, 38 * len(labels) + 40))


def daily(a: Analysis) -> None:
    d = a.daily
    days = pd.date_range(d["Date"].min(), d["Date"].max())
    if len(days) <= 366:
        d = d.set_index("Date").reindex(days, fill_value=0.0).rename_axis("Date").reset_index()
    fig = go.Figure(go.Bar(x=d["Date"], y=d["Revenue"], marker=dict(color=BLUE, cornerradius=4),
                           hovertext=[f"{x:%d %b %Y}<br>{inr(v)}" for x, v in zip(d["Date"], d["Revenue"])],
                           hoverinfo="text"))
    fig.update_yaxes(gridcolor=GRID, zerolinecolor=GRID, tickprefix="₹", tickformat=",.0f", automargin=True, ticklabelstandoff=6,
                     tickfont=dict(color=MUTED), nticks=5)
    fig.update_xaxes(showgrid=False, tickfont=dict(color=MUTED), tickformat="%d %b", nticks=8, automargin=True)
    if len(d) <= 8:
        fig.update_xaxes(tickvals=d["Date"])
    _show(fig, "daily", 280)


def buyers(a: Analysis) -> None:
    no = a.broadcast_unique - a.purchasing_students
    labels, values = ["Purchased", "Did not purchase"], [a.purchasing_students, no]
    fig = go.Figure(go.Pie(labels=labels, values=values, hole=.72, sort=False, rotation=0, direction="clockwise",
                           marker=dict(colors=[BLUE, GREY], line=dict(color="white", width=2)), textinfo="none",
                           hovertemplate="%{label}: %{value:,}<extra></extra>"))
    fig.add_annotation(text=f"<b style='font-size:24px'>{pct(a.conversion_rate)}</b><br>converted", showarrow=False,
                       font=dict(color=INK, size=13))
    _show(fig, "buyers", 210)
    st.html('<div style="display:flex;gap:6px 22px;justify-content:center;flex-wrap:wrap;font-size:.86rem;color:#1E293B">'
            + "".join(f'<span><span style="display:inline-block;width:10px;height:10px;border-radius:3px;background:{c};'
                      f'margin-right:7px"></span>{l}: <b>{group_indian(v)}</b></span>'
                      for l, v, c in zip(labels, values, [BLUE, GREY])) + "</div>")
