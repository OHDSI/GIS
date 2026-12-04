"""Step 4 - effect estimation: heat (hot days in the month of the recording) on heart rate and RMSSD, with PM2.5 as a negative-control exposure.
Exposure is linked to each recording through the gaiaDB external_exposure rows; outcomes come from MEASUREMENT / waveform_feature."""
import numpy as np, pandas as pd, statsmodels.formula.api as smf
from common import *

occ = pd.read_csv(WFE / "waveform_occurrence.csv", parse_dates=["waveform_occurrence_start_datetime"])
feat = pd.read_csv(WFE / "waveform_feature.csv"); meas = pd.read_csv(OMOP / "measurement.csv")
P = pd.read_csv(INDIA / "out" / "persons.csv")
# features per recording, one row each (via waveform_feature -> measurement_id -> measurement)
m = feat.merge(meas[["measurement_id", "measurement_source_value"]], on="measurement_id")
w = m.pivot(index="waveform_occurrence_id", columns="measurement_source_value", values="value_as_number")
lq = feat.groupby("waveform_occurrence_id").value_as_concept_id.apply(lambda s: s.notna().any()).rename("low_quality")
d = occ.set_index("waveform_occurrence_id")[["person_id", "waveform_occurrence_start_datetime"]].join(w).join(lq).reset_index()
d["month"] = d.waveform_occurrence_start_datetime.dt.to_period("M").dt.to_timestamp()
# exposure: gaiaDB rows whose monthly interval contains the recording
X = pd.read_csv(SRC / "external_exposure_pulse.csv", parse_dates=["exposure_start_date", "exposure_end_date"])
X["month"] = X.exposure_start_date.dt.to_period("M").dt.to_timestamp()
X = X.pivot_table(index=["person_id", "month"], columns="exposure_source_value", values="value_as_number").reset_index()
d = d.merge(X, on=["person_id", "month"], how="left", validate="1:1")
assert d.pm25_mean.notna().all() and d.hot_days_p95.notna().all(), "recordings without gaiaDB exposure"
d = d.merge(P[["person_id", "age_2018", "male"]], on="person_id")
d["age"] = d.age_2018 + d.waveform_occurrence_start_datetime.dt.year - 2018
d["hr"] = d.ECG_HR_BPM; d["log_rmssd"] = np.log(d.ECG_RMSSD_MS); d["log_sdnn"] = np.log(d.ECG_SDNN_MS)
d["pm10"] = (d.pm25_mean - 30) / 10; d["hot"] = d.hot_days_p95
d.to_csv(DATA / "analytic_dataset.csv", index=False)
T = pd.read_csv(KEY / "records_truth.csv").rename(columns={"accession": "waveform_occurrence_source_value"})
d = d.merge(occ[["waveform_occurrence_id", "waveform_occurrence_source_value"]], on="waveform_occurrence_id").merge(T[["waveform_occurrence_source_value", "true_hr_bpm", "true_rmssd_ms"]], on="waveform_occurrence_source_value")

# detector error against the answer key
for q, g in d.groupby("low_quality"):
    print(f"low_quality={q}: n={len(g)}  HR error median {np.median(g.hr - g.true_hr_bpm):+.2f} bpm | RMSSD error median {np.median(g.ECG_RMSSD_MS - g.true_rmssd_ms):+.1f} ms "
          f"(95th pct abs {np.percentile(np.abs(g.ECG_RMSSD_MS - g.true_rmssd_ms), 95):.1f})")

rows = []
def fit(label, formula, data, y, term, truth):
    r = smf.ols(formula, data).fit(cov_type="cluster", cov_kwds={"groups": data.person_id})
    b, lo, hi = r.params[term], *r.conf_int().loc[term]
    pct = y == "log_rmssd"
    f = (lambda v: 100 * (np.exp(v) - 1)) if pct else (lambda v: v)
    rows.append(dict(outcome="RMSSD (% change)" if pct else "Heart rate (bpm)", exposure="per hot day" if term == "hot" else "per 10 ug/m3 PM2.5",
                     model=label, truth=f(truth), estimate=f(b), lo95=f(lo), hi95=f(hi), n=len(data)))
clean = d[~d.low_quality]
for y, th, tp in (("hr", TRUE["hr_per_hot_day_bpm"], TRUE["hr_per_10ugm3_pm25"]), ("log_rmssd", TRUE["log_rmssd_per_hot_day"], TRUE["log_rmssd_per_10ugm3_pm25"])):
    fit("crude", f"{y} ~ hot", clean, y, "hot", th)
    fit("adjusted (age, sex)", f"{y} ~ hot + age + male", clean, y, "hot", th)
    fit("within person", f"{y} ~ hot + C(person_id)", clean, y, "hot", th)
    fit("crude", f"{y} ~ pm10", clean, y, "pm10", tp)
    fit("adjusted for heat", f"{y} ~ pm10 + hot + age + male", clean, y, "pm10", tp)
    fit("within person, adjusted for heat", f"{y} ~ pm10 + hot + C(person_id)", clean, y, "pm10", tp)
fit("within person, ALL recordings (no quality filter)", "log_rmssd ~ hot + C(person_id)", d, "log_rmssd", "hot", TRUE["log_rmssd_per_hot_day"])
R = pd.DataFrame(rows).round(3); R.to_csv(DATA / "estimates.csv", index=False)
print(R.to_string(index=False))
