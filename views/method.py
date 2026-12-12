"""Page 6: How this works (data, sources, weights, fit score, caveats)."""
import pandas as pd
import streamlit as st

import core
import rentbuy
from core import ANSWERS, FACTORS, FBY, FKEYS


def render():
    ss = st.session_state
    res = core.compute()
    ranked = res[res.eligible]
    ready = core.readiness() is None
    w = core.weights_from_points(ss.points)
    st.title("How this works")
    st.write("This page explains the data, where each number comes from, how your answers become weights, "
             "how the fit score is computed, and what the score cannot tell you.")

    # ---- 1. data and sources ---------------------------------------------------------------------
    st.header("1. The data and its sources")
    st.write(f"The website covers the **{len(res)} US counties** in the course county table (one row per county, "
             "joined to every other source by the five-digit county code, which is kept as text so codes such as 05007 keep their leading zero). "
             "Each factor is one column. Three come from the county table itself and five come from new sources "
             "downloaded and joined by county code.")
    src = pd.DataFrame([{
        "Factor": f["label"], "What it measures": f["what"], "Unit": f["unit"],
        "Better when": {"higher": "higher", "lower": "lower"}[f["direction"]] if f["key"] != "weather" else "more months fall in your range",
        "Source": f["source"], "Date": f["date"], "Origin": f["origin"]} for f in FACTORS])
    st.table(src.set_index("Factor"))
    st.caption("Every raw file was saved unedited with its pull date; the processed table the website reads is data/county_factors.csv.")

    # ---- 2. answers -> weights --------------------------------------------------------------------
    st.header("2. How your answers become weights")
    st.markdown(
        "- **Quiz:** each answer is worth points: " + ", ".join(f"{ANSWERS[a]} = {a}" for a in ANSWERS) + ".\n"
        "- **Sliders:** you give each factor 0 to 10 points directly.\n"
        "- **Quick start buttons** only fill in the same points for you: 'Set every factor to 0' turns every answer to 0 so you can raise just the few factors you care about; "
        "'Equal weights' gives every factor except family distance the same points; the three presets fill in a typical set of priorities. "
        "Nothing is hidden: the points and weights always show on the first page.\n"
        "- **Family county:** if you give family closeness any points you choose your family's state and county; distance is then measured from that county.\n"
        "- **Weight = a factor's points ÷ the total points of all factors.** The eight weights always add up to 100%. "
        "A factor with 0 points has weight 0 and does not affect the ranking at all.")
    wt = pd.DataFrame({"Factor": [FBY[k]["label"] for k in FKEYS], "Your points": [ss.points[k] for k in FKEYS],
                       "Weight (%)": [round(w[k] * 100, 1) for k in FKEYS]})
    wt.loc[len(wt)] = ["Total", sum(ss.points.values()), round(sum(w.values()) * 100, 1)]
    st.dataframe(wt, hide_index=True, width="stretch")
    st.caption("These are the weights from your current answers"
               + ("" if ss.answered else " (you have not answered yet, so these are the defaults: equal weights, family distance 0)")
               + ". They match the bars on the first page.")

    # ---- 3. fit score ------------------------------------------------------------------------------
    st.header("3. How the fit score is computed")
    st.markdown(
        "1. **Percentile score for each factor, 0 to 100.** Counties are lined up from worst to best on the factor "
        "(for 'lower is better' factors such as rent, the cheapest county is best). The best county scores 100, the worst 0, and the rest are spread "
        "evenly by rank: score = (rank from the bottom − 1) ÷ (number of counties with a value − 1) × 100. Tied counties share the average rank.\n"
        "2. **Weighted average.** Fit score = Σ (weight × percentile score) over the factors with weight above 0. "
        "Because the weights add up to 100%, the fit score is also between 0 and 100.\n"
        "3. **Ranking.** Counties are sorted by fit score from highest to lowest; ties are broken alphabetically.\n\n"
        "**Dealbreakers (optional).** You can set hard limits (for example, rent at most $1,500, or never rank counties in certain states). "
        "A dealbreaker only removes counties from the ranking. It does not change any weight, any percentile score, or the fit score of the counties that remain, "
        "and the percentile scores are still measured against all counties in the table. A county with a blank value for a factor you set a limit on is removed too, "
        "because the limit cannot be checked, and a limit applies even to a factor whose weight is 0.\n\n"
        "Two factors depend on your answers: **comfortable weather** counts the calendar months whose ten-year average temperature falls between "
        f"your two temperatures (now {ss.t_low} to {ss.t_high} °F), and **close to family** is the straight-line distance (great-circle, in miles) "
        "between the centre points of the county and your family's county.")
    if not ready:
        st.info("The worked example appears once at least one factor has weight (and a family county, if family counts).")
    if len(ranked):
        top = ranked.iloc[0]
        ex = pd.DataFrame([{"Factor": FBY[k]["label"], "Value": core.fmt_value(k, top[FBY[k]["col"]]),
                            "Percentile score": round(top["score_" + k], 1), "Weight (%)": round(w[k] * 100, 1),
                            "Weight x score": round(top["part_" + k], 2)} for k in FKEYS if ss.points[k] > 0])
        st.markdown(f"**Worked example: {top['county']}, {top['state']}** (rank 1). The last column adds up to its fit score of **{top['fit']:.2f}**.")
        st.dataframe(ex, hide_index=True, width="stretch")
        st.caption(f"Check: {' + '.join(f'{v:.2f}' for v in ex['Weight x score'])} = {ex['Weight x score'].sum():.2f}.")

    # ---- 4. caveats ----------------------------------------------------------------------------------
    st.header("4. Caveats")
    left = res[~res.eligible] if ready else res.iloc[0:0]
    n_blank = int((~left.values_ok).sum()) if len(left) else 0
    n_db = int((left.values_ok & ~left.db_ok).sum()) if len(left) else 0
    st.markdown(
        f"- **Counties left out ({len(left)} of {len(res)} right now): {n_blank} for blank values and {n_db} by your dealbreakers.** "
        "A county is ranked only if it has a value for every factor you gave a weight above 0 and breaks none of your dealbreakers. "
        "A blank value would otherwise be treated as 'best' or 'worst' by accident, so the county is left out instead. "
        "The list below changes when your weights or dealbreakers change.\n"
        "- **Where the salary and cost-of-living numbers come from.** They come from the course's county table (the course data repository named above). "
        "The course file does not name the original publisher of those two state-level columns, so this site cannot either.\n"
        "- **Salary and cost of living are state-level.** Every county in a state shares the same salary and cost-of-living index, so those factors "
        "separate states, not counties inside a state. Real salary already contains the cost-of-living index, so weighting both counts cost of living twice.\n"
        "- **Percentiles are relative.** A score of 80 means better than about 80% of the counties in this table, not that the county is good in absolute terms. "
        f"The table holds {len(res)} counties, not all 3,000+ US counties.\n"
        "- **Rent** is the typical rent over all rental homes in the county, not for a particular apartment. Seven counties have no rent estimate.\n"
        "- **Job outlook** is the change in the number of employed residents from 2018 to 2023. It includes the pandemic years and says nothing about finance jobs in particular.\n"
        "- **Weather** uses average monthly temperature only. It ignores humidity, rain, snow, and extreme heat or cold. "
        "Washington, DC has no NOAA county record.\n"
        "- **Family distance** is a straight line between county centres, not a drive time. The 2025 gazetteer replaced Connecticut's eight counties with "
        "nine planning regions, so Connecticut cannot be given a distance and is left out whenever family closeness counts.\n"
        "- **Disaster risk** counts federal declarations since 2015. A declaration means a disaster was declared, not how bad it was. "
        "COVID-19 declarations are excluded because they covered every county.\n"
        "- **This is a screening tool, not financial advice.** It ranks places on the factors listed; it does not know your job offer, your taste, or your budget.")
    with st.expander(f"Counties left out of the ranking right now ({len(left)})"):
        if left.empty:
            st.write("None. Every county has a value for every factor you weighted and passes your dealbreakers.")
        else:
            lo = pd.DataFrame({"County": left["label"], "Why it is not ranked": [core.exclusion_reason(r) for _, r in left.iterrows()]})
            st.dataframe(lo, hide_index=True, width="stretch")

    # ---- 5. rent vs. buy (extra page) -----------------------------------------------------------------------
    st.header("5. The Rent vs. buy page")
    rate, rate_date = core.latest_rate()
    d = rentbuy.Assumptions(rate=rate)
    st.write("This extra page does not affect the ranking or the fit score. It compares the cost of renting and of buying in one county.")
    st.markdown(
        "**Data it uses.** The county's typical home value (Zillow Home Value Index, Dec 2025, from the county table), the county's typical rent "
        f"(Zillow Observed Rent Index, Sep 2026), and the 30-year fixed mortgage rate (Federal Reserve Bank of St. Louis, FRED series MORTGAGE30US, "
        f"week of {rate_date:%b %d, %Y}, {rate:.2f}%).")
    st.markdown(
        "**How it works.** For each year from 1 to 30:\n"
        "- **Cost of renting** = all the rent paid so far, with the rent rising by the rent-growth assumption each year.\n"
        "- **Cost of buying** = down payment + buying costs + every mortgage payment + property tax + insurance + maintenance, "
        "minus what the sale brings in (sale price − loan balance − selling costs), plus what the down payment and buying costs "
        "could have earned if invested instead. Tax, insurance and maintenance are a percentage of the home's value that year, and the home's value grows at the price-growth assumption.\n"
        "- **Monthly payment** = loan × r ÷ (1 − (1 + r)^−n), where r is the monthly rate and n the number of payments.\n"
        "- **Break-even** = the first year in which buying has cost no more than renting. **Price-to-rent ratio** = home value ÷ (12 × monthly rent).")
    assumptions = pd.DataFrame([
        ("Down payment", f"{d.down_pct:.0f}% of price"), ("Mortgage rate", f"{d.rate:.2f}% (latest FRED value)"), ("Loan term", f"{d.term} years"),
        ("Property tax", f"{d.tax_pct:.2f}% of home value per year"), ("Home insurance", f"{d.ins_pct:.2f}% of home value per year"),
        ("Maintenance and repairs", f"{d.maint_pct:.1f}% of home value per year"), ("Buying costs", f"{d.close_pct:.1f}% of price"),
        ("Selling costs", f"{d.sell_pct:.1f}% of sale price"), ("Home price growth", f"{d.appr_pct:.1f}% per year"),
        ("Rent growth", f"{d.rent_growth_pct:.1f}% per year"), ("Return on cash if invested instead", f"{d.invest_pct:.1f}% per year"),
        ("How long you stay", f"{d.years} years")], columns=["Assumption", "Starting value (you can change every one)"])
    st.table(assumptions.set_index("Assumption"))
    st.markdown(
        "**Caveats.** Everything in the table above except the mortgage rate is an assumption (a common rule of thumb), not county data: real property-tax, insurance "
        "and appreciation rates differ a lot between counties. The page ignores income-tax effects (such as the mortgage-interest deduction), mortgage insurance "
        "on small down payments, HOA fees, and moving costs, and it does not invest the monthly difference between renting and owning. "
        "The home value is a county-wide typical value and the rent is a typical rent across all rental homes, so one specific home or apartment will differ. "
        "The salary share uses the state-level salary in the county table, before tax.")
