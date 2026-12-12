"""Where Should a Finance Graduate Live? A Streamlit website that ranks US counties.

Run locally:  .venv/bin/streamlit run app.py
"""
import streamlit as st

import core
from views import charts, compare, map as map_view, method, priorities, rankings, rentbuy

st.set_page_config(page_title="Where Should a Finance Graduate Live?", page_icon="💵", layout="wide")
core.inject_css()
core.init_state()

pages = [
    st.Page(priorities.render, title="Find my county", icon="🧭", url_path="find", default=True),
    st.Page(rankings.render, title="Rankings", icon="🏆", url_path="rankings"),
    st.Page(compare.render, title="Compare", icon="⚖️", url_path="compare"),
    st.Page(rentbuy.render, title="Rent vs. buy", icon="🔑", url_path="rent-vs-buy"),
    st.Page(charts.render, title="Charts", icon="📊", url_path="charts"),
    st.Page(map_view.render, title="Map", icon="🗺️", url_path="map"),
    st.Page(method.render, title="How this works", icon="📘", url_path="how-this-works"),
]
nav = st.navigation(pages)
core.sidebar_weights()
st.sidebar.toggle("Sound effects", key="sound_on", help="A cash-register cha-ching plays when you press 'Show my best counties'.")
nav.run()
