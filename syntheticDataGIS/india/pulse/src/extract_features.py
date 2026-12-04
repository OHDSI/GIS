"""Step 3 - R-peak detector and HRV features -> MEASUREMENT + waveform_feature (provenance), linked by measurement_id."""
import numpy as np, pandas as pd, wfdb
from scipy.signal import butter, sosfiltfilt, find_peaks
from common import *

NOISE_LIMIT_MV = 0.05


def _bp(x, lo, hi): return sosfiltfilt(butter(3, [lo, hi], btype="band", fs=FS, output="sos"), x)


def analyze(mv):
    noise = float(np.std(_bp(mv, 40, 60.0)))                # high-frequency band, away from the 50 Hz line
    x, q = _bp(mv, 0.5, 40), _bp(mv, 5, 25)
    pk, _ = find_peaks(np.abs(q), height=0.5 * np.percentile(np.abs(q), 99.9), distance=int(0.3 * FS))
    rs = []
    for p in pk:
        lo, hi = max(1, p - int(0.05 * FS)), min(len(x) - 1, p + int(0.05 * FS))
        k = lo + int(np.argmax(x[lo:hi])); a, b, c = x[k - 1], x[k], x[k + 1]           # parabolic refinement
        den = a - 2 * b + c; rs.append(k + (0.5 * (a - c) / den if den != 0 else 0.0))
    rs = np.array(sorted(set(np.round(rs, 3))))
    out = dict(noise_mv=noise, low_quality=noise > NOISE_LIMIT_MV, n_beats=len(rs), r_peak_s=rs / FS)
    if len(rs) < 20: return {**out, **{k: np.nan for k in ("hr_bpm", "mean_nn_ms", "sdnn_ms", "rmssd_ms", "pnn50")}}
    nn = np.diff(rs) / FS * 1000.0
    ok = (nn > 300) & (nn < 2000); d = np.diff(nn); okd = ok[1:] & ok[:-1]
    nn = nn[ok]
    return {**out, "hr_bpm": 60000.0 / nn.mean(), "mean_nn_ms": nn.mean(), "sdnn_ms": nn.std(ddof=1),
            "rmssd_ms": float(np.sqrt(np.mean(d[okd] ** 2))), "pnn50": 100.0 * float(np.mean(np.abs(d[okd]) > 50))}


FEATURES = [("hr_bpm", C_HR, C_BPM, "bpm", "mean NN"), ("mean_nn_ms", C_MEAN_NN, C_MS, "ms", "mean of NN intervals"),
            ("sdnn_ms", C_SDNN, C_MS, "ms", "SD of NN intervals"), ("rmssd_ms", C_RMSSD, C_MS, "ms", "RMS of successive NN differences"),
            ("pnn50", C_PNN50, C_PCT, "%", "share of successive differences > 50 ms"), ("noise_mv", C_NOISE, C_MV, "mV", "SD of 40-60 Hz band")]


def main():
    occ = pd.read_csv(WFE / "waveform_occurrence.csv", parse_dates=["waveform_occurrence_start_datetime", "waveform_occurrence_end_datetime"])
    reg = pd.read_csv(WFE / "waveform_registry.csv"); chan = pd.read_csv(WFE / "waveform_channel_metadata.csv")
    dat = reg[reg.file_extension_source_value == ".dat"].set_index("waveform_occurrence_id")
    ch = chan[chan.metadata_source_value == "sampling_rate"].set_index("waveform_registry_id").waveform_channel_metadata_id
    meas, feat, mid, fid = [], [], 0, 0
    for o in occ.itertuples():
        r = wfdb.rdrecord(str(WFDB / o.waveform_occurrence_source_value)); f = analyze(r.p_signal[:, 0])
        rid = int(dat.loc[o.waveform_occurrence_id, "waveform_registry_id"]); t0, t1 = o.waveform_occurrence_start_datetime, o.waveform_occurrence_end_datetime
        for key, mc, uc, ut, atxt in FEATURES:
            v = f.get(key)
            if v is None or pd.isna(v): continue
            mid += 1; fid += 1
            meas.append(dict(measurement_id=mid, person_id=o.person_id, measurement_concept_id=mc, measurement_date=t0.date(), measurement_datetime=t0,
                             measurement_type_concept_id=C_DERIVED_TYPE, operator_concept_id=0, value_as_number=round(float(v), 3), value_as_concept_id=0,
                             unit_concept_id=uc, visit_occurrence_id="", measurement_source_value=f"ECG_{key.upper()}", unit_source_value=ut))
            feat.append(dict(waveform_feature_id=fid, waveform_occurrence_id=o.waveform_occurrence_id, waveform_registry_id=rid,
                             waveform_channel_metadata_id=int(ch[rid]), measurement_id=mid, observation_id="", algorithm_concept_id=C_ALGO_HRV,
                             algorithm_source_value=f"tutorial R-peak HRV detector v1 ({atxt})", anatomic_site_concept_id="",
                             waveform_feature_start_timestamp=t0.time(), waveform_feature_end_timestamp=t1.time(), is_feature_overflow=False,
                             value_as_number=round(float(v), 3), value_as_concept_id=C_LOW_QUALITY if f["low_quality"] else "", value_as_string="",
                             value_is_a_registry_file=False, unit_concept_id=uc, unit_source_value=ut))
    pd.DataFrame(meas).to_csv(OMOP / "measurement.csv", index=False); pd.DataFrame(feat).to_csv(WFE / "waveform_feature.csv", index=False)
    print(f"features={len(feat)}; low-quality recordings={int(sum(1 for x in feat if x['value_as_concept_id'] != '') / len(FEATURES))}")


if __name__ == "__main__":
    main()
