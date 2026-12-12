"""Checks that the website follows its own methodology page.  Run: .venv/bin/python tests/test_site.py"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import core  # noqa: E402

ok = []
def check(name, cond, extra=""):
    ok.append(bool(cond)); print(("PASS " if cond else "FAIL ") + name + (f"  {extra}" if extra else ""))

# ---- data ----------------------------------------------------------------------------------------------
d = core.load_data()
check("795 counties, fips unique text with leading zeros", len(d) == 795 and d.fips.is_unique and d.fips.str.len().eq(5).all() and "05007" in set(d.fips))
b = d[d.fips == "05007"].iloc[0]
check("Benton County AR: rent 1607, job +16.31, real salary 80899, disasters 6",
      b.rent == 1607 and abs(b.job_outlook - 16.31) < 0.01 and b.real_salary == 80899 and b.disasters == 6)
check("Benton County monthly temps are Arkansas (Jan ~37F, Jul ~79F)", 35 < b.jan < 39 and 77 < b.jul < 82, f"{b.jan}, {b.jul}")
check("Miami-Dade warmer than Anchorage in January", d[d.fips == "12086"].jan.iloc[0] > d[d.fips == "02020"].jan.iloc[0] + 30)

# ---- scoring recomputed independently ------------------------------------------------------------------------
pts = {"real_salary": 4, "price_to_income": 3, "cost_of_living": 0, "rent": 2, "job_outlook": 1, "weather": 3, "family": 2, "disasters": 0}
res = core._compute(tuple(sorted(pts.items())), 60, 80, "05007")
tot = sum(pts.values())
x = d.copy()
mm = x[core.MONTHS]
x["comfy"] = ((mm >= 60) & (mm <= 80)).sum(axis=1).where(mm.notna().all(axis=1))
x["fam"] = core.haversine_miles(b.lat, b.lon, x.lat, x.lon).round(0)
def pct(v, higher):
    g = v if higher else -v
    return (g.rank() - 1) / (g.notna().sum() - 1) * 100
fit = (4 * pct(x.real_salary, 1) + 3 * pct(x.price_to_income, 0) + 2 * pct(x.rent, 0) + 1 * pct(x.job_outlook, 1)
       + 3 * pct(x.comfy, 1) + 2 * pct(x.fam, 0)) / tot
x["fit"] = fit.where(x[["real_salary", "price_to_income", "rent", "job_outlook", "comfy", "fam"]].notna().all(axis=1))
m = res.merge(x[["fips", "fit"]], on="fips", suffixes=("", "_ind"))
r = m[m.eligible]
check("fit score equals an independent recomputation (all ranked counties)", np.allclose(r.fit, r.fit_ind), f"n={len(r)}")
check("excluded counties have blank fit and the same set as independent check", set(m[~m.eligible].fips) == set(m[m.fit_ind.isna()].fips))
check("fit scores are within 0-100", r.fit.between(0, 100).all())
check("ranks are 1..n in fit order", (r["rank"].astype(int).tolist() == list(range(1, len(r) + 1))) and r.fit.is_monotonic_decreasing)
check("family county has distance 0 and is not excluded for it", res[res.fips == "05007"].family_miles.iloc[0] == 0)
w = core.weights_from_points(pts)
check("weights add to 100% and match points", abs(sum(w.values()) - 1) < 1e-12 and all(abs(w[k] - pts[k] / tot) < 1e-12 for k in pts))
check("DC (no weather record) ranks when weather weight is 0",
      core._compute(tuple(sorted((pts | {"weather": 0}).items())), 60, 80, "05007").set_index("fips").loc["11001", "eligible"])
res0 = core._compute(tuple(sorted((core.DEFAULT_POINTS).items())), 55, 80, None)
dc = res0[res0.fips == "11001"].iloc[0]
check("DC (no NOAA record) is left out when weather counts", not dc.eligible)
res_nw = core._compute(tuple(sorted((core.DEFAULT_POINTS | {"weather": 0, "rent": 0}).items())), 55, 80, None)
check("DC is ranked when weather and rent weights are 0", bool(res_nw[res_nw.fips == "11001"].eligible.iloc[0]))
check("Connecticut is left out only when family counts", res0[res0.state == "CT"].eligible.all() and
      not core._compute(tuple(sorted((core.DEFAULT_POINTS | {"family": 3}).items())), 55, 80, "05007").query("state == 'CT'").eligible.any())

# ---- every page runs without an error ---------------------------------------------------------------------------
for page in ["priorities", "rankings", "compare", "charts", "map", "method"]:
    at = AppTest.from_string(f"import core\ncore.init_state()\nfrom views import {page}\n{page}.render()", default_timeout=90)
    at.session_state["answered"] = True
    at.run()
    check(f"page '{page}' renders with no exception", not at.exception, [e.value for e in at.exception])

# ---- the input page: answers update the weights at once -----------------------------------------------------------------
PAGE = "import core\ncore.init_state()\nfrom views import priorities\npriorities.render()"
def fresh():
    return AppTest.from_string(PAGE, default_timeout=90).run()
def shown_weights(at):
    return {r["Factor"]: r["Weight (%)"] for r in at.dataframe[0].value.to_dict("records")}

at = fresh()
at.radio(key="q_rent").set_value(4).run()
at.radio(key="q_weather").set_value(0).run()
p = at.session_state["points"]
check("quiz answers update the points straight away (no submit)", p["rent"] == 4 and p["weather"] == 0 and at.session_state["answered"], str(p))
sw = shown_weights(at)
check("weights table equals answers/total", abs(sw["Rent"] - 100 * 4 / sum(p.values())) < 0.06 and sw["Comfortable weather"] == 0)
check("weights shown add to 100%", abs(sum(sw.values()) - 100) < 0.2, str(sum(sw.values())))

# all-to-zero switch
at.button(key="zero_all").click().run()
check("'Set every factor to 0' zeroes every answer", all(v == 0 for v in at.session_state["points"].values()) and all(r.value == 0 for r in at.radio if r.key and r.key.startswith("q_")))
check("all-zero shows a plain warning and no matches, no exception", len(at.warning) >= 1 and not at.exception)
sw = shown_weights(at)
check("all-zero weights show as 0.0% each", all(v == 0 for v in sw.values()))
at.radio(key="q_rent").set_value(4).run()
at.radio(key="q_real_salary").set_value(2).run()
p = at.session_state["points"]
check("after zeroing, raising two factors gives exactly those two weights", {k: v for k, v in p.items() if v} == {"rent": 4, "real_salary": 2})
sw = shown_weights(at)
check("weights are 66.7% and 33.3%", sw["Rent"] == 66.7 and sw["Real salary"] == 33.3, str(sw))
check("matches appear again", "best matches" in " ".join(m.value for m in at.subheader).lower() and not any("Every factor is 0" in w.value for w in at.warning))

# slider mode, conversion, presets
at.radio(key="mode").set_value("Use sliders").run()
check("switching to sliders keeps the same proportions (4 of 4 -> 10 of 10)", at.session_state["slider_pts"]["rent"] == 10 and at.session_state["points"]["rent"] == 10, str(at.session_state["slider_pts"]))
at.slider(key="s_job_outlook").set_value(10).run()
check("slider change updates points and weights", at.session_state["points"]["job_outlook"] == 10 and not at.exception)
at.button(key="preset_Budget saver").click().run()
p = at.session_state["points"]
check("preset sets its factors and zeroes the rest", p["rent"] == 10 and p["price_to_income"] == 10 and p["cost_of_living"] == 8 and p["weather"] == 0, str(p))
at.button(key="equal").click().run()
check("equal weights button: 7 factors equal, family 0", len(set(v for k, v in at.session_state["points"].items() if k != "family")) == 1 and at.session_state["points"]["family"] == 0)

# sound + balloons button
at = fresh()
at.button(key="celebrate").click().run()
check("'Show my best counties' (sound on) runs without an error", not at.exception and at.session_state["celebrated"])
check("chime is a valid WAV file", core.chime_wav()[:4] == b"RIFF" and len(core.chime_wav()) > 10000)

# family picker
at = fresh()
at.radio(key="q_family").set_value(3).run()
check("family > 0 without a county shows a warning and no ranking", any("family" in w.value.lower() for w in at.warning) and not at.exception)
check("family picker (state box) appears", at.selectbox(key="fam_state") is not None)
at.selectbox(key="fam_state").set_value("AR").run()
check("county box lists only counties of that state", all(("County" in str(o) or "Parish" in str(o) or "Borough" in str(o) or o == "Choose a county" or "City" in str(o)) for o in at.selectbox(key="fam_county").options), str(at.selectbox(key="fam_county").options[:3]))
at.selectbox(key="fam_county").set_value("05007").run()
check("family county Benton AR accepted; ranking returns", at.session_state["family_fips"] == "05007" and not any("family" in w.value.lower() for w in at.warning) and not at.exception)
at.selectbox(key="fam_state").set_value("TX").run()
check("changing the state clears the county", at.session_state["family_fips"] is None)

# every page handles all-zero and missing-family states
for page in ["rankings", "compare", "charts", "map", "method"]:
    for label, pts in [("all zero", {k: 0 for k in core.FKEYS}), ("family without county", core.DEFAULT_POINTS | {"family": 3})]:
        at2 = AppTest.from_string(f"import core\ncore.init_state()\nfrom views import {page}\n{page}.render()", default_timeout=90)
        at2.session_state["points"] = dict(pts)
        at2.run()
        check(f"page '{page}' handles {label} without an error", not at2.exception, [e.value for e in at2.exception])

# ---- dealbreakers ---------------------------------------------------------------------------------------------------
dpts = tuple(sorted(core.DEFAULT_POINTS.items()))
base = core._compute(dpts, 55, 80, None)
db = core._compute(dpts, 55, 80, None, (("rent", "max", 1200.0),), ())
ranked_db, ranked_base = db[db.eligible], base[base.eligible]
indep = set(d[(d.rent <= 1200)].fips) & set(ranked_base.fips)
check("rent dealbreaker keeps exactly the counties with rent <= 1200 (independent filter)", set(ranked_db.fips) == indep, f"{len(indep)} counties")
check("every ranked county satisfies the rent limit", (ranked_db.rent <= 1200).all())
m = ranked_db.merge(base[["fips", "fit"] + [c for c in base.columns if c.startswith("score_")]], on="fips", suffixes=("", "_b"))
check("dealbreakers do not change any survivor's fit score", np.allclose(m.fit, m.fit_b))
check("dealbreakers do not change any percentile score", all(np.allclose(m["score_" + k], m["score_" + k + "_b"], equal_nan=True) for k in core.FKEYS))
check("ranks restart at 1 and are consecutive among survivors", ranked_db["rank"].astype(int).tolist() == list(range(1, len(ranked_db) + 1)))
check("removed counties have a reason that names the rent limit", db[(~db.db_ok) & db.values_ok].db_fail.str.contains("rent").all())

zero_rent = tuple(sorted((core.DEFAULT_POINTS | {"rent": 0}).items()))
r0 = core._compute(zero_rent, 55, 80, None, (("rent", "max", 99999.0),), ())
nan_rent = set(d[d.rent.isna()].fips)
check("a blank value fails a dealbreaker even when that factor's weight is 0", nan_rent and not r0[r0.fips.isin(nan_rent)].eligible.any() and r0[~r0.fips.isin(nan_rent)].eligible.sum() > 0)

st_ = core._compute(dpts, 55, 80, None, (), ("CA", "TX"))
check("avoid-list states are never ranked", not st_[st_.state.isin(["CA", "TX"]) & st_.eligible].shape[0] and st_.eligible.sum() == base[~base.state.isin(["CA", "TX"])].eligible.sum())

fam = core._compute(dpts, 55, 80, "05007", (("family", "max", 100.0),), ())
check("family distance dealbreaker works with family weight 0 (within 100 miles of Benton AR)", fam.eligible.any() and (fam[fam.eligible].family_miles <= 100).all() and "05007" in set(fam[fam.eligible].fips))
wx = core._compute(dpts, 55, 80, None, (("weather", "min", 8.0),), ())
check("weather dealbreaker keeps only counties with >= 8 comfortable months", wx.eligible.any() and (wx[wx.eligible].comfy_months >= 8).all())
two = core._compute(dpts, 55, 80, None, (("rent", "max", 1500.0), ("disasters", "max", 5.0), ("job_outlook", "min", 0.0)), ())
check("several dealbreakers all apply together", (two[two.eligible].rent <= 1500).all() and (two[two.eligible].disasters <= 5).all() and (two[two.eligible].job_outlook >= 0).all() and two.eligible.sum() < base.eligible.sum())

# UI
at = fresh()
at.checkbox(key="dbon_rent").check().run()
at.number_input(key="dbv_rent").set_value(1200).run()
check("dealbreaker checkbox and limit are saved", at.session_state["db_on"]["rent"] and at.session_state["db_val"]["rent"] == 1200 and not at.exception)
check("page tells the visitor how many counties pass", any("pass your dealbreakers" in c.value for c in at.caption), "")
at.multiselect(key="dbstates").set_value(["TX"]).run()
check("avoid-state list is saved", at.session_state["db_states"] == ["TX"])
at.button(key="db_clear").click().run()
check("'Clear all dealbreakers' switches everything off", not any(at.session_state["db_on"].values()) and at.session_state["db_states"] == [] and at.session_state["db_val"]["rent"] == 1500)

at = fresh()
at.checkbox(key="dbon_family").check().run()
check("family dealbreaker without a family county asks for one", any("family" in w.value.lower() for w in at.warning) or any("family" in c.value.lower() for c in at.caption))
check("family picker appears when the family dealbreaker is on", at.selectbox(key="fam_state") is not None)

# over-strict limits: every page copes
harsh = {"db_on": {d["key"]: (d["key"] == "rent") for d in core.DEALBREAKERS}, "db_val": {d["key"]: d["default"] for d in core.DEALBREAKERS} | {"rent": 0}}
for page in ["priorities", "rankings", "compare", "charts", "map", "method"]:
    a2 = AppTest.from_string(f"import core\ncore.init_state()\nfrom views import {page}\n{page}.render()", default_timeout=90)
    a2.session_state["db_on"], a2.session_state["db_val"] = harsh["db_on"], harsh["db_val"]
    a2.run()
    check(f"page '{page}' copes when dealbreakers remove every county", not a2.exception, [e.value for e in a2.exception])
    if page == "rankings":
        check("rankings explains that dealbreakers removed every county", any("remove every county" in w.value for w in a2.warning))
mild = {"db_on": {d["key"]: (d["key"] == "rent") for d in core.DEALBREAKERS}, "db_val": {d["key"]: d["default"] for d in core.DEALBREAKERS} | {"rent": 1200}}
for page in ["rankings", "compare", "charts", "map", "method"]:
    a3 = AppTest.from_string(f"import core\ncore.init_state()\nfrom views import {page}\n{page}.render()", default_timeout=90)
    a3.session_state["db_on"], a3.session_state["db_val"] = mild["db_on"], mild["db_val"]
    a3.run()
    check(f"page '{page}' runs with a dealbreaker on", not a3.exception, [e.value for e in a3.exception])
    if page == "rankings":
        check("rankings shows the active dealbreaker", any("Dealbreakers on" in i.value for i in a3.info))

# ---- compare page pickers ------------------------------------------------------------------------------------------------------
CMP = "import core\ncore.init_state()\nfrom views import compare\ncompare.render()"
c = AppTest.from_string(CMP, default_timeout=90).run()
top2 = base[base.eligible].fips.tolist()[:2]
check("compare starts on the visitor's top two counties", [c.session_state["cmp_a"], c.session_state["cmp_b"]] == top2 and not c.exception)
check("each side has a state box and a county box", all(c.selectbox(key=k) is not None for k in ["cmp_a_state", "cmp_a_county", "cmp_b_state", "cmp_b_county"]))
c.selectbox(key="cmp_a_state").set_value("TX").run()
best_tx = base[(base.state == "TX") & base.eligible].fips.iloc[0]
check("choosing a state selects its best-ranked county", c.session_state["cmp_a"] == best_tx, c.session_state["cmp_a"])
opts = c.selectbox(key="cmp_a_county").options
tx = base[base.state == "TX"]
check("county list has exactly the state's counties, alphabetical", len(opts) == len(tx) and opts == sorted(opts), f"{len(opts)} of {len(tx)}")
check("every county in the list shows its rank or 'not ranked'", all(("(rank " in o) or ("not ranked" in o) for o in opts))
bex = tx[tx.fips == "48029"].iloc[0]
check("rank shown for a county matches the ranking (Bexar TX)", f"Bexar County (rank {int(bex['rank'])})" in opts, f"rank {bex['rank']}")
c.selectbox(key="cmp_a_county").set_value("48201").run()
check("choosing a county (Harris TX) sets side A", c.session_state["cmp_a"] == "48201" and not c.exception)
c.selectbox(key="cmp_b_state").set_value("AR").run()
c.selectbox(key="cmp_b_county").set_value("05007").run()
check("side B set to Benton AR; table has both names", c.session_state["cmp_b"] == "05007" and any("Harris County, TX" in str(t.value.columns.tolist()) for t in c.dataframe) and any("Benton County, AR" in str(t.value.columns.tolist()) for t in c.dataframe))
c.button[1].click().run()
check("swap A and B", c.session_state["cmp_a"] == "05007" and c.session_state["cmp_b"] == "48201")
c.button[0].click().run()
check("'Use my top two matches' resets to the ranking's top two", [c.session_state["cmp_a"], c.session_state["cmp_b"]] == top2)
c.selectbox(key="cmp_b_state").set_value(base[base.fips == top2[0]].state.iloc[0]).run()
c.selectbox(key="cmp_b_county").set_value(top2[0]).run()
check("same county on both sides gives a warning, not an error", any("different counties" in w.value for w in c.warning) and not c.exception)
c = AppTest.from_string(CMP, default_timeout=90)
c.session_state["points"] = {k: 0 for k in core.FKEYS} | {"rent": 2}
c.session_state["db_on"] = {d["key"]: d["key"] == "rent" for d in core.DEALBREAKERS}
c.session_state["db_val"] = {d["key"]: d["default"] for d in core.DEALBREAKERS} | {"rent": 1000}
c.run()
check("compare works when few counties are ranked (dealbreakers on)", not c.exception)
c.selectbox(key="cmp_a_state").set_value("CA").run()
check("a state with no ranked county still selects a county (not ranked)", c.session_state["cmp_a"] in set(d[d.state == "CA"].fips) and not c.exception)

print(f"\n{sum(ok)} of {len(ok)} checks passed")
sys.exit(0 if all(ok) else 1)
