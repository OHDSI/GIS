"""Recover the known effects from the synthetic person-month panel (logistic, SE clustered by district)."""
import sys, numpy as np, pandas as pd, statsmodels.api as sm
DATA, OUT = sys.argv[1], sys.argv[2]
ex = pd.read_csv(f"{DATA}/exposure_district_month_south.csv"); ex["t"] = (ex.year-2018)*12+ex.month-1
P = pd.read_csv(f"{OUT}/persons.csv"); E = pd.read_csv(f"{OUT}/outcome_events.csv", parse_dates=["event_date"])
truth = pd.read_csv(f"{OUT}/generator_truth.csv").set_index("outcome")
ex = ex[ex.shapeID.isin(set(P.shapeID))]
T = 72; n = len(P)
dist = list(pd.unique(P.shapeID)); di = P.shapeID.map({s:i for i,s in enumerate(dist)}).values
pm = np.zeros((len(dist),T),dtype=np.float32); hot = np.zeros_like(pm)
k = ex.shapeID.map({s:i for i,s in enumerate(dist)}).astype(int).values; pm[k,ex.t.values] = ex.pm25.values; hot[k,ex.t.values] = ex.hot_days_p95.values
cols = {"pm10": ((pm-30)/10)[di].ravel(), "hot_days_p95": hot[di].ravel(),
        "age10": np.repeat(((P.age_2018-50)/10).values.astype(np.float32), T), "male": np.repeat(P.male.values.astype(np.float32), T),
        "ses_index": np.repeat(P.ses_index.values.astype(np.float32), T)}
groups = np.repeat(di, T); pidx = np.repeat(P.person_id.values, T)*100+np.tile(np.arange(T), n)
rows = []
for o, g in E.groupby("outcome"):
    t = (g.event_date.dt.year-2018)*12+g.event_date.dt.month-1
    y = np.isin(pidx, (g.person_id*100+t).values).astype(np.float32)
    # keep every event and a 15% random sample of non-event person-months: slopes stay unbiased (only the intercept shifts)
    keep = (y==1) | (np.random.default_rng(1).random(len(y)) < 0.15); y = y[keep]
    for label, cols_ in [("crude", ["pm10","hot_days_p95"]), ("adjusted", ["pm10","hot_days_p95","age10","male","ses_index"])]:
        X = np.column_stack([np.ones(len(y),dtype=np.float64)]+[cols[c][keep] for c in cols_])
        r = sm.GLM(y, X, family=sm.families.Binomial()).fit(cov_type="cluster", cov_kwds={"groups": groups[keep]})
        for v, name, tv in [("pm10","OR per 10 ug/m3 PM2.5", truth.loc[o,"or_per_10ugm3_pm25"]), ("hot_days_p95","OR per hot day", truth.loc[o,"or_per_hot_day"])]:
            j = cols_.index(v)+1; ci = np.exp(r.conf_int()[j])
            rows.append((o, label, name, tv, np.exp(r.params[j]), ci[0], ci[1]))
    del X; print(o, "done", flush=True)
R = pd.DataFrame(rows, columns=["outcome","model","exposure","true_or","est_or","lo95","hi95"]).round(3)
R.to_csv(f"{OUT}/estimates.csv", index=False)
print(R[R.model=="adjusted"].to_string(index=False)); print(R[R.model=="crude"].to_string(index=False))
