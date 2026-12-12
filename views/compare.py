"""Page 3: two counties side by side."""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import core
from core import FACTORS, FBY, FKEYS

A_COLOR, B_COLOR = "#257de0", "#f47230"


def _best_in_state(state):
    """The best-ranked county of a state (or its first county alphabetically if none is ranked)."""
    sub = core.compute()
    sub = sub[sub.state == state]
    ranked = sub[sub.eligible]
    return (ranked if len(ranked) else sub.sort_values("county")).fips.iloc[0]


def _state_changed(slot):
    ss = st.session_state
    ss["cmp_" + slot] = _best_in_state(ss[f"cmp_{slot}_state"])


def _county_changed(slot):
    ss = st.session_state
    ss["cmp_" + slot] = ss[f"cmp_{slot}_county"]


def _use_top_two():
    ranked = core.compute()
    ranked = ranked[ranked.eligible]
    if len(ranked) > 1:
        st.session_state.cmp_a, st.session_state.cmp_b = ranked.fips.iloc[0], ranked.fips.iloc[1]


def _swap():
    ss = st.session_state
    ss.cmp_a, ss.cmp_b = ss.cmp_b, ss.cmp_a


def render():
    ss = st.session_state
    st.title("Compare two counties")
    if not core.require_ready():
        return
    res = core.compute().set_index("fips", drop=False)
    st.write("Pick two counties to see every factor side by side. The better value in each row is marked with a check.")

    # Starting point: the visitor's two best matches (they can change both counties below).
    ranked = res[res.eligible]
    if ss.cmp_a not in res.index or ss.cmp_b not in res.index:
        first, second = (ranked.fips.iloc[0], ranked.fips.iloc[1]) if len(ranked) > 1 else (res.fips.iloc[0], res.fips.iloc[1])
        ss.cmp_a, ss.cmp_b = first, second

    states = sorted(res.state.unique())
    cols = st.columns(2)
    for col, slot, title in ((cols[0], "a", "County A"), (cols[1], "b", "County B")):
        fips = ss["cmp_" + slot]
        state = res.loc[fips, "state"]
        sub = res[res.state == state].sort_values("county")
        names = {f: f"{r['county']} (rank {int(r['rank'])})" if r.eligible else f"{r['county']} (not ranked)" for f, r in sub.iterrows()}
        ss[f"cmp_{slot}_state"], ss[f"cmp_{slot}_county"] = state, fips  # widgets are views of the stored choice
        with col:
            st.markdown(f"**{title}**")
            c1, c2 = st.columns([1, 3])
            c1.selectbox("State", states, key=f"cmp_{slot}_state", on_change=_state_changed, args=(slot,))
            c2.selectbox("County (type to search)", list(names), key=f"cmp_{slot}_county", format_func=lambda f, n=names: n[f],
                         on_change=_county_changed, args=(slot,))
    b1, b2 = st.columns(2)
    b1.button("Use my top two matches", on_click=_use_top_two, width="stretch")
    b2.button("Swap A and B", on_click=_swap, width="stretch")
    st.caption("Choosing a state picks its best-ranked county; then choose any other county from that state's list. "
               "Each county shows its rank under your current weights.")
    a, b = ss.cmp_a, ss.cmp_b
    if a == b:
        st.warning("Pick two different counties to compare.")
        return
    ra, rb = res.loc[a], res.loc[b]
    na, nb = f"{ra['county']}, {ra['state']}", f"{rb['county']}, {rb['state']}"

    # --- headline numbers ------------------------------------------------------------------
    def headline(r):
        if r.eligible:
            return f"{r['fit']:.1f}", f"Rank {int(r['rank'])} of {int(res.eligible.sum())}"
        return "Not ranked", core.exclusion_reason(r)
    m1, m2 = st.columns(2)
    for col, name, r in ((m1, na, ra), (m2, nb, rb)):
        v, sub = headline(r)
        col.metric(f"{name}: fit score (0-100)", v)
        col.caption(sub)

    # --- table ------------------------------------------------------------------------------
    rows = []
    for f in FACTORS:
        va, vb = ra[f["col"]], rb[f["col"]]
        mark_a = mark_b = ""
        if pd.notna(va) and pd.notna(vb) and va != vb:
            a_better = (va > vb) if f["direction"] == "higher" else (va < vb)
            mark_a, mark_b = (" ✓", "") if a_better else ("", " ✓")
        shown = lambda v: core.fmt_value(f["key"], v) if pd.notna(v) else (
            "pick a family county on the first page" if f["key"] == "family" else "blank")
        rows.append({"Factor (unit)": f["axis"], "Better when": "higher" if f["direction"] == "higher" else "lower",
                     na: shown(va) + mark_a, nb: shown(vb) + mark_b,
                     "Weight (%)": round(core.weights_from_points(ss.points)[f["key"]] * 100, 1)})
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    st.caption("A check mark shows the better value. 'Weight' is the share of your fit score the factor controls; "
               "a weight of 0 means you told us it does not matter, but the values are still shown.")

    # --- chart: percentile scores -------------------------------------------------------------
    labels = [FBY[k]["label"] for k in FKEYS]
    fig = go.Figure()
    for name, r, color in ((na, ra, A_COLOR), (nb, rb, B_COLOR)):
        fig.add_bar(y=labels, x=[r["score_" + k] for k in FKEYS], name=name, orientation="h", marker_color=color,
                    text=[("" if pd.isna(r["score_" + k]) else f"{r['score_' + k]:.0f}") for k in FKEYS],
                    textposition="outside", cliponaxis=False,
                    hovertemplate="%{y}<br>" + name + ": percentile score %{x:.0f} of 100<extra></extra>")
    fig.update_layout(barmode="group", bargap=0.35, bargroupgap=0.1, title="Percentile score on each factor (100 = best of all counties)")
    fig.update_xaxes(title="Percentile score (0 = worst county, 100 = best county)", range=[0, 112])
    fig.update_yaxes(autorange="reversed")
    core.plot_layout(fig, 520, legend=True).update_layout(legend=dict(orientation="h", y=-0.18))
    st.plotly_chart(fig, width="stretch")

    # --- chart: contributions to the fit score ---------------------------------------------------
    w = core.weights_from_points(ss.points)
    active = [k for k in FKEYS if ss.points[k] > 0]
    fig2 = go.Figure()
    for k in active:
        fig2.add_bar(y=[na, nb], x=[ra["part_" + k], rb["part_" + k]], orientation="h", name=FBY[k]["label"],
                     marker_color=FBY[k]["color"], marker_line=dict(color="#ffffff", width=2),
                     hovertemplate=FBY[k]["label"] + ": %{x:.1f} points<extra></extra>")
    fig2.update_layout(barmode="stack", title="What builds each county's fit score (points from each factor)")
    fig2.update_xaxes(title="Fit score points (sum of percentile score x weight)")
    core.plot_layout(fig2, 300, legend=True).update_layout(legend=dict(orientation="h", y=-0.35))
    st.plotly_chart(fig2, width="stretch")
    st.caption("A county missing a value for a factor you weighted is not ranked, so its bar above is incomplete.")
