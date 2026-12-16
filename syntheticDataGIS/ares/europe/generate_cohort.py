#!/usr/bin/env python3
"""Synthetic persons in real NUTS 3 regions of NL, ES, PL and AT with a known exposure-outcome truth.

Inputs  (this folder): boundaries_county.geojson, nuts3_lookup.csv, population_nuts3.csv, deprivation_nuts2.csv, health_nuts2_year.csv
        optional: eprtr_nuts3_year.csv (nuts3, year, industrial_index) once the E-PRTR extract exists
Outputs (<out dir>/cdm): person, observation_period, condition_occurrence, location, location_history,
        external_exposure CSVs in the layout build_cdm_europe.R reads, plus generator_truth.csv in <out dir>.
Persons, residences and outcomes are synthetic; the regional exposures are real (Eurostat, GISCO).
Usage: generate_cohort.py <out dir> [N]
"""
import hashlib, json, os, sys
import numpy as np, pandas as pd
from shapely.geometry import shape, Point

here = os.path.dirname(os.path.abspath(__file__))
out = sys.argv[1]; N = int(sys.argv[2]) if len(sys.argv) > 2 else 30_000
SEED = 20261216
YEARS = list(range(2018, 2024))
rng = np.random.default_rng(SEED)
os.makedirs(f"{out}/cdm", exist_ok=True)

lk = pd.read_csv(f"{here}/nuts3_lookup.csv").merge(pd.read_csv(f"{here}/population_nuts3.csv"), on="nuts3")
dep = pd.read_csv(f"{here}/deprivation_nuts2.csv")
depm = dep.pivot(index="nuts2", columns="year", values="deprivation_rate_pct").reindex(columns=YEARS)
depm = depm.T.interpolate(limit_direction="both").T            # a few NUTS 2 regions miss single years
lk["R"] = np.arange(len(lk))
dep_r = depm.loc[lk.nuts2].values                              # regions x years
assert not np.isnan(dep_r).any()

# health-system indicators (NUTS 2, annual); gaps are kept as gaps and produce no exposure row
hl = pd.read_csv(f"{here}/health_nuts2_year.csv")
def grid(col): return hl.pivot(index="nuts2", columns="year", values=col).reindex(index=lk.nuts2, columns=YEARS).values
le_r, ph_r = grid("life_expectancy_years"), grid("physicians_per_100k")

ind_file = f"{here}/eprtr_nuts3_year.csv"
ind_r = None
if os.path.exists(ind_file):
    e = pd.read_csv(ind_file).pivot(index="nuts3", columns="year", values="industrial_index").reindex(index=lk.nuts3, columns=YEARS)
    ind_r = e.fillna(0.0).values

# persons
reg = rng.choice(len(lk), size=N, p=lk.pop2021 / lk.pop2021.sum())
age18 = rng.integers(18, 80, N); male = rng.integers(0, 2, N)
dep_c = (dep_r - 20) / 10.0                                    # per 10 percentage points
ses = -0.02 * (dep_r[reg, 0] - 20) + 0.7 * rng.standard_normal(N)   # individual SES, higher = better off, correlated with region deprivation
urban = lk.degurba.values[reg]                                  # 1 city, 2 town/suburb, 3 rural
re_r = 0.15 * rng.standard_normal(len(lk))

# true model: annual event probability = logistic(b0 + age + sex + ses + b_dep*deprivation(10pp) + b_urb*[city] + b_ind*industrial + region RE)
# columns: outcome, base annual prob, age/10y, male, ses, log-OR per 10 pp deprivation, log-OR city vs rural, log-OR per industrial index unit, concept id
OUT = [
    ("COPD exacerbation",             6e-3, 0.45,  0.20, -0.15, np.log(1.30), 0.0,          np.log(1.15), 255573),
    ("Asthma exacerbation",           5e-3, -0.10, -0.10, -0.10, np.log(1.15), np.log(1.10), np.log(1.10), 317009),
    ("Ischaemic heart disease",       4e-3, 0.55,  0.45, -0.15, np.log(1.20), 0.0,          0.0,          0),
    ("Depression",                    8e-3, -0.05, -0.35, -0.20, np.log(1.25), np.log(1.10), 0.0,          0),
    ("Appendicitis (negative control)", 4e-3, -0.15, 0.10, 0.0,  0.0,          0.0,          0.0,          0),
]
age_c = (age18 - 50) / 10.0
ev_rows, truth = [], []
for name, p0, b_age, b_male, b_ses, b_dep, b_urb, b_ind, cid in OUT:
    for yi, y in enumerate(YEARS):
        lin = np.log(p0 / (1 - p0)) + b_age * (age_c + yi / 10.0) + b_male * male + b_ses * ses + re_r[reg] \
              + b_dep * dep_c[reg, yi] + b_urb * (urban == 1)
        if ind_r is not None: lin = lin + b_ind * ind_r[reg, yi]
        hit = np.nonzero(rng.random(N) < 1 / (1 + np.exp(-lin)))[0]
        day = rng.integers(0, 365, len(hit))
        for p, d in zip(hit, day):
            ev_rows.append((p + 1, name, cid, str((pd.Timestamp(y, 1, 1) + pd.Timedelta(days=int(d))).date())))
    truth.append((name, p0, b_age, b_male, b_ses, b_dep, np.exp(b_dep), b_urb, np.exp(b_urb), b_ind if ind_r is not None else 0.0, sum(1 for r in ev_rows if r[1] == name)))
    print(name, truth[-1][-1], "events")
pd.DataFrame(truth, columns=["outcome", "baseline_annual_prob", "log_or_age10", "log_or_male", "log_or_ses", "log_or_per_10pp_deprivation",
                             "or_per_10pp_deprivation", "log_or_city_vs_rural", "or_city_vs_rural", "log_or_per_industrial_unit", "n_events"]).to_csv(f"{out}/generator_truth.csv", index=False)

# random residence point inside each region polygon
geo = {f["properties"]["id"]: shape(f["geometry"]) for f in json.load(open(f"{here}/boundaries_county.geojson"))["features"]}
def point_in(g):
    x0, y0, x1, y1 = g.bounds
    while True:
        p = Point(rng.uniform(x0, x1), rng.uniform(y0, y1))
        if g.contains(p): return p
pts = [point_in(geo[lk.nuts3[r]]) for r in reg]

pid = np.arange(1, N + 1)
loc = pd.DataFrame({"location_id": pid, "address_1": "", "address_2": "", "city": lk.name.values[reg], "state": lk.country.values[reg], "zip": "",
                    "county": lk.name.values[reg], "location_source_value": ["NUTS3-" + s for s in lk.nuts3.values[reg]],
                    "country_concept_id": 0, "country_source_value": lk.country.values[reg],
                    "latitude": [p.y for p in pts], "longitude": [p.x for p in pts], "county_ref_id": ""})
loc.to_csv(f"{out}/cdm/location.csv", index=False)
pd.DataFrame({"person_id": pid, "gender_concept_id": np.where(male == 1, 8507, 8532), "year_of_birth": 2018 - age18,
              "month_of_birth": rng.integers(1, 13, N), "race_concept_id": 0, "ethnicity_concept_id": 0, "location_id": pid,
              "person_source_value": ["FAKE PERSON: " + hashlib.md5(str(i).encode()).hexdigest()[:9] for i in pid],
              "gender_source_value": np.where(male == 1, "M", "F")}).to_csv(f"{out}/cdm/person.csv", index=False)
pd.DataFrame({"observation_period_id": pid, "person_id": pid, "observation_period_start_date": "2018-01-01",
              "observation_period_end_date": "2023-12-31", "period_type_concept_id": 32817}).to_csv(f"{out}/cdm/observation_period.csv", index=False)
pd.DataFrame({"location_id": pid, "relationship_type_concept_id": 2052496995, "domain_id": 1147314, "entity_id": pid,
              "start_date": "2018-01-01", "end_date": "2023-12-31"}).to_csv(f"{out}/cdm/location_history.csv", index=False)
ev = pd.DataFrame(ev_rows, columns=["person_id", "name", "cid", "date"]).sort_values(["name", "person_id", "date"]).reset_index(drop=True)
pd.DataFrame({"condition_occurrence_id": ev.index + 1, "person_id": ev.person_id, "condition_concept_id": ev.cid, "condition_start_date": ev.date,
              "condition_type_concept_id": 32817, "condition_source_value": ev.name}).to_csv(f"{out}/cdm/condition_occurrence.csv", index=False)

# external_exposure: one row per person, year and exposure (annual grain). Concept ids 20825997xx are local placeholders.
def exposure(values, concept, source_value, start_id):
    rows = []
    for yi, y in enumerate(YEARS):
        rows.append(pd.DataFrame({"location_id": pid, "person_id": pid, "exposure_concept_id": concept,
                                  "exposure_start_date": f"{y}-01-01", "exposure_end_date": f"{y}-12-31", "exposure_type_concept_id": 2052499878,
                                  "exposure_relationship_concept_id": 2052496943, "exposure_source_value": source_value,
                                  "value_as_number": values[:, yi], "unit_concept_id": ""}))
    d = pd.concat(rows, ignore_index=True); d = d[d.value_as_number.notna()]; d.insert(0, "external_exposure_id", np.arange(start_id, start_id + len(d))); return d
parts = [exposure(dep_r[reg], 2082599701, "material_social_deprivation_rate_pct", 1),
         exposure(np.repeat(urban[:, None].astype(float), len(YEARS), 1), 2082599702, "degurba_class", 1_000_001)]
parts += [exposure(le_r[reg], 2082599704, "life_expectancy_at_birth_years", 3_000_001),
          exposure(ph_r[reg], 2082599705, "physicians_per_100k", 4_000_001)]
if ind_r is not None: parts.append(exposure(ind_r[reg], 2082599703, "industrial_index", 2_000_001))
pd.concat(parts).to_csv(f"{out}/cdm/external_exposure.csv", index=False)
print("persons", N, "regions", len(lk), "seed", SEED, "industrial layer:", ind_r is not None)
