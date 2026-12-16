# European NUTS example for the ARES Geographic Exposures report (work in progress)

Persons are in NL, ES (mainland and Balearics), PL and AT; the boundary packs also draw the rest of mainland Europe (1,414 NUTS 3, 296 NUTS 2 regions) so regions without data show grey. 198 NUTS 3 regions (county level), 54 NUTS 2 regions (state level).
Italy and Germany are left out because Eurostat ilc_mdsd08 has no NUTS 2 values for them.

| File | What | Source and licence |
|---|---|---|
| `make_boundaries.py` | Builds the two boundary packs and `nuts3_lookup.csv` from `raw/nuts_l2|l3.geojson` | |
| `boundaries_county.geojson`, `boundaries_state.geojson` | NUTS 3 / NUTS 2 packs, custom id scheme | GISCO NUTS 2021, 1:20M; (c) EuroGeographics, reuse with acknowledgement |
| `nuts3_lookup.csv` | NUTS 3 to NUTS 2, country, degree of urbanisation (GISCO `URBN_TYPE`: 1 city, 2 town/suburb, 3 rural) | GISCO |
| `fetch_deprivation.py`, `deprivation_nuts2.csv` | Material and social deprivation rate (%), NUTS 2, 2014-2025 | Eurostat ilc_mdsd08, attribution |

| `fetch_health_supply.py`, `health_nuts2_year.csv` | Life expectancy at birth and physicians per 100,000, NUTS 2, 2018-2023. Gaps kept (PL physicians before 2021, NL31 and NL33 in 2023). Hospital beds not used: NL reports none at NUTS 2. Physicians come from two Eurostat tables with a series break at 2021 | Eurostat demo_r_mlifexp, hlth_rs_prsrg, hlth_rs_physreg, attribution |
| `population_nuts3.csv` | NUTS 3 population 2021, used to place persons | Eurostat demo_r_pjangrp3 |
| `generate_cohort.py` | 30,000 synthetic persons, residences, 5 outcomes with a known truth, annual exposures; writes `out/cdm/*.csv` and `out/generator_truth.csv`. Picks up `eprtr_nuts3_year.csv` (nuts3, year, industrial_index) when it exists | |
| `build_cdm_europe.R`, `../run_pipeline_europe.sh` | DuckDB CDM, Achilles, DQD and `exportToAres()` with NUTS 3 / NUTS 2 regions (needs Docker) | |

Run: `python3 generate_cohort.py out && ../run_pipeline_europe.sh`. `out/` and `raw/` are gitignored; `fetch_*` and `make_boundaries.py` rebuild the inputs from `raw/`.

Status 2026-12-16: cohort generation runs; the CDM build and ARES export have not been run yet (Docker daemon was not running).
Still to do: E-PRTR industrial layer (EEA services were down on 12-15 and 12-16), CORINE green-space share (CLMS registration), vocabulary_gaps entries for placeholders 2082599701-705.
