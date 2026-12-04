"""
theme.py - the website look: colors, fonts, cards, hero banner, and mobile layout.

THREE COLORS, each with one job, used the same way on every page:
    IVORY  #faf6ee  warm page background
    BLUE   #1f3a68  deep editorial blue: headings, buildings / data, "better / upgraded"
    CORAL  #f2694b  coral orange: highlights - the selected building, today, gas, warnings
Everything else is a lighter or darker shade of these. Grades A-E run from blue (A)
through warm gray (C) to coral (E), always shown with the letter and word.

Change the constants below to restyle the whole site (charts, cards and 3D model use them).

apply_theme() is called once in app.py and styles every page. The other functions
draw reusable HTML pieces:
    hero(...)        big banner at the top of a page
    stat_cards(...)  a row of number cards that wraps nicely on phones
    section(...)     a section heading with a small colored label above it
    legend_chips(...) small colored chips explaining colors in a picture
"""
import html

import plotly.graph_objects as go
import plotly.io as pio
import streamlit as st

# --- The three colors -------------------------------------------------------------------
IVORY = "#faf6ee"
BLUE = "#1f3a68"          # deep editorial blue
CORAL = "#f2694b"         # coral orange
# --- Shades of those colors ------------------------------------------------------------------
BLUE_LIGHT = "#8fa7cf"
BLUE_PALE = "#dbe3f1"
CORAL_LIGHT = "#f8b4a3"
CORAL_DARK = "#c4452b"
WARM_GRAY = "#b9b0a2"
SURFACE = "#fffdf8"       # cards and chart panels (a lighter ivory)
LINE = "rgba(31,58,104,0.12)"
TEXT = "#1c2433"
MUTED = "#6b6458"
REF = WARM_GRAY           # reference lines, "other" things, "today" bars
BG = IVORY

# Names used around the code base, mapped onto the three colors
NAVY = BLUE               # headings, totals
GREEN = BLUE              # "better / upgraded / after"
AMBER = CORAL             # "selected / today / gas"
COBALT, COBALT_LIGHT, LIME, MIDNIGHT = BLUE, BLUE_LIGHT, BLUE, TEXT
AQUA, ORANGE, VIOLET, INK = BLUE_LIGHT, CORAL, BLUE, TEXT
# Order for charts with several series: blue, coral, then their lighter/darker shades
CATEGORICAL = [BLUE, CORAL, BLUE_LIGHT, CORAL_LIGHT, WARM_GRAY, "#0f2140", CORAL_DARK, BLUE_PALE]
CSS = f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Fraunces:opsz,wght@9..144,600;9..144,700&display=swap');

.stApp, .stApp p, .stApp li, .stApp label, .stApp button, .stApp input, .stApp textarea,
.stApp td, .stApp th, .stApp h3, .stApp h4, .stApp h5 {{ font-family: 'Inter', sans-serif; }}
/* keep Streamlit's icon font for its icons (arrows, menu...) */
[data-testid="stIconMaterial"], .material-symbols-rounded {{ font-family: 'Material Symbols Rounded' !important; }}
h1, h2, .hero-title {{ font-family: 'Fraunces', Georgia, serif !important; letter-spacing: -0.01em; }}
h1 {{ font-weight: 700 !important; color: {BLUE}; }}
h3 {{ font-weight: 600 !important; }}
.stApp {{ background: {BG}; }}
.stMainBlockContainer, .block-container {{ max-width: 1240px; padding-top: 4.2rem; }}
header[data-testid="stHeader"] {{ background: rgba(250,246,238,.92); backdrop-filter: blur(8px);
  border-bottom: 1px solid {LINE}; }}

/* Number cards made by st.metric */
[data-testid="stMetric"] {{ background: {SURFACE}; border-radius: 16px; padding: 14px 18px !important;
  border: 1px solid {LINE} !important; box-shadow: 0 4px 16px rgba(31,58,104,.06); }}
[data-testid="stMetricValue"] {{ font-weight: 700; color: {NAVY}; }}

/* Bordered containers look like cards */
[data-testid="stVerticalBlockBorderWrapper"], div[data-testid="stVerticalBlock"][class*="border"] {{
  border-radius: 18px !important; background: {SURFACE}; box-shadow: 0 4px 16px rgba(31,58,104,.06); }}
[data-testid="stExpander"] details {{ background: {SURFACE}; border-radius: 14px; }}
div[data-testid="stAlert"] {{ border-radius: 14px; }}
/* Buttons and page links */
.stButton button, .stDownloadButton button {{ border-radius: 999px; font-weight: 600; padding: 0.45rem 1.2rem; }}
[data-testid="stPageLink"] a {{ border-radius: 999px; font-weight: 600; }}
[data-testid="stPageLink"] a:hover {{ background: rgba(242,105,75,.10); }}
[data-testid="stPageLink"] a span, [data-testid="stPageLink"] a p {{ color: {BLUE}; }}
/* Charts sit on white rounded panels */
[data-testid="stPlotlyChart"] {{ background: {SURFACE}; border-radius: 16px; padding: 6px; border: 1px solid {LINE}; }}
/* Choice chips (st.pills): wrap onto new lines instead of scrolling sideways */
[data-testid="stButtonGroup"] > div {{ flex-wrap: wrap; row-gap: 6px; overflow: visible; }}
[data-testid="stButtonGroup"] button {{ white-space: normal; height: auto; min-height: 2rem; text-align: left;
  max-width: 100%; }}
.stTabs [data-baseweb="tab"] {{ font-weight: 600; font-size: 15px; }}

/* ---- Hero banner (navy, with a blue glow) ---- */
.hero {{ position: relative; overflow: hidden; border-radius: 24px; padding: 34px 38px; margin: 0 0 22px 0;
  color: #fff; background: linear-gradient(118deg, #142a50 0%, {BLUE} 55%, #2d5291 100%);
  box-shadow: 0 14px 40px rgba(31,58,104,.22); display: flex; gap: 24px; align-items: center; }}
.hero-text {{ flex: 1 1 380px; position: relative; z-index: 1; }}
.hero-kicker {{ text-transform: uppercase; letter-spacing: .12em; font-size: 12px; font-weight: 700;
  color: {CORAL_LIGHT}; margin-bottom: 8px; }}
.hero-title {{ font-size: 40px; line-height: 1.12; font-weight: 700; margin: 0 0 10px 0; color: #fff; }}
.hero-sub {{ font-size: 17px; line-height: 1.55; color: rgba(255,255,255,.86); max-width: 640px; }}
.hero-sub b {{ color: #fff; }}
.hero-art {{ flex: 0 0 300px; position: relative; z-index: 1; }}

/* ---- Stat cards ---- */
.stat-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 14px; margin: 6px 0 18px 0; }}
.stat {{ background: {SURFACE}; border-radius: 18px; padding: 16px 18px; border: 1px solid {LINE};
  box-shadow: 0 4px 16px rgba(31,58,104,.06); position: relative; overflow: hidden; }}
.stat::before {{ content: ""; position: absolute; left: 0; top: 0; bottom: 0; width: 5px; background: var(--c); }}
.stat-icon {{ width: 38px; height: 38px; border-radius: 12px; display: flex; align-items: center; justify-content: center;
  font-size: 20px; background: color-mix(in srgb, var(--c) 13%, white); margin-bottom: 10px; }}
.stat-label {{ font-size: 13px; color: {MUTED}; font-weight: 500; }}
.stat-value {{ font-size: 26px; font-weight: 700; color: {TEXT}; line-height: 1.2; margin-top: 2px; }}
.stat-sub {{ font-size: 13px; color: {MUTED}; margin-top: 4px; }}
.stat-sub.good {{ color: {BLUE}; font-weight: 700; }}
.stat-sub.bad {{ color: {CORAL_DARK}; font-weight: 700; }}

/* ---- Section heading ---- */
.section {{ margin: 28px 0 8px 0; }}
.section-kicker {{ display: inline-block; font-size: 12px; font-weight: 700; letter-spacing: .1em; text-transform: uppercase;
  color: var(--c); background: color-mix(in srgb, var(--c) 12%, white); padding: 3px 10px; border-radius: 999px; }}
.section-title {{ font-family: 'Fraunces', Georgia, serif; font-size: 28px; font-weight: 700; color: {NAVY}; margin: 8px 0 2px 0; }}
.section-sub {{ color: {MUTED}; font-size: 15px; }}

/* ---- Legend chips ---- */
.chips {{ display: flex; flex-wrap: wrap; gap: 8px; margin: 6px 0 4px 0; }}
.chip {{ display: inline-flex; align-items: center; gap: 7px; font-size: 13px; color: {NAVY};
  background: {SURFACE}; border: 1px solid {LINE}; border-radius: 999px; padding: 4px 11px; }}
.chip i {{ width: 12px; height: 12px; border-radius: 4px; display: inline-block; background: var(--c);
  border: 1px solid rgba(31,58,104,.18); }}

/* ---- Feature cards (home page) ---- */
.feature {{ border-radius: 18px; padding: 18px; min-height: 138px; background: {SURFACE}; border: 1px solid {LINE};
  border-top: 5px solid var(--c); box-shadow: 0 4px 16px rgba(31,58,104,.06); }}
.feature h4 {{ margin: 6px 0 4px 0; font-size: 19px; color: {NAVY}; }}
.feature p {{ margin: 0; font-size: 14px; color: {MUTED}; }}

/* ---- Phones ---- */
@media (max-width: 720px) {{
  .stMainBlockContainer, .block-container {{ padding-left: 1rem; padding-right: 1rem; padding-top: 3.6rem; }}
  .hero {{ padding: 22px 20px; border-radius: 18px; flex-direction: column; align-items: flex-start; }}
  .hero-title {{ font-size: 28px; }}
  .hero-sub {{ font-size: 15px; }}
  .hero-text, .hero-art {{ flex: 0 0 auto; }}
  .hero-art {{ width: 100%; max-width: 200px; }}
  .section-title {{ font-size: 23px; }}
  .stat-grid {{ grid-template-columns: 1fr 1fr; gap: 10px; }}
  .stat {{ padding: 12px 12px 12px 16px; border-radius: 14px; }}
  .stat-icon {{ width: 28px; height: 28px; font-size: 15px; border-radius: 9px; margin-bottom: 6px; }}
  .stat-value {{ font-size: 19px; }}
  .stat-label, .stat-sub {{ font-size: 12px; }}
  h1 {{ font-size: 1.8rem !important; }}
}}
</style>
"""

# A small skyline drawing for the hero banner (pure SVG, scales with the screen)
SKYLINE_SVG = f"""
<svg viewBox="0 0 300 170" width="100%" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Office buildings">
  <rect x="0" y="160" width="300" height="10" rx="3" fill="rgba(255,255,255,.25)"/>
  <rect x="18" y="70" width="60" height="90" rx="4" fill="#ffffff"/>
  <rect x="90" y="25" width="70" height="135" rx="4" fill="{BLUE_LIGHT}"/>
  <rect x="172" y="55" width="55" height="105" rx="4" fill="#ffffff" opacity=".9"/>
  <rect x="238" y="95" width="46" height="65" rx="4" fill="{CORAL}"/>
  <g fill="{BLUE}" opacity=".75">
    <rect x="28" y="82" width="40" height="7" rx="2"/><rect x="28" y="98" width="40" height="7" rx="2"/>
    <rect x="28" y="114" width="40" height="7" rx="2"/><rect x="28" y="130" width="40" height="7" rx="2"/>
    <rect x="182" y="68" width="35" height="7" rx="2"/><rect x="182" y="84" width="35" height="7" rx="2"/>
    <rect x="182" y="100" width="35" height="7" rx="2"/><rect x="182" y="116" width="35" height="7" rx="2"/>
    <rect x="182" y="132" width="35" height="7" rx="2"/>
  </g>
  <g fill="#ffffff" opacity=".85">
    <rect x="100" y="38" width="50" height="8" rx="2"/><rect x="100" y="56" width="50" height="8" rx="2"/>
    <rect x="100" y="74" width="50" height="8" rx="2"/><rect x="100" y="92" width="50" height="8" rx="2"/>
    <rect x="100" y="110" width="50" height="8" rx="2"/><rect x="100" y="128" width="50" height="8" rx="2"/>
    <rect x="246" y="106" width="30" height="6" rx="2"/><rect x="246" y="120" width="30" height="6" rx="2"/>
    <rect x="246" y="134" width="30" height="6" rx="2"/>
  </g>
  <circle cx="262" cy="34" r="15" fill="{CORAL}"/>
</svg>
"""


def _plotly_template():
    """Light chart style used by every Plotly chart unless a chart sets its own colors."""
    t = go.layout.Template(pio.templates["plotly_white"])
    t.layout.update(
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", colorway=CATEGORICAL,
        font=dict(family="Inter, sans-serif", color=TEXT),
        xaxis=dict(gridcolor="#ece5d8", zerolinecolor="#ece5d8"),
        yaxis=dict(gridcolor="#ece5d8", zerolinecolor="#ece5d8"),
    )
    return t


def apply_theme():
    pio.templates["site"] = _plotly_template()
    pio.templates.default = "site"
    st.markdown(CSS, unsafe_allow_html=True)


def hero(title, subtitle, kicker="", art=SKYLINE_SVG):
    """Big banner at the top of a page. title/subtitle may contain simple HTML (<b>)."""
    st.markdown(
        f"""<div class="hero"><div class="hero-text">
        {f'<div class="hero-kicker">{html.escape(kicker)}</div>' if kicker else ''}
        <div class="hero-title">{title}</div><div class="hero-sub">{subtitle}</div></div>
        {f'<div class="hero-art">{art}</div>' if art else ''}</div>""",
        unsafe_allow_html=True)


def stat_cards(cards):
    """cards: list of dicts with keys icon, label, value, and optional sub, tone ("good"/"bad"), color."""
    palette = [BLUE, CORAL, BLUE_LIGHT, CORAL_LIGHT]
    items = []
    for n, c in enumerate([c for c in cards if c]):  # None entries are skipped
        color = c.get("color") or palette[n % len(palette)]
        sub = c.get("sub")
        sub_html = f'<div class="stat-sub {c.get("tone", "")}">{sub}</div>' if sub else ""
        items.append(f'<div class="stat" style="--c:{color}"><div class="stat-icon">{c["icon"]}</div>'
                     f'<div class="stat-label">{c["label"]}</div><div class="stat-value">{c["value"]}</div>'
                     f'{sub_html}</div>')
    st.markdown(f'<div class="stat-grid">{"".join(items)}</div>', unsafe_allow_html=True)


def section(title, subtitle="", kicker="", color=BLUE):
    st.markdown(
        f"""<div class="section" style="--c:{color}">
        {f'<span class="section-kicker">{html.escape(kicker)}</span>' if kicker else ''}
        <div class="section-title">{html.escape(title)}</div>
        {f'<div class="section-sub">{subtitle}</div>' if subtitle else ''}</div>""",
        unsafe_allow_html=True)


def legend_chips(items):
    """items: list of (color, text)."""
    chips = "".join(f'<span class="chip" style="--c:{c}"><i></i>{html.escape(t)}</span>' for c, t in items)
    st.markdown(f'<div class="chips">{chips}</div>', unsafe_allow_html=True)


def feature_card(icon, title, text, color):
    """A white card with a colored top edge (home page shortcuts)."""
    st.markdown(
        f"""<div class="feature" style="--c:{color}">
        <div style="font-size:28px">{icon}</div><h4>{html.escape(title)}</h4><p>{html.escape(text)}</p></div>""",
        unsafe_allow_html=True)
