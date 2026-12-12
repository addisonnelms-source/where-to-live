"""Page 2: the ranking table."""
import pandas as pd
import streamlit as st

import core
from core import FACTORS, FBY, FKEYS


def ranking_table(res):
    """Table with plain labels and units, one row per ranked county."""
    ss = st.session_state
    t = pd.DataFrame({
        "Rank": res["rank"].astype("Int64"), "County": res["county"], "State": res["state"],
        "Metro area": res["metro"], "Fit score (0-100)": res["fit"].round(1)})
    for f in FACTORS:
        t[f["axis"]] = res[f["col"]]
    return t


def render():
    ss = st.session_state
    st.title("Rankings")
    if not core.require_ready():
        return
    res = core.compute()
    ranked = res[res.eligible]
    db = core.dealbreaker_summary()
    if db:
        st.info(f"Dealbreakers on: {'; '.join(db)}. Counties that break one are not ranked.")
    st.write("Counties ordered by fit score, the weighted average of the percentile scores of the factors you care about. "
             "A score of 100 would mean best in every factor you weighted.")

    c1, c2 = st.columns([1, 2])
    n = c1.selectbox("Show the top", [10, 25, 50, 100, len(ranked)], index=1,
                     format_func=lambda x: f"{x} counties" if x != len(ranked) else f"All {x} ranked counties")
    states = c2.multiselect("Only these states (optional)", sorted(ranked.state.unique()))
    view = ranked[ranked.state.isin(states)] if states else ranked
    t = ranking_table(view.head(n))

    # Show only the factors that count; zero-weight factors are hidden so the table matches the weights.
    active = [FBY[k]["axis"] for k in FKEYS if ss.points[k] > 0]
    show = ["Rank", "County", "State", "Metro area", "Fit score (0-100)"] + active
    cfg = {"Fit score (0-100)": st.column_config.ProgressColumn("Fit score (0-100)", min_value=0, max_value=100, format="%.1f"),
           "Rank": st.column_config.NumberColumn("Rank", format="%d")}
    for f in FACTORS:
        fmt = {"real_salary": "$%d", "rent": "$%d", "price_to_income": "%.1f", "job_outlook": "%.1f", "cost_of_living": "%d",
               "weather": "%d", "family": "%d", "disasters": "%d"}[f["key"]]
        cfg[f["axis"]] = st.column_config.NumberColumn(f["axis"], format=fmt, help=f["what"])
    st.dataframe(t[show], hide_index=True, width="stretch", column_config=cfg, height=min(40 + 35 * len(t), 700))
    st.caption(f"Showing {len(t)} of {len(ranked)} ranked counties. Only factors with a weight above zero are shown as columns. "
               f"{len(res) - len(ranked)} counties are not ranked: a blank value for a factor you weighted, or a dealbreaker "
               "(see How this works for the list and the reason for each).")
    st.download_button("Download the full ranking (CSV)", ranking_table(ranked).to_csv(index=False).encode(),
                       "where_to_live_ranking.csv", "text/csv")

    # --- why is #1 first ---------------------------------------------------------------
    if len(view):
        top = view.iloc[0]
        with st.expander(f"Why is {top['county']}, {top['state']} at the top of this table?", expanded=False):
            w = core.weights_from_points(ss.points)
            rows = [{"Factor": FBY[k]["label"], "Value": core.fmt_value(k, top[FBY[k]["col"]]),
                     "Percentile score (0-100)": round(top["score_" + k], 1), "Weight (%)": round(w[k] * 100, 1),
                     "Points added to fit score": round(top["part_" + k], 2)} for k in FKEYS if ss.points[k] > 0]
            st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
            st.caption(f"Points added = percentile score x weight. They sum to the fit score of {top['fit']:.2f}.")
