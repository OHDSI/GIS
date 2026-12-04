# Place and Pulse: heat and heart rate variability in the India cohort

A bridge between the two extensions. 300 of the 50,000 India persons get two synthetic 5-minute wearable ECG recordings each (lead II, 125 Hz, real WFDB files), one in the hot season (March-June) and one in the cool season (October-January). The Waveform Extension turns the files into heart rate, SDNN, RMSSD and pNN50; gaiaDB's `external_exposure` supplies the PM2.5 and hot days of the recording month. One analytic table links the two through `person_id` and the recording date.

All persons, recordings and effects are synthetic. The effect directions (heat raises resting heart rate and lowers RMSSD) are plausible assumptions chosen for the example, not findings, and the sizes are not real-world estimates.

## Answer key

Per hot day in the month of the recording: heart rate **+0.6 bpm**, RMSSD **-3%** (log scale -0.03). PM2.5 has **no** simulated effect, so it serves as a negative-control exposure. About 6% of recordings are noisy and get the `Low signal quality` concept.

## Build

```sh
# needs the Gaia build of ../ first (../out/gaia/external_exposure.csv); data/ already holds a committed subset
pip install numpy pandas scipy wfdb statsmodels matplotlib
cd src
python simulate.py          # persons, recordings (WFDB, ~45 MB, not committed), manifest, answer key
python etl_waveform.py      # WFDB + manifest -> waveform_occurrence / registry / channel_metadata, concept.csv
python extract_features.py  # R-peak detector -> MEASUREMENT + waveform_feature
python export_exposure.py   # the 300 persons' gaiaDB exposure rows (needs ../out/gaia/external_exposure.csv)
python estimate.py          # joins features to exposure, fits the models
python make_figures.py ../figures
```

## Results (`data/estimates.csv`)

Quality-filtered recordings (568 of 600):

| Outcome | Exposure | Model | Truth | Estimate (95% CI) |
|---|---|---|---|---|
| Heart rate (bpm) | per hot day | crude | 0.60 | 0.55 (0.45, 0.65) |
| Heart rate (bpm) | per hot day | within person | 0.60 | 0.61 (0.54, 0.68) |
| RMSSD (%) | per hot day | crude | -2.96 | -3.81 (-4.31, -3.29) |
| RMSSD (%) | per hot day | within person | -2.96 | -3.23 (-3.58, -2.87) |
| RMSSD (%) | per 10 ug/m3 PM2.5 | crude | 0 | +3.00 (0.43, 5.63) |
| RMSSD (%) | per 10 ug/m3 PM2.5 | adjusted for heat | 0 | +0.45 (-1.74, 2.69) |

- The within-person model recovers the heat effects. The crude RMSSD estimate is a little more negative than the truth; I have not investigated why.
- **PM2.5 looks associated with RMSSD until heat is adjusted for**: PM2.5 peaks in winter and hot days in spring, so the hot-season and cool-season recordings differ in both. A good negative-control example.
- **Detector error**: on clean recordings the detector matches the true heart rate and RMSSD almost exactly (median error 0.0). On the 32 noisy recordings RMSSD is overestimated by a median of 114 ms; filtering them out matters, and including them widens the heat estimate (-2.7% [-4.1, -1.3]).

## Gaps

Heart rate, mean NN, SDNN, RMSSD, pNN50, the HRV algorithm, the derived-from-waveform type and the units are tutorial placeholders (2082599xxx), not approved vocabulary; WaveformWG issue 13 asks for them. Wearable recordings reuse the `Diagnostic ECG` occurrence concept and have no visit. See `../vocabulary_gaps.csv`.
