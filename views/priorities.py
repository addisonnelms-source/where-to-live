"""Page 1: the visitor's input (a quiz or sliders). The answers become the weights."""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import core
from core import ANSWERS, FACTORS, FBY, FKEYS


def _extras(df, prefix):
    """Inputs that are not an importance rating: comfortable temperatures and the family county."""
    ss = st.session_state
    st.markdown("##### Two details the scoring needs")
    c1, c2 = st.columns(2)
    temps = c1.slider("Comfortable monthly average temperature (°F)", 30, 95, (ss.t_low, ss.t_high),
                      key=prefix + "temps", help="Months whose average temperature falls in this range count as comfortable.")
    fam_df = df.dropna(subset=["lat"]).sort_values("label")
    labels = fam_df.set_index("fips")["label"].to_dict()
    options = [None] + fam_df.fips.tolist()
    idx = options.index(ss.family_fips) if ss.family_fips in options else 0
    fam = c2.selectbox("County where your family lives (only used if family matters to you)", options, index=idx,
                       format_func=lambda x: "No family county chosen" if x is None else labels[x], key=prefix + "fam")
    return temps, fam


def _submit(mode):
    """Runs when a form is submitted, before the page redraws, so every part of the page (and the sidebar) shows the new weights."""
    ss = st.session_state
    if mode == "quiz":
        points, prefix, store = {k: ss["q_" + k] for k in FKEYS}, "quiz_", "quiz_ans"
    else:
        points, prefix, store = {k: ss["s_" + k] for k in FKEYS}, "sl_", "slider_pts"
    temps, fam = ss[prefix + "temps"], ss[prefix + "fam"]
    if sum(points.values()) == 0:
        ss.form_error = "Every answer is zero, so no factor would count. Give at least one factor some importance."
    elif points["family"] > 0 and fam is None:
        ss.form_error = "You said family matters, so pick the county where your family lives."
    else:
        ss.just_saved = "first" if not ss.answered else "again"
        ss[store] = dict(points)
        ss.points, ss.t_low, ss.t_high, ss.family_fips, ss.answered = points, temps[0], temps[1], fam, True


def render():
    ss = st.session_state
    df = core.load_data()
    st.markdown(
        '<div class="hero"><div class="hero-title">Where should a finance graduate live?</div>'
        "<p>Tell us what matters to you. We rank 795 US counties by how well each one fits your answers, "
        "then let you compare any two side by side.</p></div>", unsafe_allow_html=True)

    st.subheader("1. Tell us what matters")
    mode = st.radio("How would you like to answer?", ["Take the quiz", "Use sliders"], horizontal=True)

    if mode == "Take the quiz":
        st.caption("One question per factor. Your answers become the weights: a factor you rate "
                   "'Essential' counts four times as much as one you rate 'Slightly' counts once.")
        with st.form("quiz"):
            points = {}
            for i, f in enumerate(FACTORS, 1):
                points[f["key"]] = st.radio(
                    f"Q{i}. {f['question']}", list(ANSWERS), index=ss.quiz_ans[f["key"]], horizontal=True,
                    format_func=lambda a: ANSWERS[a], key="q_" + f["key"])
            temps, fam = _extras(df, "quiz_")
            st.form_submit_button("Show my best counties", type="primary", on_click=_submit, args=("quiz",))
    else:
        st.caption("Give each factor 0 to 10 points. The weights are each factor's points divided by the total points.")
        with st.form("sliders"):
            cols = st.columns(2)
            points = {}
            for i, f in enumerate(FACTORS):
                points[f["key"]] = cols[i % 2].slider(
                    f["label"], 0, 10, ss.slider_pts[f["key"]], key="s_" + f["key"], help=f["what"])
            temps, fam = _extras(df, "sl_")
            st.form_submit_button("Show my best counties", type="primary", on_click=_submit, args=("sliders",))

    if ss.get("form_error"):
        st.error(ss.pop("form_error"))
    saved = ss.pop("just_saved", None)
    if saved:
        st.toast("Your weights are set. Scroll down to see your best matches.", icon="✅")
        if saved == "first":
            st.balloons()

    # --- the weights the answers produced -------------------------------------------
    st.subheader("2. The weight each factor received")
    w = core.weights_from_points(ss.points)
    if not ss.answered:
        st.info("You have not answered yet, so every factor except family distance starts with equal weight. "
                "Submit the form above to set your own.")
    fig = go.Figure(go.Bar(
        x=[w[k] * 100 for k in FKEYS][::-1], y=[FBY[k]["label"] for k in FKEYS][::-1], orientation="h",
        marker_color=[FBY[k]["color"] for k in FKEYS][::-1], width=0.55,
        text=[f"{w[k] * 100:.1f}%" for k in FKEYS][::-1], textposition="outside", cliponaxis=False,
        hovertemplate="%{y}: %{x:.1f}% of the total weight<extra></extra>"))
    fig.update_xaxes(title="Weight (% of total, adds to 100%)", range=[0, max(w.values()) * 100 * 1.25 + 1])
    core.plot_layout(fig, 340).update_layout(title="Your weights")
    wtab = pd.DataFrame({"Factor": [FBY[k]["label"] for k in FKEYS],
                         "Points": [ss.points[k] for k in FKEYS],
                         "Weight (%)": [round(w[k] * 100, 1) for k in FKEYS]})
    c1, c2 = st.columns([3, 2])
    c1.plotly_chart(fig, width="stretch")
    c2.dataframe(wtab, hide_index=True, width="stretch",
                 column_config={"Points": st.column_config.NumberColumn("Points", help="Your answer: 0 to 4 in the quiz, 0 to 10 with sliders"),
                                "Weight (%)": st.column_config.NumberColumn("Weight (%)", format="%.1f")})
    c2.caption(f"Comfortable range: {ss.t_low} to {ss.t_high} °F. "
               f"Family county: {'none' if not ss.family_fips else df.loc[df.fips == ss.family_fips, 'label'].iloc[0]}.")

    # --- top three ---------------------------------------------------------------------
    st.subheader("3. Your best matches")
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
