"""Page 5: map of the fit scores."""
import plotly.express as px
import streamlit as st

import core
from core import GREEN_MARK


def render():
    st.title("Map of fit scores")
    if not core.require_ready():
        return
    res = core.compute()
    ranked = res[res.eligible].dropna(subset=["lat", "lon"])
    st.write("Each dot is the centre of a ranked county. Darker green means a better fit with your answers.")
    show = st.radio("Which counties to draw", ["All ranked counties", "Only the top 50", "Only the top 10"], horizontal=True)
    n = {"All ranked counties": len(ranked), "Only the top 50": 50, "Only the top 10": 10}[show]
    view = ranked.head(n)
    fig = px.scatter_geo(view, lat="lat", lon="lon", color="fit", color_continuous_scale=GREEN_MARK, range_color=(0, 100),
                         scope="usa", hover_name="label", hover_data={"lat": False, "lon": False, "fit": ":.1f", "rank": True},
                         labels={"fit": "Fit score", "rank": "Rank"})
    fig.update_traces(marker=dict(size=9 if n <= 50 else 7, line=dict(color="#3d5245", width=0.5)))
    fig.update_geos(showlakes=False, landcolor="#f4f4f4", subunitcolor="#cfcfcf", bgcolor="rgba(0,0,0,0)")
    fig.update_layout(coloraxis_colorbar=dict(title="Fit score (0-100)"))
    core.plot_layout(fig, 560).update_layout(title="Fit score by county centre", margin=dict(l=0, r=0, t=50, b=0))
    st.plotly_chart(fig, width="stretch")
    left = len(res) - len(ranked)
    st.caption(f"{len(view)} counties drawn. {left} counties are not drawn because they are left out of the ranking "
               "or have no map position (Connecticut's eight counties have no 2025 centre point).")
