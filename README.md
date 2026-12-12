# Where Should a Finance Graduate Live?

A Streamlit website that ranks 795 US counties by how well each fits what a visitor cares about, and compares any two counties side by side. Built for FINN 43203, Financial Data Analytics I (Sam M. Walton College of Business, University of Arkansas).

**Live site:** https://where-to-live-addison-n.streamlit.app

**Pages:** Find my county (quiz or sliders with live weights, a one-click "set every factor to 0" switch, presets, optional dealbreaker limits, a state-then-county family picker, and an optional cash-register "cha-ching" sound), Rankings, Compare (state-then-county pickers), Rent vs. buy (cost of renting vs. owning with adjustable assumptions), Charts, Map, How this works. Green money theme with a ticker of your best matches.

## How it works in one paragraph
The visitor rates eight factors (real salary, home price vs. salary, cost of living, rent, job outlook, comfortable weather, closeness to family, disaster risk). Each rating becomes a weight (a factor's points divided by the total). Every county gets a 0 to 100 percentile score on each factor, and the **fit score** is the weighted average of those scores. The full method, every source and date, and the caveats are on the *How this works* page.

## Files
| Path | What it is |
|---|---|
| `app.py` | Website entry point (page navigation, theme) |
| `core.py` | Factor definitions, scoring, shared styling |
| `views/` | One file per page |
| `data/county_factors.csv`, `data/county_monthly_temp.csv` | The data the website reads |
| `build_data.py` | Joins the raw sources into `data/` by five-digit county code (raw files are not stored in this repository) |
| `tests/test_site.py` | Checks the fit score against an independent recomputation, the weights, the joins, and that every page runs |

## Run locally
```bash
pip install -r requirements.txt
streamlit run app.py
```

## Sources
Zillow Observed Rent Index (Sep 2026) and Home Value Index (Dec 2025); USDA Economic Research Service employment data (2018 to 2023); NOAA NCEI nClimDiv county temperatures (2015 to 2024); U.S. Census Bureau 2025 county gazetteer; FEMA OpenFEMA disaster declarations (2015 to Oct 2026); course county table (state salary and cost-of-living index); FRED MORTGAGE30US 30-year mortgage rate (Rent vs. buy page only).
