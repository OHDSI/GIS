"""Stage 2 of the Gaia build: draw outcomes from the exposure rows gaiaDB derived (working.external_exposure), not from the source tables.
Usage: draw_from_gaia.py OUT_DIR GAIA_EXPOSURE_CSV   (OUT_DIR holds persons.csv and district_reference.csv from generate_cohort.py)
Writes OUT_DIR/gaia/condition_occurrence.csv, OUT_DIR/gaia/generator_truth.csv and prints a comparison with the direct-join reference."""
import sys, os, numpy as np, pandas as pd
from model import T, draw_outcomes, CONCEPTS, TRUTH_COLS
OUT, EXPO = sys.argv[1], sys.argv[2]
os.makedirs(f"{OUT}/gaia", exist_ok=True)
P = pd.read_csv(f"{OUT}/persons.csv"); R = pd.read_csv(f"{OUT}/district_reference.csv").set_index("shapeID")
X = pd.read_csv(EXPO, parse_dates=["exposure_start_date"])
print("exposure rows", len(X), "variables", X.exposure_source_value.value_counts().to_dict())
X["t"] = (X.exposure_start_date.dt.year - 2018) * 12 + X.exposure_start_date.dt.month - 1
pix = pd.Series(np.arange(len(P)), index=P.person_id)
mats = {}
for key, name in (("pm25", "pm"), ("hot", "hot")):
    x = X[X.exposure_source_value.str.contains(key)]
    m = np.full((len(P), T), np.nan)
    m[pix[x.person_id].values, x.t.values] = x.value_as_number.values
    print(name, "missing cells:", int(np.isnan(m).sum()), "of", m.size)
    assert not np.isnan(m).any(), f"{name}: persons-months without a gaiaDB exposure row"
    mats[name] = m
re_p = R.loc[P.shapeID, "re_district"].values
events, truth = draw_outcomes(P, mats["pm"], mats["hot"], re_p)
pd.DataFrame(truth, columns=TRUTH_COLS).to_csv(f"{OUT}/gaia/generator_truth.csv", index=False)
events["condition_concept_id"] = events.outcome.map(CONCEPTS)
events.rename(columns={"event_date": "condition_start_date", "outcome": "condition_source_value"}).to_csv(f"{OUT}/gaia/condition_occurrence.csv", index=False)
ref = pd.read_csv(f"{OUT}/outcome_events.csv")
print("identical to the direct-join reference:", ref.reset_index(drop=True).equals(events[["person_id", "outcome", "event_date"]].reset_index(drop=True)),
      "| events gaia", len(events), "reference", len(ref))
