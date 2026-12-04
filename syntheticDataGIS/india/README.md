# India example: real PM2.5 and heat, synthetic persons, known truth

Synthetic adults placed in 129 real southern-India districts (Andhra Pradesh, Karnataka, Kerala, Puducherry, Tamil Nadu, Telangana; the enclaves Yanam, Karaikal and Mahe are dropped). Exposures are **real**; persons and outcomes are **synthetic**, generated from a known model so effect estimates can be checked against an answer key.

## Data

| Layer | Source | Licence |
|---|---|---|
| Districts (ADM2, ~2021) | geoBoundaries gbOpen, Runfola et al. 2020 | ODbL 1.0 |
| PM2.5, monthly 0.1 degree | ACAG V6.GL.03 (CNN, 2018-2023) | check the ACAG terms |
| 2 m temperature, hourly 0.1 degree | Copernicus ERA5-Land (05-12 UTC, 2018-2023) | Copernicus licence |
| Population weights | WorldPop India 2020 constrained, 100 m | CC BY 4.0 |

`data/` holds the derived district-month table (`exposure_district_month_south.csv`: PM2.5, mean daily maximum temperature, hot days) and district populations. The raw rasters are not stored here. `prep/` has the scripts that produced them (written for docker mounts; paths need adjusting).

- **Hot day**: daily maximum (max of the 05-12 UTC hours, approximating the IST afternoon) above the district's own 95th percentile over 2018-2023. `hot_days_40` counts days at 40 C or above, for mapping.
- Cell values are averaged over grid-cell centres inside each district.

## Build

```sh
./build_india_dataset.sh [--clean] [--keep-running]
```

Needs docker, git and python3. The script uses the pinned gaia-db image and gaiaCatalog commit of the US build (the image is amd64 only, so it is slow on Apple Silicon; about 15 minutes here):

| Step | What happens |
|---|---|
| 1 | `generate_cohort.py` writes persons, `district_reference.csv`, and a **direct-join reference** of outcomes (exposure read straight from `data/`) to `out/` |
| 2 | Two gaiaCatalog entries (`catalog/`, written by `make_catalog.py`) are copied into the pinned gaiaCatalog checkout: `in_2021_adm2_geoboundaries` (district polygons) and `in_south_district_month_exposure` (monthly PM2.5 and hot-day series joined to the polygons) |
| 3 | `backbone.ingest_datasource()` loads both; `sql/stage1_india.sql` creates OMOP persons, a random residence point inside each real district, `location` and `location_history` |
| 4 | gaiaDB `load_location_data`, `gdsc_load_all_variables` and `spatial_join_from_catalog` derive `external_exposure`: 7.2 M rows (50,000 persons x 72 months x 2 variables) |
| 5 | `draw_from_gaia.py` draws outcomes from the **derived** exposure rows and loads `condition_occurrence` |
| 6 | Checks: every person has a residence, every point lies inside its district, exposure row count |

**Check that matters:** the outcomes drawn from gaiaDB's output are identical (14,173 events) to the direct-join reference, so the spatial-temporal join reproduces the exposure exactly.

`estimate.py` (in a docker python with numpy, pandas, statsmodels) fits logistic models on a person-month panel (every event plus 15% of non-events, SE clustered by district) and writes `out/estimates.csv`.

## The model and the answer key

50,000 persons, 72 months, static residence (no movers yet). Persons and events are seeded (20261203). Monthly event probability is logistic in PM2.5 (per 10 ug/m3), hot days, age, sex, district SES (correlated about -0.3 with district PM2.5, so it confounds) and a district random effect.

| Outcome | True OR per 10 ug/m3 PM2.5 | True OR per hot day |
|---|---|---|
| COPD exacerbation | 1.25 | 1 |
| Asthma exacerbation | 1.15 | 1 |
| Heat illness | 1 | 1.15 |
| Acute kidney injury | 1 | 1.04 |
| Appendicitis (negative control) | 1 | 1 |

These effects are chosen to be recoverable. They are **not** real-world effect sizes. In the adjusted models the estimates are close to the truth (COPD 1.26 [1.23, 1.30] per 10 ug/m3 against 1.25; heat illness 1.145 [1.140, 1.150] per hot day against 1.15) and the negative control is null for both exposures (PM2.5 1.007 [0.969, 1.047], hot days 0.994 [0.982, 1.006]). The crude PM2.5 estimates are biased upward by SES confounding (COPD 1.29, asthma 1.18).

## Figures and the waveform bridge

`figures/` has the talk figures (`make_figures.py`). [`pulse/`](pulse/README.md) adds synthetic wearable ECG for 300 of the persons (heat and heart rate variability) through the Waveform Extension; `vocabulary_gaps.csv` lists the placeholders used by both examples.

## ARES demo

The build also writes a CDM extract to `out/cdm/` (gitignored). `../ares/run_pipeline_india.sh [path/to/Achilles]`
turns it into a DuckDB CDM, runs Achilles, the Data Quality Dashboard and `exportToAres()` with district and state
level geographic export, and adds the result to `../ares/demo-data` as the `SYNTH-INDIA` source next to the US
tutorial data. Districts and states use the `custom` id scheme with boundary packs from `../ares/india/make_boundaries.py`.
The GitHub Pages workflow publishes it at `<site>/ares-demo/`. Hot days use the placeholder concept 2082599601 there.

## Data sources and credits

The synthetic persons and outcomes are released with this repository. The exposure values and boundaries below come
from third-party datasets, and anything derived from them (the exposure tables, the Gaia catalog entries, the ARES demo,
the figures) must carry these credits.

| Data | Provider and licence | Credit to give                                                                                                                                                                                                                                                                                                                                                                                                                         |
|---|---|----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| PM2.5 | Atmospheric Composition Analysis Group, Washington University in St. Louis, SatPM2.5 V6.GL.03. CC BY 4.0. | "Contains PM2.5 data from the Atmospheric Composition Analysis Group (Washington University in St. Louis), SatPM2.5 V6.GL.03, CC BY 4.0, aggregated to districts and monthly means." Cite the method paper (Shen et al. 2024, ACS ES&T Air, https://doi.org/10.1021/acsestair.5c00251) and the access statement: "SatPM2.5 V6.GL.03 was accessed on 2 December 2026 from https://registry.opendata.aws/surface-pm2-5-v6gl."                        |
| Temperature | ERA5-Land, Copernicus Climate Change Service (C3S) Climate Data Store. Licence to use Copernicus Products (CC BY style). | "Generated using Copernicus Climate Change Service information 2026. Contains modified Copernicus Climate Change Service information; neither the European Commission nor ECMWF is responsible for any use made of it." Cite: Muñoz Sabater, J. (2019), ERA5-Land hourly data from 1950 to present, C3S CDS, doi:10.24381/cds.e2161bac. Here the daily maximum at 05 to 12 UTC is counted against each district's own 95th percentile. |
| District boundaries | geoBoundaries gbOpen, India ADM2 (shapeID 76128533), source Pathways Data Pvt. Ltd., lgdirectory.gov.in. **ODbL 1.0.** | Cite Runfola et al. (2020), "geoBoundaries: A global database of political administrative boundaries", PLoS ONE 15(4): e0231866. Credit the source above.                                                                                                                                                                                                                                                                              |
| Population weights | WorldPop India 2020 constrained 100 m. CC BY 4.0, doi:10.5258/SOTON/WP00684 (per the WorldPop product page; the licence file in the India download folder was not opened). | "WorldPop (www.worldpop.org), University of Southampton." Used only to decide where synthetic people live.                                                                                                                                                                                                                                                                                                                             |

**Share-alike.** The simplified district and state boundary files in `../ares/india/` are an adapted ODbL database. If
you redistribute them, keep them under ODbL, say they are adapted from geoBoundaries (simplified, states dissolved from
districts), and keep this credit with them. The synthetic persons and the exposure values only carry district ids and are
not covered by that condition; that reading has not had a legal review.

Maps in this example follow geoBoundaries, not the Survey of India, so they are not official depictions of India's borders.

## Known gaps

- `hot_days_p95` has no vocabulary concept (`exposure_concept_id` 0); PM2.5 reuses the US annual-mean concept 2052499839 as in the US build. Both are vocabulary gaps to close (for example through CustomVocabularyBuilder).
- Heat illness, acute kidney injury and appendicitis have no concept in the mini vocabulary (`condition_concept_id` 0, name in `condition_source_value`); COPD and asthma use SNOMED concepts.
- Person-level SES is in the generator only (not yet an SDOH observation or a catalog source), movers are not simulated, and there is no clinical detail beyond `condition_occurrence`.
- The ACAG and Copernicus terms still need checking before the derived table is published.
