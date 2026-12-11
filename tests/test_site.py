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

# ---- quiz submission changes the weights shown ------------------------------------------------------------------------
at = AppTest.from_string("import core\ncore.init_state()\nfrom views import priorities\npriorities.render()", default_timeout=90).run()
at.radio(key="q_rent").set_value(4)
at.radio(key="q_weather").set_value(0)
at.button[0].click().run()
p = at.session_state["points"]
check("quiz answers are saved as points", p["rent"] == 4 and p["weather"] == 0 and at.session_state["answered"], str(p))
shown = {row["Factor"]: row["Weight (%)"] for row in at.dataframe[0].value.to_dict("records")}
check("weights table equals answers/total", abs(shown["Rent"] - 100 * 4 / sum(p.values())) < 0.06 and shown["Comfortable weather"] == 0)
at = AppTest.from_string("import core\ncore.init_state()\nfrom views import priorities\npriorities.render()", default_timeout=90).run()
at.radio(key="q_family").set_value(3)
at.button[0].click().run()
check("family weight without a family county is rejected", at.error and not at.session_state["answered"])
at.selectbox(key="quiz_fam").set_value("48201")
at.button[0].click().run()
check("family weight with a county (Harris TX) is accepted and shown", at.session_state["answered"] and at.session_state["family_fips"] == "48201" and not at.error)
at = AppTest.from_string("import core\ncore.init_state()\nfrom views import priorities\npriorities.render()", default_timeout=90).run()
at.radio[0].set_value("Use sliders").run()
at.slider(key="s_rent").set_value(10)
at.slider(key="s_family").set_value(0)
at.button[0].click().run()
check("slider mode saves points and weights", at.session_state["points"]["rent"] == 10 and at.session_state["answered"] and not at.exception)

print(f"\n{sum(ok)} of {len(ok)} checks passed")
sys.exit(0 if all(ok) else 1)
