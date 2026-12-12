"""Page 4: charts that help read the ranking."""
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

import core
from core import FACTORS, FBY, FKEYS, GREEN_MARK, GREEN_RAMP


def render():
    ss = st.session_state
    st.title("Charts")
    if not core.require_ready():
        return
    res = core.compute()
    ranked = res[res.eligible]
    st.write("Three ways to read your ranking. All charts use your current weights.")
    active = [k for k in FKEYS if ss.points[k] > 0]
    top = ranked.head(10).copy()
    top["name"] = top["county"] + ", " + top["state"]

    # 1. Top 10 fit scores
    fig = go.Figure(go.Bar(
        x=top["fit"], y=top["name"], orientation="h", marker_color=GREEN_RAMP[5], width=0.6,
        text=top["fit"].map("{:.1f}".format), textposition="outside", cliponaxis=False,
        customdata=top["rank"].astype(int), hovertemplate="%{y}<br>Rank %{customdata}, fit score %{x:.1f}<extra></extra>"))
    fig.update_yaxes(autorange="reversed")
    fig.update_xaxes(title="Fit score (0-100)", range=[0, 105])
    core.plot_layout(fig, 400).update_layout(title="The ten best-fitting counties")
    st.plotly_chart(fig, width="stretch")

    # 2. What builds the score
    fig2 = go.Figure()
    for k in active:
        fig2.add_bar(y=top["name"], x=top["part_" + k], orientation="h", name=FBY[k]["label"], marker_color=FBY[k]["color"],
                     marker_line=dict(color="#ffffff", width=2),
                     hovertemplate="%{y}<br>" + FBY[k]["label"] + ": %{x:.1f} points<extra></extra>")
    fig2.update_layout(barmode="stack")
    fig2.update_yaxes(autorange="reversed")
    fig2.update_xaxes(title="Fit score points from each factor (percentile score x weight)")
    core.plot_layout(fig2, 460, legend=True).update_layout(title="What each top county's score is made of",
                                                            legend=dict(orientation="h", y=-0.25))
    st.plotly_chart(fig2, width="stretch")
    st.caption("Each segment is the factor's percentile score times its weight. The segments add up to the fit score.")

    # 3. Trade-off scatter
    st.subheader("Look at two factors at once")
    c1, c2 = st.columns(2)
    xk = c1.selectbox("Horizontal axis", FKEYS, index=FKEYS.index("rent"), format_func=lambda k: FBY[k]["axis"])
    yk = c2.selectbox("Vertical axis", FKEYS, index=FKEYS.index("job_outlook"), format_func=lambda k: FBY[k]["axis"])
    sub = ranked.dropna(subset=[FBY[xk]["col"], FBY[yk]["col"]])
    if xk == yk:
        st.warning("Pick two different factors.")
    elif sub.empty:
        st.info("No ranked county has values for both factors. For family distance, choose a family county on the first page.")
    else:
        fig3 = px.scatter(sub, x=FBY[xk]["col"], y=FBY[yk]["col"], color="fit", color_continuous_scale=GREEN_MARK,
                          range_color=(0, 100), hover_name="label",
                          hover_data={FBY[xk]["col"]: ":,.1f", FBY[yk]["col"]: ":,.1f", "fit": ":.1f"},
                          labels={FBY[xk]["col"]: FBY[xk]["axis"], FBY[yk]["col"]: FBY[yk]["axis"], "fit": "Fit score"})
        fig3.update_traces(marker=dict(size=9, line=dict(color="#3d5245", width=0.6)))
        fig3.update_layout(coloraxis_colorbar=dict(title="Fit score (0-100)"))
        core.plot_layout(fig3, 480).update_layout(title="Each dot is a ranked county, shaded by fit score")
        st.plotly_chart(fig3, width="stretch")
        st.caption("Better direction: " + "; ".join(
            f"{FBY[k]['label']} is better when {'higher' if FBY[k]['direction'] == 'higher' else 'lower'}" for k in (xk, yk)) + ".")

    # 4. How your answers change the list
    st.subheader("How much do your answers change the list?")
    eq_pts = {k: 1 for k in FKEYS if k != "family"} | {"family": 0}
    eq = core._compute(tuple(sorted(eq_pts.items())), ss.t_low, ss.t_high, None)
    eq_top = eq[eq.eligible].head(10)
    both = pd.DataFrame({
        "Place": range(1, 11),
        "Your weights": (top["county"] + ", " + top["state"]).tolist() + [""] * (10 - len(top)),
        "Equal weights on all factors (except family)": (eq_top["county"] + ", " + eq_top["state"]).tolist()
        + [""] * (10 - len(eq_top))})
    st.dataframe(both, hide_index=True, width="stretch")
    st.caption("If your list differs from the equal-weights list, your answers are doing real work.")
