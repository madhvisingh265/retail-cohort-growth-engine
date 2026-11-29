"""
Shared presentation helpers.

Design intent: a business-stakeholder dashboard, not a chart gallery. One
accent colour, one muted colour, sequential ramp only where magnitude is the
message. No decorative cards, no gauge dials, no rainbow categoricals.
"""
from __future__ import annotations

import plotly.graph_objects as go
import plotly.io as pio

INK = "#1F2933"
MUTED = "#8C98A4"
ACCENT = "#1F6FB2"
ACCENT_LIGHT = "#A8C6E0"
POSITIVE = "#2E7D57"
NEGATIVE = "#B23A2E"
GRID = "#E4E8EC"
SEQUENTIAL = ["#F2F6FA", "#D6E4F0", "#A8C6E0", "#6FA3CC", "#3F80B5", "#1F6FB2", "#14507F"]

_template = go.layout.Template()
_template.layout = go.Layout(
    font=dict(family="Inter, Segoe UI, Helvetica, Arial, sans-serif", size=13, color=INK),
    paper_bgcolor="white",
    plot_bgcolor="white",
    colorway=[ACCENT, MUTED, POSITIVE, NEGATIVE, ACCENT_LIGHT],
    margin=dict(l=60, r=24, t=48, b=48),
    xaxis=dict(showgrid=False, linecolor=GRID, ticks="outside", tickcolor=GRID),
    yaxis=dict(showgrid=True, gridcolor=GRID, zerolinecolor=GRID, linecolor="white"),
    legend=dict(orientation="h", yanchor="bottom", y=1.0, xanchor="left", x=0,
                bgcolor="rgba(0,0,0,0)", title=None),
    hoverlabel=dict(bgcolor="white", font_size=12, bordercolor=GRID),
)
pio.templates["growth"] = _template
pio.templates.default = "growth"

CSS = """
<style>
  .block-container {padding-top: 2.2rem; max-width: 1280px;}
  h1 {font-size: 1.6rem !important; font-weight: 650; letter-spacing: -0.01em;}
  h2 {font-size: 1.15rem !important; font-weight: 620; margin-top: 1.6rem;}
  h3 {font-size: 0.98rem !important; font-weight: 600; color: #3E4C59;}
  [data-testid="stMetricValue"] {font-size: 1.45rem; font-weight: 640;}
  [data-testid="stMetricLabel"] {color:#616E7C; font-size:0.78rem;
      text-transform:uppercase; letter-spacing:0.04em;}
  .caveat {background:#FBF8F1; border-left:3px solid #C9A227; padding:0.75rem 1rem;
      font-size:0.86rem; color:#3E4C59; margin:0.5rem 0 1.1rem 0;}
  .defn {background:#F7F9FB; border-left:3px solid #A8C6E0; padding:0.7rem 1rem;
      font-size:0.85rem; color:#3E4C59; margin:0.4rem 0 1rem 0;}
  .stDataFrame {font-size: 0.86rem;}
  footer {visibility:hidden;}
</style>
"""


def gbp(x: float, dp: int = 0) -> str:
    return f"£{x:,.{dp}f}"


def caveat(text: str) -> str:
    return f'<div class="caveat">{text}</div>'


def definition(text: str) -> str:
    return f'<div class="defn">{text}</div>'
