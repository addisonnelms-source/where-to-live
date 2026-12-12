"""Shared data, scoring, and styling for the Where to Live website.

Everything the pages need lives here, so the numbers on the ranking page, the
compare page, the charts, and the methodology page all come from one function
(compute) and cannot disagree with each other.
"""
import io
import wave
from pathlib import Path

import numpy as np
import pandas as pd
import streamlit as st

import rentbuy

DATA_DIR = Path(__file__).parent / "data"  # relative to this file, never a laptop path
MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]

# Fixed colour per factor (validated categorical order), so a factor keeps its colour on every chart.
# Banknote palette, in fixed order: bill green, gold, teal, lime, copper, ink blue, treasury-seal red, violet.
COLORS = ["#0b7a3e", "#d9a400", "#1f9fb0", "#8cc63f", "#c4671b", "#3a5fc4", "#b8323f", "#7b5ea7"]
GOLD_DARK = "#8a6d0b"  # gold that is readable as text on cream (contrast 4.5+)
CREAM, MINT = "#f7f4e6", "#e7efdc"
BLUE_RAMP = ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"]
# One-hue green ramp, light to dark, in even perceptual steps. Used for every "fit score" colour scale.
GREEN_RAMP = ["#dcf3e0", "#b4e3bf", "#86cf9b", "#55b676", "#2f9a58", "#1b7a43", "#115e33", "#0b4426"]
GREEN_MARK = GREEN_RAMP[1:]  # for dots on a white background, skip the palest step so low scores stay visible

ANSWERS = {0: "Doesn't matter", 1: "Slightly", 2: "Moderately", 3: "Very much", 4: "Essential"}

# One entry per factor. "col" is the column of the computed table that holds the factor's value.
FACTORS = [
    dict(key="real_salary", label="Real salary", col="real_salary", direction="higher",
         unit="$ per year", axis="Real salary ($ per year)",
         what="The state salary figure in the county table divided by the state cost-of-living index (100 = no adjustment).",
         source="FDA I course data repository (github.com/canpacheco/fda-data), student/counties.csv: state salary and cost-of-living index",
         date="pulled Oct 22, 2026", origin="County table",
         question="How much does your paycheck's real purchasing power matter?"),
    dict(key="price_to_income", label="Home price vs. salary", col="price_to_income", direction="lower",
         unit="x salary", axis="Home price ÷ salary (ratio)",
         what="Typical county home value divided by the state salary figure: how many years of salary a home costs.",
         source="FDA I course data repository (github.com/canpacheco/fda-data), student/counties.csv: Zillow Home Value Index home values divided by state salary",
         date="home values Dec 2025; table pulled Oct 22, 2026", origin="County table",
         question="How much does it matter that homes are cheap compared with pay?"),
    dict(key="cost_of_living", label="Cost of living", col="cost_of_living", direction="lower",
         unit="index", axis="Cost of living (index, higher = pricier)",
         what="State cost-of-living index; a higher number means everyday life costs more.",
         source="FDA I course data repository (github.com/canpacheco/fda-data), student/counties.csv: state cost-of-living index",
         date="pulled Oct 22, 2026", origin="County table",
         question="How much does a low everyday cost of living matter?"),
    dict(key="rent", label="Rent", col="rent", direction="lower",
         unit="$ per month", axis="Typical rent ($ per month)",
         what="Zillow Observed Rent Index: typical monthly rent in the county in September 2026.",
         source="Zillow Research, Observed Rent Index (ZORI), county level",
         date="September 2026", origin="New source (joined by county code)",
         question="How much does low rent matter?"),
    dict(key="job_outlook", label="Job outlook", col="job_outlook", direction="higher",
         unit="% change", axis="Employed residents, change 2018 to 2023 (%)",
         what="Percent change in the number of employed residents between 2018 and 2023.",
         source="USDA Economic Research Service, Unemployment and Median Household Income file (BLS LAUS data)",
         date="2018 to 2023, file as of Jan 31, 2025", origin="New source (joined by county code)",
         question="How much does a growing job market matter?"),
    dict(key="weather", label="Comfortable weather", col="comfy_months", direction="higher",
         unit="months of 12", axis="Comfortable months (out of 12)",
         what="Number of calendar months whose average temperature falls inside your comfortable range.",
         source="NOAA NCEI, nClimDiv monthly county average temperature",
         date="2015 to 2024 (file version 2026-12-07)", origin="New source (joined by county code)",
         question="How much does comfortable weather matter?"),
    dict(key="family", label="Close to family", col="family_miles", direction="lower",
         unit="miles", axis="Distance to your family (miles)",
         what="Straight-line distance from the county centre to the county where your family lives.",
         source="U.S. Census Bureau, 2025 Gazetteer of counties (centre points)",
         date="2025", origin="New source (joined by county code)",
         question="How much does living near your family matter?"),
    dict(key="disasters", label="Low disaster risk", col="disasters", direction="lower",
         unit="declarations", axis="Federal disaster declarations since 2015 (count)",
         what="Number of FEMA disaster declarations covering the county since Jan 2015 (COVID-19 excluded).",
         source="FEMA, OpenFEMA Disaster Declarations Summaries",
         date="Jan 2015 to Oct 2026", origin="New source (joined by county code)",
         question="How much does a low risk of federal disasters matter?"),
]
for i, f in enumerate(FACTORS):
    f["color"] = COLORS[i]
FKEYS = [f["key"] for f in FACTORS]
FBY = {f["key"]: f for f in FACTORS}
DEFAULT_POINTS = {k: 2 for k in FKEYS} | {"family": 0}  # family needs a county, so it starts at 0

# Dealbreakers: hard limits. A county that breaks one is left out of the ranking, whatever its score.
# op "max": the value must be at most the limit; "min": at least the limit.
DEALBREAKERS = [
    dict(key="rent", op="max", default=1500, step=50, min=0, max=6000, text="Rent is at most ($ per month)", short="rent at most ${:,.0f} per month"),
    dict(key="price_to_income", op="max", default=5.0, step=0.5, min=0.0, max=20.0, text="Home price is at most this many times salary", short="home price at most {:.1f}x salary"),
    dict(key="cost_of_living", op="max", default=100, step=1, min=80, max=120, text="Cost-of-living index is at most", short="cost of living index at most {:.0f}"),
    dict(key="real_salary", op="min", default=85000, step=1000, min=50000, max=130000, text="Real salary is at least ($ per year)", short="real salary at least ${:,.0f} per year"),
    dict(key="job_outlook", op="min", default=0.0, step=1.0, min=-15.0, max=40.0, text="Job growth 2018 to 2023 is at least (%)", short="job growth at least {:.1f}%"),
    dict(key="weather", op="min", default=6, step=1, min=0, max=12, text="At least this many comfortable months (of 12)", short="at least {:.0f} comfortable months"),
    dict(key="family", op="max", default=300, step=25, min=0, max=3000, text="Within this many miles of my family", short="within {:,.0f} miles of family"),
    dict(key="disasters", op="max", default=10, step=1, min=0, max=40, text="At most this many federal disaster declarations since 2015", short="at most {:.0f} disaster declarations since 2015"),
]
DBY = {d["key"]: d for d in DEALBREAKERS}


@st.cache_data(show_spinner=False)
def load_data():
    """County factors plus the ten-year average temperature of each calendar month."""
    d = pd.read_csv(DATA_DIR / "county_factors.csv", dtype={"fips": str})
    t = pd.read_csv(DATA_DIR / "county_monthly_temp.csv", dtype={"fips": str})
    return d.merge(t, on="fips", how="left")


@st.cache_data(show_spinner=False)
def load_mortgage():
    """Weekly 30-year fixed mortgage rate (FRED MORTGAGE30US), 2016 onward."""
    return pd.read_csv(DATA_DIR / "mortgage_rate.csv", parse_dates=["date"])


def latest_rate():
    m = load_mortgage()
    return float(m.rate.iloc[-1]), m.date.iloc[-1]


def default_assumptions():
    return {k: v for k, v in rentbuy.Assumptions(rate=latest_rate()[0]).__dict__.items()}


def haversine_miles(lat1, lon1, lat2, lon2):
    """Straight-line (great-circle) distance in miles."""
    p1, p2 = np.radians(lat1), np.radians(lat2)
    a = np.sin((p2 - p1) / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(np.radians(lon2 - lon1) / 2) ** 2
    return 3958.8 * 2 * np.arcsin(np.sqrt(a))


def init_state():
    ss = st.session_state
    ss.setdefault("mode", "Take the quiz")
    ss.setdefault("points", dict(DEFAULT_POINTS))  # the points that become the weights (always in sync with the answers)
    ss.setdefault("quiz_ans", dict(DEFAULT_POINTS))  # quiz answers, 0 to 4
    ss.setdefault("slider_pts", {k: (0 if k == "family" else 5) for k in FKEYS})  # slider points, 0 to 10
    ss.setdefault("t_low", 55)
    ss.setdefault("t_high", 80)
    ss.setdefault("family_fips", None)
    ss.setdefault("fam_state_sel", None)
    ss.setdefault("db_on", {d["key"]: False for d in DEALBREAKERS})  # which dealbreakers are switched on
    ss.setdefault("db_val", {d["key"]: d["default"] for d in DEALBREAKERS})  # their limits
    ss.setdefault("db_states", [])  # states the visitor never wants
    ss.setdefault("rb", default_assumptions())  # rent vs. buy assumptions
    ss.setdefault("rb_fips", None)
    ss.setdefault("cmp_a", None)  # FIPS codes of the two counties on the Compare page
    ss.setdefault("cmp_b", None)
    ss.setdefault("answered", False)
    ss.setdefault("celebrated", False)
    ss.setdefault("sound_on", True)


def _best_in_state(state):
    """The best-ranked county of a state (or its first county alphabetically if none is ranked)."""
    sub = compute()
    sub = sub[sub.state == state]
    ranked = sub[sub.eligible]
    return (ranked if len(ranked) else sub.sort_values("county")).fips.iloc[0]


def _picker_state_changed(key):
    ss = st.session_state
    ss[key] = _best_in_state(ss[key + "_state"])


def _picker_county_changed(key):
    ss = st.session_state
    ss[key] = ss[key + "_county"]


def county_picker(res, key):
    """State box, then a short county box (shows each county's rank). The choice is kept in session_state[key]."""
    ss = st.session_state
    fips = ss[key]
    state = res.loc[fips, "state"]
    sub = res[res.state == state].sort_values("county")
    names = {f: (f"{r['county']} (rank {int(r['rank'])})" if r.eligible else f"{r['county']} (not ranked)") for f, r in sub.iterrows()}
    ss[key + "_state"], ss[key + "_county"] = state, fips  # the boxes are views of the stored choice
    c1, c2 = st.columns([1, 3])
    c1.selectbox("State", sorted(res.state.unique()), key=key + "_state", on_change=_picker_state_changed, args=(key,))
    c2.selectbox("County (type to search)", list(names), key=key + "_county", format_func=lambda f, n=names: n[f],
                 on_change=_picker_county_changed, args=(key,))


def active_dealbreakers():
    """The switched-on limits as a hashable tuple of (factor, op, limit)."""
    ss = st.session_state
    return tuple((d["key"], d["op"], float(ss.db_val[d["key"]])) for d in DEALBREAKERS if ss.db_on[d["key"]])


def needs_family():
    ss = st.session_state
    return ss.points["family"] > 0 or ss.db_on["family"]


def dealbreaker_summary():
    """Plain-language list of the dealbreakers that are on."""
    ss = st.session_state
    out = [DBY[k]["short"].format(v) for k, _, v in active_dealbreakers()]
    if ss.db_states:
        out.append("not in " + ", ".join(sorted(ss.db_states)))
    return out


def readiness():
    """None if the answers can be scored; otherwise a plain sentence saying what is missing."""
    ss = st.session_state
    if sum(ss.points.values()) == 0:
        return "Every factor is set to 0, so there is nothing to rank yet. Give at least one factor some importance on the first page."
    if needs_family() and not ss.family_fips:
        return ("You said living near family matters (or set a distance-to-family dealbreaker), so choose your family's state and "
                "county on the first page. Until then the ranking cannot measure distance.")
    if (active_dealbreakers() or ss.db_states) and not compute().eligible.any():
        return "Your dealbreakers remove every county. Loosen or switch off one of them on the first page."
    return None


def require_ready():
    """Pages call this first; it shows the reason and returns False when there is nothing to show."""
    msg = readiness()
    if msg:
        st.warning(msg)
    return msg is None


@st.cache_resource(show_spinner=False)
def cha_ching_wav():
    """A cash-register 'cha-ching' made in memory (no sound file needed).

    'Cha' = two quick bursts of filtered noise (the drawer mechanism) with a low thunk.
    'Ching' = a bright bell: a handful of inharmonic partials (the ratios of a struck metal bell) that ring out.
    """
    rate = 44100
    n = int(rate * 1.5)
    t = np.arange(n) / rate
    rng = np.random.default_rng(7)  # fixed seed: the same sound every time
    y = np.zeros(n)

    def after(start):
        return np.clip(t - start, 0, None), (t >= start)

    # cha: two ratchet clicks (noise, brightened by differencing) plus a short low thunk
    noise = np.diff(rng.standard_normal(n + 1))
    for start, level in ((0.00, 1.0), (0.055, 0.8)):
        dt, on = after(start)
        y += level * 0.55 * noise * np.exp(-70 * dt) * on * (1 - np.exp(-2000 * dt))
    dt, on = after(0.0)
    y += 0.5 * np.sin(2 * np.pi * 110 * t) * np.exp(-30 * dt) * on

    # ching: struck bell, partial ratios of a metal bell, higher partials die away faster
    base, start = 1568.0, 0.14
    dt, on = after(start)
    for ratio, amp, decay in ((1.0, 1.0, 3.2), (2.76, 0.6, 4.5), (5.4, 0.35, 7.0), (8.93, 0.18, 11.0)):
        y += 0.8 * amp * np.sin(2 * np.pi * base * ratio * t) * np.exp(-decay * dt) * on * (1 - np.exp(-3000 * dt))

    y = y / np.abs(y).max() * 0.6 * 32767
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate); w.writeframes(y.astype(np.int16).tobytes())
    return buf.getvalue()


def weights_from_points(points):
    """Weight = a factor's points divided by the total points. Weights add up to 100%."""
    total = sum(points.values())
    return {k: (points[k] / total if total else 0.0) for k in points}


def percentile_scores(values, direction):
    """0 to 100 per county; the best county scores 100 and the worst 0. Ties share the average rank."""
    goodness = values if direction == "higher" else -values
    n = int(goodness.notna().sum())
    return (goodness.rank(method="average") - 1) / (n - 1) * 100


@st.cache_data(show_spinner=False)
def _compute(points_t, t_low, t_high, family_fips, dbs=(), bad_states=()):
    points = dict(points_t)
    df = load_data().copy()
    months = df[MONTHS]
    df["comfy_months"] = ((months >= t_low) & (months <= t_high)).sum(axis=1).where(months.notna().all(axis=1))
    if family_fips:
        fam = df.loc[df.fips == family_fips].iloc[0]
        df["family_miles"] = haversine_miles(fam.lat, fam.lon, df.lat, df.lon).round(0)
        df.loc[df.fips == family_fips, "family_miles"] = 0.0
    else:
        df["family_miles"] = np.nan
    weights = weights_from_points(points)
    active = [k for k in FKEYS if points[k] > 0]
    for f in FACTORS:
        df["score_" + f["key"]] = percentile_scores(df[f["col"]], f["direction"])
    has_values = df[[FBY[k]["col"] for k in active]].notna().all(axis=1) if active else pd.Series(False, index=df.index)
    # Dealbreakers only remove counties from the ranking; they never change a percentile score or a weight.
    ok = pd.Series(True, index=df.index)
    fails = pd.Series("", index=df.index)
    for k, op, limit in dbs:
        col = FBY[k]["col"]
        passes = ((df[col] <= limit) if op == "max" else (df[col] >= limit)).fillna(False)  # blank value fails: it cannot be checked
        fails = fails.where(passes, fails + DBY[k]["short"].format(limit) + "; ")
        ok &= passes
    if bad_states:
        in_bad = df["state"].isin(bad_states)
        fails = fails.where(~in_bad, fails + "state is on your avoid list; ")
        ok &= ~in_bad
    df["values_ok"] = has_values  # has a value for every factor with weight above 0
    df["db_ok"] = ok
    df["db_fail"] = fails.str.rstrip("; ")
    df["eligible"] = has_values & ok
    for k in FKEYS:
        df["part_" + k] = df["score_" + k] * weights[k]  # points this factor adds to the fit score
    df["fit"] = df[["part_" + k for k in active]].sum(axis=1).where(df.eligible)
    df = df.sort_values(["fit", "label"], ascending=[False, True], na_position="last").reset_index(drop=True)
    df["rank"] = np.where(df.eligible, np.arange(1, len(df) + 1), np.nan)
    return df


def compute():
    """Score every county with the visitor's current answers (stored in session_state)."""
    ss = st.session_state
    return _compute(tuple(sorted(ss.points.items())), ss.t_low, ss.t_high, ss.family_fips,
                    active_dealbreakers(), tuple(sorted(ss.db_states)))


def fmt_value(key, v):
    if v is None or pd.isna(v):
        return "blank"
    return {
        "real_salary": f"${v:,.0f}", "price_to_income": f"{v:.1f}x", "cost_of_living": f"{v:.0f}",
        "rent": f"${v:,.0f}", "job_outlook": f"{v:+.1f}%", "weather": f"{v:.0f} of 12",
        "family": f"{v:,.0f} mi", "disasters": f"{v:.0f}",
    }[key]


def missing_reason(row):
    """Names the factors (with weight above 0) that are blank for a county."""
    pts = st.session_state.points
    return [FBY[k]["label"] for k in FKEYS if pts[k] > 0 and pd.isna(row[FBY[k]["col"]])]


def exclusion_reason(row):
    """Why a county is not ranked: blank values, or the dealbreakers it breaks."""
    parts = []
    blanks = missing_reason(row)
    if blanks:
        parts.append("blank value for " + ", ".join(blanks))
    if not row["db_ok"]:
        parts.append("breaks your dealbreaker: " + row["db_fail"])
    return "; ".join(parts)


def plot_layout(fig, height=420, legend=False):
    fig.update_layout(
        height=height, margin=dict(l=10, r=10, t=50, b=10), plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)", font=dict(family="Inter, sans-serif", color="#14261b", size=13),
        title=dict(font=dict(family="Fraunces, serif", size=18, color="#0b4426")), showlegend=legend,
        hoverlabel=dict(font_size=13),
    )
    fig.update_xaxes(gridcolor="#dfe3cf", zeroline=False)
    fig.update_yaxes(gridcolor="#dfe3cf", zeroline=False)
    return fig


CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Fraunces:opsz,wght@9..144,600;9..144,700&family=Inter:wght@400;500;600&display=swap');
:root { --green-900:#0a3d24; --green-800:#0b4426; --green-700:#115e33; --green-600:#1b7a43; --bill:#2f6b3c; --gold:#c9a227; --gold-soft:#f2c94c;
        --ink:#14261b; --cream:#f7f4e6; --mint:#e7efdc; --rule:#cfd8b8; }
html, body, .stApp, .stApp :is(p, li, label, div, a, button, input, textarea, td, th, span):not([data-testid="stIconMaterial"]):not([class*="material"]) { font-family: 'Inter', sans-serif; }
h1, h2, h3, .hero-title, .pick-name { font-family: 'Fraunces', serif !important; letter-spacing: -0.01em; }
h1 { color: var(--green-800); border-bottom: 3px double var(--gold); padding-bottom: .35rem; }
h2, h3 { color: var(--green-800); }
h2::after { content: ""; display: block; width: 3.2rem; height: 3px; background: var(--gold); margin-top: .3rem; border-radius: 2px; }
.block-container { padding-top: 2rem; max-width: 1150px; }
section[data-testid="stSidebar"] { border-right: 3px double var(--gold); }
section[data-testid="stSidebar"] { background-image: repeating-linear-gradient(135deg, rgba(27,122,67,.05) 0 2px, transparent 2px 9px); }

/* big numbers read like figures on a bill */
[data-testid="stMetricValue"] { font-family: 'Fraunces', serif !important; color: var(--green-700); }
[data-testid="stMetricLabel"] p { color: #4a5c50; text-transform: uppercase; letter-spacing: .05em; font-size: .75rem; font-weight: 600; }
/* buttons: green with a gold edge on hover */
.stButton > button, .stDownloadButton > button { border: 1px solid #9db58a; border-radius: 10px; transition: all .15s; }
.stButton > button:hover, .stDownloadButton > button:hover { border-color: var(--gold); color: var(--green-800); box-shadow: 0 0 0 2px rgba(201,162,39,.35); }
.stButton > button[kind="primary"] { background: var(--green-600); color: #fff; border-color: var(--green-700); }
.stButton > button[kind="primary"]:hover { background: var(--green-700); color: #fff; }
/* notices: info boxes become money-green, success stays green; warnings keep their own colour */
div[data-testid="stAlert"]:has([data-testid="stAlertContentInfo"]) { background: var(--mint); border-left: 4px solid var(--green-600); }
div[data-testid="stAlert"]:has([data-testid="stAlertContentInfo"]) * { color: var(--ink); }
div[data-testid="stAlert"]:has([data-testid="stAlertContentSuccess"]) { background: #dcf0d6; border-left: 4px solid var(--green-700); }
div[data-testid="stExpander"] details { border-color: var(--rule); background: rgba(255,255,255,.45); }

/* hero banner: a banknote. Dollar-bill green, engraved ring pattern, double border, gold rule, dollar-sign watermark */
.hero { background:
    repeating-radial-gradient(circle at 82% 38%, rgba(255,255,255,.07) 0 2px, transparent 2px 11px),
    linear-gradient(120deg, #1c4a2a 0%, var(--bill) 55%, #3f8350 100%);
  color: #fff; border-radius: 16px 16px 0 0; padding: 1.5rem 2.2rem 1.9rem; border-bottom: 4px solid var(--gold);
  animation: rise .7s ease both; position: relative; overflow: hidden; box-shadow: inset 0 0 0 3px rgba(247,244,230,.55), inset 0 0 0 7px rgba(201,162,39,.55); }
.hero > * { position: relative; }
.hero::before { content: "$"; position: absolute; right: 2.4rem; top: -2.2rem; font-family: 'Fraunces', serif; font-weight: 700;
  font-size: 15rem; line-height: 1; color: rgba(247, 244, 230, .16); pointer-events: none; animation: float 8s ease-in-out infinite; }
.hero-eyebrow { font-size: .72rem; letter-spacing: .28em; text-transform: uppercase; color: var(--gold-soft); font-weight: 600; margin: .6rem 0 .5rem 0; }
.hero-title { font-size: 2.3rem; line-height: 1.15; margin: 0 0 .5rem 0; color: #fff; }
.hero p { font-size: 1.05rem; margin: 0; max-width: 46rem; opacity: .96; }

/* stock-ticker strip of the visitor's best matches */
.ticker { background: #0d2a18; color: #eaf3e2; overflow: hidden; white-space: nowrap; border-radius: 0 0 16px 16px;
  margin-bottom: 1.4rem; padding: .55rem 0; font-family: ui-monospace, 'SF Mono', Menlo, monospace; font-size: .9rem; }
.ticker-track { display: inline-block; padding-left: 100%; animation: tick 55s linear infinite; }
.ticker:hover .ticker-track { animation-play-state: paused; }
.ticker .up { color: #8be3a3; font-weight: 600; } .ticker .sep { color: var(--gold-soft); padding: 0 1.2rem; }
.ticker .px { color: var(--gold-soft); font-weight: 600; }

/* match cards look like bills: cream paper, double green border, gold top rule */
.pick { border: 3px double #6f9a76; border-top: 5px solid var(--gold); background: var(--cream); border-radius: 12px; padding: 1.1rem 1.3rem;
  animation: pop .6s ease both; transition: transform .2s, box-shadow .2s; height: 100%; position: relative; overflow: hidden; }
.pick::after { content: "$"; position: absolute; right: .6rem; bottom: -1.2rem; font-family: 'Fraunces', serif; font-weight: 700; font-size: 6rem;
  color: rgba(27, 122, 67, .10); pointer-events: none; }
.pick:hover { transform: translateY(-4px); box-shadow: 0 10px 24px rgba(17, 94, 51, .22); }
.pick .rank { color: var(--gold-text, #8a6d0b); font-weight: 600; font-size: .85rem; letter-spacing: .1em; text-transform: uppercase; }
.pick-name { font-size: 1.35rem; font-weight: 700; margin: .15rem 0; color: var(--green-900); }
.pick .meta { color: #4a5c50; font-size: .9rem; }
.pick .score { font-size: 2.1rem; font-weight: 600; color: var(--green-700); font-family: 'Fraunces', serif; }
.pick:nth-child(2) { animation-delay: .12s; }
@keyframes rise { from { opacity: 0; transform: translateY(14px); } to { opacity: 1; transform: none; } }
@keyframes pop { from { opacity: 0; transform: scale(.94); } to { opacity: 1; transform: none; } }
@keyframes float { 0%,100% { transform: translateY(0); } 50% { transform: translateY(18px); } }
@keyframes tick { from { transform: translateX(0); } to { transform: translateX(-100%); } }
@media (prefers-reduced-motion: reduce) { .hero, .hero::before, .pick, .ticker-track { animation: none !important; } }
.wrow { display: flex; align-items: center; gap: .5rem; font-size: .85rem; margin: .2rem 0; }
.wrow .name { width: 7.6rem; } .wrow .bar { flex: 1; background: #d5ddc2; border-radius: 4px; height: 8px; }
.wrow .fill { height: 8px; border-radius: 4px; } .wrow .pct { width: 3.2rem; text-align: right; font-weight: 600; }
</style>
"""


def ticker_html():
    """A scrolling strip like a stock ticker: the visitor's best counties and their fit scores."""
    if readiness() is None:
        top = compute()
        top = top[top.eligible].head(10)
        items = [f'<span class="up">▲</span> {r["county"]}, {r["state"]} <span class="px">{r["fit"]:.1f}</span>' for _, r in top.iterrows()]
    else:
        items = ["795 counties", "8 factors", "5 new data sources", "Zillow", "USDA", "NOAA", "Census", "FEMA", "FRED"]
    sep = '<span class="sep">◆</span>'
    track = sep.join(items)
    return f'<div class="ticker"><div class="ticker-track">{track}{sep}{track}</div></div>'


def inject_css():
    st.markdown(CSS, unsafe_allow_html=True)


def sidebar_weights():
    """Show the weight each factor currently has, on every page."""
    pts = st.session_state.points
    w = weights_from_points(pts)
    rows = "".join(
        f'<div class="wrow"><span class="name">{f["label"]}</span><span class="bar"><div class="fill" '
        f'style="width:{w[f["key"]] * 100:.0f}%;background:#1b7a43"></div></span>'
        f'<span class="pct">{w[f["key"]] * 100:.1f}%</span></div>' for f in FACTORS)
    if sum(pts.values()) == 0:
        note = "<p style='font-size:.8rem;color:#b3261e'>Every factor is 0. Raise at least one.</p>"
    elif not st.session_state.answered:
        note = "<p style='font-size:.8rem;color:#666'>Default weights. Answer the quiz to set your own.</p>"
    else:
        note = ""
    db = dealbreaker_summary()
    if db:
        note += f"<p style='font-size:.8rem;color:#444'><b>Dealbreakers on ({len(db)}):</b> " + "; ".join(db) + "</p>"
    st.sidebar.markdown("<b>Your weights</b>" + rows + note, unsafe_allow_html=True)
    st.sidebar.caption("Weights add up to 100% once any factor is above 0. Change them on the first page.")
