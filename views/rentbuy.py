"""Extra page: is it cheaper to rent or to buy in a county? (the model is in rentbuy.py)"""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import core
import rentbuy as rb

RENT_COLOR, BUY_COLOR = core.COLORS[1], core.COLORS[0]  # gold for rent, bill green for buying
OWN_PARTS = ["#0b4426", "#1b7a43", "#55b676", "#b4e3bf"]  # one green hue, dark to light: the parts of the cost of owning

# key, label, minimum, maximum, step, help
SPEC = [
    ("down_pct", "Down payment (% of price)", 0.0, 50.0, 1.0, "Cash you pay up front. Less than 20% usually adds mortgage insurance, which this page does not model."),
    ("rate", "Mortgage rate (% per year)", 2.0, 12.0, 0.05, "Starts at the latest weekly 30-year average from FRED."),
    ("tax_pct", "Property tax (% of home value per year)", 0.0, 3.0, 0.05, "A common rule of thumb. Real rates differ by county."),
    ("ins_pct", "Home insurance (% of home value per year)", 0.0, 2.0, 0.05, "A common rule of thumb. Coastal and storm-prone counties cost more."),
    ("maint_pct", "Maintenance and repairs (% of home value per year)", 0.0, 3.0, 0.1, "The common '1% rule'."),
    ("close_pct", "Buying costs (% of price, paid once)", 0.0, 6.0, 0.5, "Lender and title fees."),
    ("sell_pct", "Selling costs (% of sale price, paid once)", 0.0, 10.0, 0.5, "Mostly agent commissions."),
    ("appr_pct", "Home price growth (% per year)", -5.0, 10.0, 0.5, "Your guess. Prices can fall."),
    ("rent_growth_pct", "Rent growth (% per year)", -5.0, 10.0, 0.5, "Your guess."),
    ("invest_pct", "Return if that cash were invested instead (% per year)", 0.0, 12.0, 0.5, "The down payment and buying costs could have earned this elsewhere."),
]


def _sync():
    ss = st.session_state
    new = {k: float(ss["rb_" + k]) for k, *_ in SPEC}
    new["term"] = int(ss["rb_term"])
    new["years"] = int(ss["rb_years"])
    ss.rb = new


def _reset():
    st.session_state.rb = core.default_assumptions()


def _money(x):
    return f"${x:,.0f}"


def render():
    ss = st.session_state
    st.title("Rent vs. buy")
    st.write("Pick a county and see whether renting or buying costs less over the time you plan to stay. "
             "The home price and the rent are real county figures; everything else is an assumption you can change.")

    res = core.compute().set_index("fips", drop=False)
    ready = core.readiness() is None
    if ss.rb_fips not in res.index:
        ranked = res[res.eligible]
        ss.rb_fips = ranked.fips.iloc[0] if (ready and len(ranked)) else "05007"  # Benton County, AR if nothing is ranked yet
    st.subheader("1. Choose a county")
    core.county_picker(res, "rb_fips")
    row = res.loc[ss.rb_fips]
    price, rent = float(row["home_value"]), row["rent"]
    st.caption(f"{row['label']}. Typical home value {_money(price)} (Zillow Home Value Index, Dec 2025). "
               + ("No rent estimate for this county." if pd.isna(rent) else f"Typical rent {_money(rent)} per month (Zillow Observed Rent Index, Sep 2026)."))
    if pd.isna(rent):
        st.info("Zillow has no rent estimate for this county, so it cannot be compared. Choose another county.")
        return

    # ---- assumptions (widgets are views of the stored values) ----------------------------------
    st.subheader("2. Your assumptions")
    for k, *_ in SPEC:
        ss["rb_" + k] = float(ss.rb[k])
    ss["rb_term"], ss["rb_years"] = int(ss.rb["term"]), int(ss.rb["years"])
    rate, rate_date = core.latest_rate()
    with st.expander("Change the assumptions", expanded=True):
        c1, c2 = st.columns(2)
        c1.radio("Loan term (years)", [15, 30], horizontal=True, key="rb_term", on_change=_sync)
        c2.slider("How long you plan to stay (years)", 1, rb.MAX_YEARS, key="rb_years", on_change=_sync)
        cols = st.columns(2)
        for i, (k, label, lo, hi, step, hlp) in enumerate(SPEC):
            cols[i % 2].slider(label, lo, hi, step=step, key="rb_" + k, help=hlp, on_change=_sync)
        st.button("Reset assumptions", on_click=_reset)
        st.caption(f"The mortgage rate starts at {rate:.2f}%, the 30-year fixed average for the week of {rate_date:%b %d, %Y} "
                   "(FRED MORTGAGE30US). The other starting values are common rules of thumb, not county data.")
    a = rb.Assumptions(**ss.rb)
    r = rb.analyze(price, float(rent), a)

    # ---- result ----------------------------------------------------------------------------------
    st.subheader("3. The result")
    gap = r["horizon_gap"]
    cheaper = "buying" if gap > 0 else "renting"
    st.success(f"Over {a.years} year{'s' if a.years != 1 else ''}, **{cheaper} costs about {_money(abs(gap))} less** in {row['county']}, {row['state']}. "
               + (f"Buying first costs less than renting after about **{r['breakeven']} years**." if r["breakeven"]
                  else f"With these assumptions buying never costs less than renting within {rb.MAX_YEARS} years."))
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Rent per month", _money(r["rent_monthly"]))
    m2.metric("Own per month", _money(r["owner_monthly"]))
    m3.metric("Price-to-rent", f"{r['price_to_rent']:.1f}", help="Home price divided by a year of rent. Higher means renting looks relatively cheaper.")
    m4.metric("Break-even", f"{r['breakeven']} years" if r["breakeven"] else f"over {rb.MAX_YEARS} years")
    salary = float(row["salary"])
    st.caption(f"Share of the state salary in the county table ({_money(salary)} per year, before tax): renting uses "
               f"{12 * r['rent_monthly'] / salary * 100:.0f}% and owning uses {12 * r['owner_monthly'] / salary * 100:.0f}%. "
               "A common guideline is to keep housing under about 30%.")

    # monthly cost chart
    fig = go.Figure()
    for (name, v), color in zip(r["parts"].items(), OWN_PARTS):
        fig.add_bar(x=["Own"], y=[v], name=name, marker_color=color, marker_line=dict(color="#f7f4e6", width=2),
                    hovertemplate=name + ": $%{y:,.0f} per month<extra></extra>")
    fig.add_bar(x=["Rent"], y=[r["rent_monthly"]], name="Rent", marker_color=RENT_COLOR,
                hovertemplate="Rent: $%{y:,.0f} per month<extra></extra>")
    fig.update_layout(barmode="stack", title="Monthly cost, year one")
    fig.update_yaxes(title="Dollars per month", tickprefix="$", tickformat=",")
    fig.update_xaxes(title="")
    core.plot_layout(fig, 420, legend=True).update_layout(legend=dict(orientation="h", y=-0.25))
    # cumulative cost chart
    fig2 = go.Figure()
    fig2.add_scatter(x=r["years"], y=r["rent"], name="Rent", mode="lines", line=dict(color=RENT_COLOR, width=2.5),
                     hovertemplate="Year %{x}: renting has cost $%{y:,.0f}<extra></extra>")
    fig2.add_scatter(x=r["years"], y=r["buy"], name="Buy", mode="lines", line=dict(color=BUY_COLOR, width=2.5),
                     hovertemplate="Year %{x}: buying has cost $%{y:,.0f} net<extra></extra>")
    fig2.add_vline(x=a.years, line=dict(color="#666666", width=1, dash="dot"), annotation_text="your stay",
                   annotation_position="top left")
    fig2.update_layout(title="Total cost over time")
    fig2.update_xaxes(title="Years", dtick=5, range=[0, rb.MAX_YEARS])
    fig2.update_yaxes(title="Dollars spent so far", tickprefix="$", tickformat=",")
    core.plot_layout(fig2, 420, legend=True).update_layout(legend=dict(orientation="h", y=-0.25))
    c1, c2 = st.columns(2)
    c1.plotly_chart(fig, width="stretch")
    c2.plotly_chart(fig2, width="stretch")
    st.caption("Left: what each choice costs per month in year one. Right: the total spent after each year; the dotted line marks how long you plan to stay, "
               "and buying is counted net of selling the home. Buying: down payment, buying costs, mortgage payments, tax, insurance and maintenance, minus what the sale brings in after the loan and "
               "selling costs, plus what the up-front cash could have earned invested. Renting: the rent paid, which rises every year. "
               "The page does not invest the monthly difference between the two.")

    # ---- your best counties ----------------------------------------------------------------------------
    st.subheader("4. In your best-matching counties")
    if not ready:
        st.info("Once your answers on the first page can be scored, this table shows rent vs. buy for your top counties.")
    else:
        top = res[res.eligible & res.rent.notna()].sort_values("rank").head(25)
        rows = []
        for _, c in top.iterrows():
            x = rb.analyze(float(c["home_value"]), float(c["rent"]), a)
            rows.append({"Rank": int(c["rank"]), "County": f"{c['county']}, {c['state']}", "Home value ($)": c["home_value"],
                         "Rent ($ per month)": c["rent"], "Owning ($ per month, year 1)": round(x["owner_monthly"]),
                         "Price-to-rent ratio": round(x["price_to_rent"], 1),
                         "Break-even (years)": x["breakeven"] if x["breakeven"] else None,
                         f"Cheaper over {a.years} years": "Buying" if x["horizon_gap"] > 0 else "Renting"})
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch", column_config={
            "Home value ($)": st.column_config.NumberColumn(format="$%d"), "Rent ($ per month)": st.column_config.NumberColumn(format="$%d"),
            "Owning ($ per month, year 1)": st.column_config.NumberColumn(format="$%d"),
            "Break-even (years)": st.column_config.NumberColumn(help="Blank means buying does not catch up within 30 years.", format="%d")})
        st.caption("Uses your assumptions above and each county's own home value and rent. Counties without a rent estimate are skipped.")

    # ---- the mortgage rate ---------------------------------------------------------------------------------
    st.subheader("5. Mortgage rates over time")
    m = core.load_mortgage()
    fig3 = go.Figure(go.Scatter(x=m.date, y=m.rate, mode="lines", line=dict(color=core.COLORS[0], width=2),
                                hovertemplate="%{x|%b %d, %Y}: %{y:.2f}%<extra></extra>"))
    fig3.add_hline(y=a.rate, line=dict(color="#666666", width=1, dash="dot"), annotation_text="rate you are assuming", annotation_position="top left")
    fig3.update_layout(title="30-year fixed mortgage rate, weekly average")
    fig3.update_yaxes(title="Interest rate (% per year)", ticksuffix="%")
    fig3.update_xaxes(title="")
    core.plot_layout(fig3, 340)
    st.plotly_chart(fig3, width="stretch")
    st.caption("Source: Federal Reserve Bank of St. Louis, FRED series MORTGAGE30US (Freddie Mac Primary Mortgage Market Survey), "
               f"latest week {rate_date:%b %d, %Y}.")
