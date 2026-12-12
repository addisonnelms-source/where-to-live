"""Page 1: the visitor's input (a quiz or sliders). The answers become the weights.

Every answer updates the weights at once (there is no submit step). The answers live in
session_state ("quiz_ans" for 0-4 quiz answers, "slider_pts" for 0-10 slider points); the
widgets are just views of them, which keeps the quiz, the sliders, the quick-start buttons,
the sidebar, and every other page in agreement.
"""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import core
from core import ANSWERS, DBY, DEALBREAKERS, FACTORS, FBY, FKEYS

QUIZ_MODE, SLIDER_MODE = "Take the quiz", "Use sliders"

# Quick-start presets, in quiz points (0-4). Factors not listed are set to 0.
PRESETS = {
    "Budget saver": {"price_to_income": 4, "rent": 4, "cost_of_living": 3},
    "Career climber": {"real_salary": 4, "job_outlook": 4, "cost_of_living": 1},
    "Sunshine and safety": {"weather": 4, "disasters": 4, "cost_of_living": 2},
}


def _prefix_store():
    return ("q_", "quiz_ans") if st.session_state.mode == QUIZ_MODE else ("s_", "slider_pts")


def _set_all(quiz_values):
    """Set both stores from quiz-scale (0-4) values; sliders get the same answers on the 0-10 scale."""
    ss = st.session_state
    ss.quiz_ans = {k: int(quiz_values.get(k, 0)) for k in FKEYS}
    ss.slider_pts = {k: int(round(quiz_values.get(k, 0) * 2.5)) for k in FKEYS}
    ss.points = dict(ss[_prefix_store()[1]])
    ss.answered = True


def _zero_all():
    _set_all({})


def _equal():
    _set_all({k: 2 for k in FKEYS if k != "family"})


def _preset(name):
    _set_all(PRESETS[name])


def _sync(mode_changed=False):
    """Runs when any answer changes (before the page redraws): copy the widgets into the stores."""
    ss = st.session_state
    if mode_changed:  # convert between the 0-4 quiz scale and the 0-10 slider scale
        if ss.mode == SLIDER_MODE:
            ss.slider_pts = {k: int(round(v * 2.5)) for k, v in ss.quiz_ans.items()}
        else:
            ss.quiz_ans = {k: min(4, int(round(v / 2.5))) for k, v in ss.slider_pts.items()}
    else:
        prefix, store = _prefix_store()
        ss[store] = {k: int(ss.get(prefix + k, ss[store][k])) for k in FKEYS}
    ss.points = dict(ss[_prefix_store()[1]])
    ss.answered = True


def _temps_changed():
    ss = st.session_state
    ss.t_low, ss.t_high = ss.temps
    ss.answered = True


def _fam_state_changed():
    ss = st.session_state
    ss.fam_state_sel = ss.fam_state
    ss.family_fips = None
    ss.fam_county = None


def _fam_county_changed():
    ss = st.session_state
    ss.family_fips = ss.fam_county
    ss.answered = True


def _db_sync():
    """Copy the dealbreaker widgets into the stores (runs before the page redraws)."""
    ss = st.session_state
    ss.db_on = {k: bool(ss.get("dbon_" + k, ss.db_on[k])) for k in DBY}
    ss.db_val = {k: (int(v) if isinstance(DBY[k]["default"], int) else float(v))
                 for k, v in ((k, ss.get("dbv_" + k, ss.db_val[k])) for k in DBY)}
    ss.db_states = list(ss.get("dbstates", ss.db_states))
    ss.answered = True


def _db_clear():
    ss = st.session_state
    ss.db_on = {d["key"]: False for d in DEALBREAKERS}
    ss.db_val = {d["key"]: d["default"] for d in DEALBREAKERS}
    ss.db_states = []


def _dealbreakers(df):
    ss = st.session_state
    any_on = any(ss.db_on.values()) or bool(ss.db_states)
    with st.expander("Dealbreakers (optional): leave out any county that breaks a limit", expanded=any_on):
        st.caption("A dealbreaker removes counties from the ranking however well they score. It never changes a weight or a "
                   "percentile score. A county with a blank value for a limited factor is removed too, because the limit cannot be "
                   "checked. The weather limit uses your comfortable temperatures and the family limit uses your family's county; "
                   "their pickers appear under those questions when you switch the limit on.")
        cols = st.columns(2)
        for i, d in enumerate(DEALBREAKERS):
            is_int = isinstance(d["default"], int)
            with cols[i % 2]:
                on = st.checkbox(d["text"], key="dbon_" + d["key"], on_change=_db_sync)
                st.number_input(d["text"], min_value=d["min"] if is_int else float(d["min"]), max_value=d["max"] if is_int else float(d["max"]),
                                step=d["step"] if is_int else float(d["step"]), key="dbv_" + d["key"], disabled=not on,
                                label_visibility="collapsed", on_change=_db_sync)
        st.multiselect("Never rank counties in these states", sorted(df.state.unique()), key="dbstates", on_change=_db_sync)
        st.button("Clear all dealbreakers", key="db_clear", on_click=_db_clear)
        if any_on:
            if core.needs_family() and not ss.family_fips:
                st.caption("Choose your family's state and county to apply the family distance limit.")
            else:
                res = core.compute()
                st.caption(f"{int(res.db_ok.sum())} of {len(res)} counties pass your dealbreakers: " + "; ".join(core.dealbreaker_summary()) + ".")


def _temperature_picker():
    st.slider("Comfortable monthly average temperature (°F)", 30, 95, key="temps", on_change=_temps_changed,
              help="Months whose ten-year average temperature falls in this range count as comfortable.")


def _family_picker(df):
    """State first, then a short list of that state's counties (type to search)."""
    ss = st.session_state
    fam = df.dropna(subset=["lat"])
    c1, c2 = st.columns(2)
    c1.selectbox("Your family's state", [None] + sorted(fam.state.unique()), key="fam_state",
                 format_func=lambda s: "Choose a state" if s is None else s, on_change=_fam_state_changed)
    if ss.fam_state:
        opts = fam[fam.state == ss.fam_state].sort_values("county")
        names = dict(zip(opts.fips, opts.county))
        c2.selectbox("Your family's county", [None] + opts.fips.tolist(), key="fam_county",
                     format_func=lambda f: "Choose a county" if f is None else names[f], on_change=_fam_county_changed)
    if ss.family_fips:
        st.caption("Family county set: " + df.loc[df.fips == ss.family_fips, "label"].iloc[0])
    else:
        st.caption("Connecticut is not listed: its counties were replaced by planning regions in the 2025 Census data.")


def render():
    ss = st.session_state
    df = core.load_data()
    prefix, store = _prefix_store()

    # Widgets are views of the stores: write the stored values into them before they are drawn.
    for k in FKEYS:
        ss[prefix + k] = ss[store][k]
    ss.temps = (ss.t_low, ss.t_high)
    ss.fam_state = ss.fam_state_sel
    ss.fam_county = ss.family_fips
    for k in DBY:
        ss["dbon_" + k] = ss.db_on[k]
        ss["dbv_" + k] = ss.db_val[k]
    ss.dbstates = ss.db_states

    st.markdown(
        '<div class="hero"><div class="hero-eyebrow">★ Series 2026 · 795 counties ★</div><div class="hero-title">Where should a finance graduate live?</div>'
        "<p>Tell us what matters to you. We rank 795 US counties by how well each one fits your answers, "
        "then let you compare any two side by side.</p></div>", unsafe_allow_html=True)
    st.markdown(core.ticker_html(), unsafe_allow_html=True)

    st.subheader("1. Tell us what matters")
    st.radio("How would you like to answer?", [QUIZ_MODE, SLIDER_MODE], horizontal=True, key="mode",
             on_change=_sync, kwargs={"mode_changed": True})

    # --- quick actions: the all-to-zero switch makes it easy to pick just a few factors -----------
    st.markdown("**Quick start**")
    b = st.columns(2)
    b[0].button("Set every factor to 0", key="zero_all", on_click=_zero_all, width="stretch", type="primary",
                help="Turns every answer to 0, so you can then raise only the few factors you care about.")
    b[1].button("Equal weights", key="equal", on_click=_equal, width="stretch",
                help="Every factor except family distance gets the same importance.")
    pcols = st.columns(len(PRESETS))
    for col, name in zip(pcols, PRESETS):
        col.button(name, key="preset_" + name, on_click=_preset, args=(name,), width="stretch",
                   help="Sets: " + ", ".join(f"{FBY[k]['label']} {v}" for k, v in PRESETS[name].items()) + ". Everything else 0.")
    st.caption("Tip: press 'Set every factor to 0', then raise only the factors you care about. "
               "Every answer updates your weights straight away.")

    # --- the questions -------------------------------------------------------------------------------
    if ss.mode == QUIZ_MODE:
        st.caption("One question per factor. Your answers become the weights: a factor you rate "
                   "'Essential' counts four times as much as one you rate 'Slightly' counts once.")
        for i, f in enumerate(FACTORS, 1):
            st.radio(f"Q{i}. {f['question']}", list(ANSWERS), horizontal=True, key="q_" + f["key"],
                     format_func=lambda a: ANSWERS[a], on_change=_sync)
            if f["key"] == "weather" and (ss.points["weather"] > 0 or ss.db_on["weather"]):
                _temperature_picker()
            if f["key"] == "family" and core.needs_family():
                _family_picker(df)
    else:
        st.caption("Give each factor 0 to 10 points. The weights are each factor's points divided by the total points.")
        cols = st.columns(2)
        for i, f in enumerate(FACTORS):
            cols[i % 2].slider(f["label"], 0, 10, key="s_" + f["key"], help=f["what"], on_change=_sync)
        if ss.points["weather"] > 0 or ss.db_on["weather"]:
            _temperature_picker()
        if core.needs_family():
            _family_picker(df)

    _dealbreakers(df)

    # --- celebrate (sound + balloons the first time) ----------------------------------------------------
    if st.button("Show my best counties", type="primary", key="celebrate"):
        st.toast("Your weights are set. Your best matches are below.", icon="✅")
        if not ss.celebrated:
            st.balloons()
            ss.celebrated = True
        if ss.sound_on:
            st.audio(core.cha_ching_wav(), format="audio/wav", autoplay=True)

    # --- the weights the answers produced ------------------------------------------------------------------
    st.subheader("2. The weight each factor received")
    w = core.weights_from_points(ss.points)
    if not ss.answered:
        st.info("You have not answered yet, so every factor except family distance starts with equal weight.")
    if sum(ss.points.values()) == 0:
        st.warning("Every factor is 0. Raise at least one answer to get a ranking.")
    fig = go.Figure(go.Bar(
        x=[w[k] * 100 for k in FKEYS][::-1], y=[FBY[k]["label"] for k in FKEYS][::-1], orientation="h",
        marker_color=core.COLORS[0], width=0.55,
        text=[f"{w[k] * 100:.1f}%" for k in FKEYS][::-1], textposition="outside", cliponaxis=False,
        hovertemplate="%{y}: %{x:.1f}% of the total weight<extra></extra>"))
    fig.update_xaxes(title="Weight (% of total, adds to 100% when any factor is above 0)",
                     range=[0, max(max(w.values()) * 100 * 1.25, 10) + 1])
    core.plot_layout(fig, 340).update_layout(title="Your weights")
    scale = "0 to 4 in the quiz" if ss.mode == QUIZ_MODE else "0 to 10 with sliders"
    wtab = pd.DataFrame({"Factor": [FBY[k]["label"] for k in FKEYS],
                         "Points": [ss.points[k] for k in FKEYS],
                         "Weight (%)": [round(w[k] * 100, 1) for k in FKEYS]})
    c1, c2 = st.columns([3, 2])
    c1.plotly_chart(fig, width="stretch")
    c2.dataframe(wtab, hide_index=True, width="stretch",
                 column_config={"Points": st.column_config.NumberColumn("Points", help=f"Your answers: {scale}"),
                                "Weight (%)": st.column_config.NumberColumn("Weight (%)", format="%.1f")})
    fam_txt = "none" if not ss.family_fips else df.loc[df.fips == ss.family_fips, "label"].iloc[0]
    c2.caption(f"Comfortable range: {ss.t_low} to {ss.t_high} °F. Family county: {fam_txt}.")

    # --- top three ---------------------------------------------------------------------------------------------
    st.subheader("3. Your best matches")
    if not core.require_ready():
        return
    res = core.compute()
    top = res[res.eligible].head(3)
    cards = st.columns(3)
    for col, (_, r) in zip(cards, top.iterrows()):
        col.markdown(
            f'<div class="pick"><div class="rank">#{int(r["rank"])} match</div>'
            f'<div class="pick-name">{r["county"]}, {r["state"]}</div>'
            f'<div class="meta">{r["metro"]}</div><div class="score">{r["fit"]:.1f}</div>'
            f'<div class="meta">fit score (0 to 100)</div></div>', unsafe_allow_html=True)
    st.caption(f"{int(res.eligible.sum())} of {len(res)} counties are ranked. See the Rankings page for the full list "
               "and the How this works page for how the score is built.")
