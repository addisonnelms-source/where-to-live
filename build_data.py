"""Build the data files the website reads.

Run from the project folder:  .venv/bin/python build_data.py

Inputs (never edited): data_raw/
Outputs (committed to GitHub and read by the app): data/
  county_factors.csv       one row per county, one column per factor
  county_monthly_temp.csv  ten-year average temperature of each calendar month

Every join prints how many counties received a value, and the value for
Benton County, Arkansas (FIPS 05007), so each join can be checked by eye.
"""
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).parent
RAW = ROOT / "data_raw"
OUT = ROOT / "data"
OUT.mkdir(exist_ok=True)
BENTON = "05007"


def report(df, col, label):
    """Print join coverage and the Benton County value."""
    n = int(df[col].notna().sum())
    val = df.loc[df.fips == BENTON, col].iloc[0]
    print(f"  {label:<34} {n:>3} of {len(df)} counties have a value; Benton County, AR = {val}")


# 1. Base table: the county table from class (FIPS is text so 05007 keeps its zero)
base = pd.read_csv(RAW / "counties_2026-10-22.csv", dtype={"fips": str})
assert len(base) == 795 and base.fips.is_unique and base.fips.str.len().eq(5).all()
df = base.copy()
print(f"Base county table: {len(df)} counties")

# 2. Rent: Zillow Observed Rent Index, county level, September 2026
z = pd.read_csv(RAW / "zillow_zori_county_2026-11-03.csv", dtype=str)
z["fips"] = z["StateCodeFIPS"].str.zfill(2) + z["MunicipalCodeFIPS"].str.zfill(3)
z["rent"] = pd.to_numeric(z["2026-09-30"]).round(0)
df = df.merge(z[["fips", "rent"]].drop_duplicates("fips"), on="fips", how="left")
report(df, "rent", "Rent (Zillow, Sep 2026)")

# 3. Job outlook: USDA ERS employed residents, 2018 to 2023, percent change
u = pd.read_excel(RAW / "Unemployment2023_2026-11-03.xlsx", header=4, dtype={"FIPS_Code": str})
u["fips"] = u["FIPS_Code"].str.zfill(5)
u["job_outlook"] = ((u["Employed_2023"] / u["Employed_2018"] - 1) * 100).round(2)
df = df.merge(u[["fips", "job_outlook"]].drop_duplicates("fips"), on="fips", how="left")
report(df, "job_outlook", "Job outlook (USDA ERS, 2018-23)")

# 4. County centre point (for family distance and the map): Census 2025 gazetteer
g = pd.read_csv(RAW / "2025_Gaz_counties_national_2026-10-22.txt", sep="|", dtype=str)
g.columns = g.columns.str.strip()
g["fips"] = g["GEOID"].str.zfill(5)
g["lat"] = pd.to_numeric(g["INTPTLAT"])
g["lon"] = pd.to_numeric(g["INTPTLONG"])
df = df.merge(g[["fips", "lat", "lon"]], on="fips", how="left")
report(df, "lat", "County centre point (gazetteer 2025)")

# 5. Disaster risk: FEMA declarations since 2015, one count per disaster per county.
#    Biological (COVID-19) declarations are dropped because they covered every county.
f = pd.read_csv(RAW / "fema_disaster_declarations_2026-11-03.csv", dtype=str)
f["fips"] = f["fipsStateCode"].str.zfill(2) + f["fipsCountyCode"].str.zfill(3)
f = f[(f["fipsCountyCode"].fillna("000") != "000") & (f["incidentType"] != "Biological")]
f = f[pd.to_datetime(f["declarationDate"]).dt.year >= 2015]
counts = f.drop_duplicates(["disasterNumber", "fips"]).groupby("fips").size().rename("disasters")
df = df.merge(counts, left_on="fips", right_index=True, how="left")
df["disasters"] = df["disasters"].fillna(0).astype(int)  # no declaration means zero, a real value
report(df, "disasters", "Disaster declarations (FEMA, 2015+)")

# 6. Weather: NOAA nClimDiv monthly county temperature, 2015 to 2024.
#    NOAA numbers states in its own order (Arkansas = 03). Translate to Census order first.
noaa_order = (  # state order from NOAA's county-readme.txt, codes 01 to 50
    "AL AZ AR CA CO CT DE FL GA ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY "
    "NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY HI AK"
).split()
assert len(noaa_order) == 50
usps_to_census = g.assign(st=g["GEOID"].str[:2]).drop_duplicates("USPS").set_index("USPS")["st"]
noaa_to_census = {f"{i + 1:02d}": usps_to_census[s] for i, s in enumerate(noaa_order)}
assert noaa_to_census["03"] == "05", "Arkansas must translate from NOAA 03 to Census 05"

rows = []
with open(RAW / "climdiv-tmpccy-v1.0.0-20261207_2026-12-11.txt") as fh:
    for line in fh:
        code, vals = line[:11], line[11:]
        if code[5:7] != "02":  # element 02 = average temperature
            continue
        year = int(code[7:11])
        if not 2015 <= year <= 2024:
            continue
        temps = [float(vals[i * 7:(i + 1) * 7]) for i in range(12)]
        rows.append([noaa_to_census[code[:2]] + code[2:5], year] + temps)
months = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
t = pd.DataFrame(rows, columns=["fips", "year"] + months)
t[months] = t[months].where(t[months] > -99)  # -99.99 marks a missing month
monthly = t.groupby("fips")[months].mean().round(1).reset_index()
monthly = monthly[monthly.fips.isin(df.fips)]
df["has_temp"] = df.fips.isin(monthly.dropna().fips).map({True: 1.0, False: np.nan})
report(df, "has_temp", "Weather (NOAA, 2015-24)")
bt = monthly[monthly.fips == BENTON][months].iloc[0].tolist()
print(f"  Benton County monthly average temperatures (F): {bt}")
df = df.drop(columns="has_temp")

# 7. Mortgage rate for the Rent vs. Buy page: FRED weekly 30-year fixed average, 2016 onward
m = pd.read_csv(RAW / "MORTGAGE30US_2026-10-22.csv", dtype=str)
m.columns = ["date", "rate"]
m["rate"] = pd.to_numeric(m["rate"], errors="coerce")  # FRED marks a missing week with "."
m = m.dropna()
m = m[m["date"] >= "2016-01-01"]
m.to_csv(OUT / "mortgage_rate.csv", index=False)
print(f"  Mortgage rate (FRED MORTGAGE30US)  {len(m)} weekly values, latest {m.date.iloc[-1]} = {m.rate.iloc[-1]}%")

# 8. Save
cols = ["fips", "county", "state", "metro", "label", "real_salary", "price_to_income",
        "cost_of_living", "home_value", "salary", "years_to_buy", "rent", "job_outlook",
        "disasters", "lat", "lon"]
df[cols].to_csv(OUT / "county_factors.csv", index=False)
monthly.to_csv(OUT / "county_monthly_temp.csv", index=False)
print(f"\nSaved data/county_factors.csv ({len(df)} rows), data/county_monthly_temp.csv ({len(monthly)} rows), data/mortgage_rate.csv ({len(m)} rows)")
