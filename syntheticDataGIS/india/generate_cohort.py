"""Synthetic persons in real southern-India districts with a known exposure-outcome truth.

Inputs  (india/data): exposure_district_month_south.csv (real PM2.5 + heat), south_districts_pop2020.csv
Outputs (india/out) : persons.csv, residence.csv, outcome_events.csv, generator_truth.csv, district_reference.csv
Persons, covariates and outcomes are synthetic; exposures are real. Enclaves Yanam, Karaikal, Mahe are dropped.
"""
import sys, numpy as np, pandas as pd
from model import DROP, SEED, T, draw_outcomes, TRUTH_COLS
DATA, OUT = sys.argv[1], sys.argv[2]
N = 50_000
rng = np.random.default_rng(SEED)

ex = pd.read_csv(f"{DATA}/exposure_district_month_south.csv")
pop = pd.read_csv(f"{DATA}/south_districts_pop2020.csv")
ex = ex[~ex.shapeName.isin(DROP)]
pop = pop[pop.shapeID.isin(ex.shapeID.unique())].reset_index(drop=True)
D = len(pop)
ex["t"] = (ex.year - 2018) * 12 + ex.month - 1
pm = np.full((D, T), np.nan); hot = np.zeros((D, T))
ix = {s: i for i, s in enumerate(pop.shapeID)}
pm[ex.shapeID.map(ix), ex.t] = ex.pm25; hot[ex.shapeID.map(ix), ex.t] = ex.hot_days_p95
assert not np.isnan(pm).any()

# district reference: SES index correlated (~ -0.3) with district mean PM2.5, plus a shared random effect
z = (pm.mean(1) - pm.mean()) / pm.mean(1).std()
ses_d = -0.3 * z + np.sqrt(1 - 0.09) * rng.standard_normal(D)
re_d = 0.2 * rng.standard_normal(D)
ref = pop.assign(ses_district=ses_d, re_district=re_d)
ref.to_csv(f"{OUT}/district_reference.csv", index=False)

# persons: district by 2020 population, static residence for the 6 years (no movers in this version)
dist = rng.choice(D, size=N, p=pop.pop2020 / pop.pop2020.sum())
age0 = rng.integers(18, 80, N); male = rng.integers(0, 2, N)
ses = ses_d[dist] + 0.7 * rng.standard_normal(N)
persons = pd.DataFrame({"person_id": np.arange(1, N + 1), "shapeID": pop.shapeID[dist].values,
                        "age_2018": age0, "male": male, "ses_index": ses.round(3)})
persons.to_csv(f"{OUT}/persons.csv", index=False)
pd.DataFrame({"person_id": persons.person_id, "shapeID": persons.shapeID,
              "start_date": "2018-01-01", "end_date": "2023-12-31"}).to_csv(f"{OUT}/residence.csv", index=False)

events, truth = draw_outcomes(persons, pm[dist], hot[dist], re_d[dist])
events.to_csv(f"{OUT}/outcome_events.csv", index=False)
pd.DataFrame(truth, columns=TRUTH_COLS).to_csv(f"{OUT}/generator_truth.csv", index=False)
print("persons", N, "districts", D, "seed", SEED)
