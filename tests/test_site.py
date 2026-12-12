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

print(f"\n{sum(ok)} of {len(ok)} checks passed")
sys.exit(0 if all(ok) else 1)
