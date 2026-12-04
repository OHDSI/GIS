"""Step 1 - simulate the source: 300 India persons, two 5-minute lead II recordings each (one hot season, one cool season),
real WFDB files, the export manifest and the answer key. Exposure comes from the district-month table (identical to what gaiaDB derives)."""
import numpy as np, pandas as pd, wfdb
from common import *


def _g(t, mu, s, a): return a * np.exp(-0.5 * ((t - mu) / s) ** 2)


def beat(t, qrs_ms, qt_ms, rr_s, amp):
    """One lead II beat (t in seconds relative to R), after the QTc tutorial's ecgsim."""
    q = qrs_ms / 1000.0; on, j = -0.4 * q, 0.6 * q; tend = on + qt_ms / 1000.0; s = q / 5.0
    y = _g(t, -0.22 * q, s * 0.8, -0.10 * amp["r"]) + _g(t, 0, s * 0.9, amp["r"]) + _g(t, 0.28 * q, s * 0.8, -0.22 * amp["r"])
    y += _g(t, on - 0.11 - 0.05 * min(rr_s, 1.0), 0.022, 0.12 * amp["p"])
    t0 = j + 0.07; w = tend - t0; rise = 0.6 * w
    up = (t >= t0) & (t < t0 + rise); dn = (t >= t0 + rise) & (t <= tend); tw = np.zeros_like(t)
    tw[up] = 0.5 * (1 - np.cos(np.pi * (t[up] - t0) / rise)); tw[dn] = 0.5 * (1 + np.cos(np.pi * (t[dn] - (t0 + rise)) / (w - rise)))
    return y + 0.30 * amp["t"] * tw


def simulate_record(rng, hr, rmssd_target, noisy):
    n = FS * DURATION_S; t = np.arange(n) / FS
    rr_mean = 60.0 / hr; sd = rmssd_target / 1000.0 / np.sqrt(2.0)       # iid RR noise: RMSSD = sqrt(2) * SD
    rs, r = [], 0.5 + rng.uniform(0, 0.3)
    while r < DURATION_S - 1.0:
        rs.append(r); r += max(0.35, rr_mean + sd * rng.standard_normal())
    rs = np.array(rs); rr = np.diff(rs)
    amp = dict(r=rng.uniform(0.9, 1.3), p=rng.uniform(0.8, 1.2), t=rng.uniform(0.8, 1.2)); x = np.zeros(n)
    for k, r in enumerate(rs):
        lo, hi = max(0, int((r - 0.35) * FS)), min(n, int((r + 0.9) * FS))
        x[lo:hi] += beat(t[lo:hi] - r, 95, 400 * (rr[min(k, len(rr) - 1)]) ** (1 / 3), rr[min(k, len(rr) - 1)], amp)
    ph = rng.uniform(0, 2 * np.pi, 4)
    hf, wander, emg = (0.12, 0.35, 0.25) if noisy else (0.008, 0.06, 0.0)
    x += wander * 0.5 * np.sin(2 * np.pi * 0.28 * t + ph[0]) + wander * 0.25 * np.sin(2 * np.pi * 0.11 * t + ph[1])
    x += 0.006 * np.sin(2 * np.pi * 50 * t + ph[2]) + hf * rng.standard_normal(n)
    if emg: x += emg * (np.sin(2 * np.pi * 0.7 * t + ph[3]) > 0.4) * rng.standard_normal(n)
    d = np.diff(rr)
    truth = dict(true_hr_bpm=60.0 / rr.mean(), true_mean_nn_ms=1000 * rr.mean(), true_sdnn_ms=1000 * rr.std(ddof=1),
                 true_rmssd_ms=1000 * np.sqrt(np.mean(d ** 2)), true_pnn50=100 * np.mean(np.abs(d) > 0.05), n_beats=len(rs))
    return x, truth


def main():
    for d in (WFDB, WFE, OMOP, SRC, KEY): d.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(SEED)
    P = pd.read_csv(INDIA / "out" / "persons.csv")
    ex = pd.read_csv(INDIA / "data" / "exposure_district_month_south.csv").set_index(["shapeID", "year", "month"])
    chosen = P.sample(N_PERSONS, random_state=SEED).sort_values("person_id").reset_index(drop=True)
    base_hr = 70 - 0.12 * (chosen.age_2018 - 50) + 2.5 * (1 - chosen.male) + rng.normal(0, 6, N_PERSONS)
    base_lr = np.log(32) - 0.012 * (chosen.age_2018 - 50) + rng.normal(0, 0.30, N_PERSONS)
    rows, acc = [], 0
    for i, p in chosen.iterrows():
        seasons = [("hot season", rng.choice([3, 4, 5, 6])), ("cool season", rng.choice([10, 11, 12, 1]))]
        for period, m in rng.permutation(np.array(seasons, dtype=object)):
            year = int(rng.integers(2018, 2024)); day = int(rng.integers(1, 29))
            when = pd.Timestamp(year=year, month=int(m), day=day, hour=int(rng.integers(6, 10)), minute=int(rng.integers(0, 60)))
            e = ex.loc[(p.shapeID, year, int(m))]
            hot, pm = float(e.hot_days_p95), float(e.pm25)
            hr = base_hr[i] + TRUE["hr_per_hot_day_bpm"] * hot + TRUE["hr_per_10ugm3_pm25"] * (pm - 30) / 10 + rng.normal(0, 2.5)
            rmssd = float(np.exp(base_lr[i] + TRUE["log_rmssd_per_hot_day"] * hot + TRUE["log_rmssd_per_10ugm3_pm25"] * (pm - 30) / 10 + rng.normal(0, 0.12)))
            noisy = bool(rng.random() < 0.06)
            x, tr = simulate_record(rng, float(np.clip(hr, 45, 130)), rmssd, noisy)
            acc += 1; name = f"W{acc:06d}"
            wfdb.wrsamp(name, fs=FS, units=["mV"], sig_name=[LEAD], d_signal=np.clip(np.round(x * GAIN), -32768, 32767).astype(np.int16)[:, None],
                        fmt=["16"], adc_gain=[GAIN], baseline=[0], base_time=when.time(), base_date=when.date(), write_dir=str(WFDB),
                        comments=["Synthetic wearable ECG, OHDSI GIS/Waveform India example. No real person.", f"Accession: {name}"])
            rows.append(dict(accession=name, person_id=int(p.person_id), mrn=f"IN{int(p.person_id):06d}", acquisition_datetime=when, period=period,
                             export_path=f"/exports/wearable/{name}.hea", hot_days_month=hot, pm25_month=pm, target_hr_bpm=hr, target_rmssd_ms=rmssd,
                             noisy=noisy, **tr))
    R = pd.DataFrame(rows)
    R[["accession", "mrn", "person_id", "acquisition_datetime", "export_path"]].to_csv(SRC / "recording_manifest.csv", index=False)
    R.to_csv(KEY / "records_truth.csv", index=False)
    chosen.assign(base_hr=base_hr.round(2), base_log_rmssd=base_lr.round(3)).to_csv(KEY / "persons_truth.csv", index=False)
    pd.Series(TRUE).to_json(KEY / "effects.json", indent=2)
    print(f"{len(R)} recordings for {N_PERSONS} persons; noisy {int(R.noisy.sum())}; hot days in month: hot season mean "
          f"{R[R.period=='hot season'].hot_days_month.mean():.1f}, cool season {R[R.period=='cool season'].hot_days_month.mean():.1f}")


if __name__ == "__main__":
    main()
