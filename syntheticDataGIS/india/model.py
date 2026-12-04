"""Shared outcome model of the India example: parameters of the true risk model and the draw."""
import numpy as np, pandas as pd
DROP = {"Yanam", "Karaikal", "Mahe"}
SEED = 20261203
T = 72

# true model: monthly event probability = logistic(b0 + b_pm*(PM2.5-30)/10 + b_hot*hot_days + age + sex + ses + district RE)
# columns: outcome, baseline monthly prob, log-OR per 10 ug/m3 PM2.5, log-OR per hot day, age/10y, male, ses
OUTCOMES = [
    ("COPD exacerbation",      8e-4, np.log(1.25), 0.0,         0.35,  0.15, -0.15),
    ("Asthma exacerbation",    1e-3, np.log(1.15), 0.0,        -0.10, -0.10, -0.15),
    ("Heat illness",           2e-4, 0.0,          np.log(1.15), 0.10,  0.30, -0.25),
    ("Acute kidney injury",    5e-4, 0.0,          np.log(1.04), 0.40,  0.20, -0.10),
    ("Appendicitis (negative control)", 4e-4, 0.0, 0.0,         -0.15,  0.10,  0.0),
]

# OMOP condition concept ids where the mini vocabulary has them; 0 = no vocabulary concept yet (source value only)
CONCEPTS = {"COPD exacerbation": 255573, "Asthma exacerbation": 317009, "Heat illness": 0, "Acute kidney injury": 0,
            "Appendicitis (negative control)": 0}


def draw_outcomes(persons, pm_pt, hot_pt, re_person, seed=SEED + 1):
    """persons: DataFrame(person_id, age_2018, male, ses_index); pm_pt, hot_pt: N x T exposure matrices; re_person: district random effect per person.
    Returns (events DataFrame, truth rows)."""
    rng = np.random.default_rng(seed)
    age_c = (persons.age_2018.values - 50) / 10.0
    male = persons.male.values; ses = persons.ses_index.values
    pm_c = (pm_pt - 30) / 10.0
    months = pd.period_range("2018-01", periods=T, freq="M")
    events, truth = [], []
    for name, p0, b_pm, b_hot, b_age, b_male, b_ses in OUTCOMES:
        lin = (np.log(p0 / (1 - p0)) + (b_age * age_c + b_male * male + b_ses * ses + re_person)[:, None] + b_pm * pm_c + b_hot * hot_pt)
        ev = rng.random(lin.shape) < 1 / (1 + np.exp(-lin))
        pi, ti = np.nonzero(ev)
        day = rng.integers(0, 28, len(pi))
        dates = [str(months[t].start_time.date() + pd.Timedelta(days=int(d))) for t, d in zip(ti, day)]
        events.append(pd.DataFrame({"person_id": persons.person_id.values[pi], "outcome": name, "event_date": dates}))
        truth.append((name, p0, b_pm, np.exp(b_pm), b_hot, np.exp(b_hot), b_age, b_male, b_ses, len(pi)))
        print(f"{name}: {len(pi)} events")
    return pd.concat(events).sort_values(["outcome", "person_id", "event_date"]), truth


TRUTH_COLS = ["outcome", "baseline_monthly_prob", "log_or_per_10ugm3_pm25", "or_per_10ugm3_pm25", "log_or_per_hot_day", "or_per_hot_day",
              "log_or_age10", "log_or_male", "log_or_ses", "n_events"]
