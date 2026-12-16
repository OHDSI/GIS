#!/usr/bin/env bash
# Adds the European NUTS example (syntheticDataGIS/ares/europe) to syntheticDataGIS/ares/demo-data as a second
# ARES source (SYNTH-EUROPE), next to the US tutorial dataset. It runs the European CDM through Achilles,
# the Data Quality Dashboard and Achilles::exportToAres() (NUTS 3 and NUTS 2 level geographic export,
# with the boundary packs from europe/make_boundaries.py), then rebuilds the AresIndexer network indexes
# over both sources. The existing SYNTH-GIS source is left as it is.
#
#   run_pipeline_europe.sh [path/to/Achilles]
#
# Needs europe/out/cdm from `python3 europe/generate_cohort.py europe/out` (run it first), Docker, and an image with R,
# DatabaseConnector, duckdb, CommonDataModel and DataQualityDashboard (default ohdsi/gaia-core:main).
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
gis="$(cd "$here/../.." && pwd)"
image="${IMAGE:-ohdsi/gaia-core:main}"
achilles="${1:-}"
extract="$gis/syntheticDataGIS/ares/europe/out/cdm"
[ -f "$extract/external_exposure.csv" ] || { echo "missing $extract: run syntheticDataGIS/ares/europe/generate_cohort.py <out dir> first" >&2; exit 1; }
[ -d "$here/demo-data" ] || { echo "missing $here/demo-data: run run_pipeline.sh first" >&2; exit 1; }
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
cp -R "$here/demo-data" "$work/ares-all"

mounts=(-v "$gis:/gis:ro" -v "$work:/work")
install_achilles=""
if [ -n "$achilles" ]; then
  mounts+=(-v "$(cd "$achilles" && pwd):/achilles:ro")
  install_achilles='mkdir -p /tmp/src && cp -r /achilles/. /tmp/src/ && R CMD INSTALL --no-docs --no-test-load -l /work/rlib /tmp/src >/work/achilles-install.log'
fi

docker run --rm --entrypoint "" "${mounts[@]}" \
  -e GEO_REGION_COLUMNS="county=nuts3_id,state=nuts2_id" -e GEO_ID_SCHEME=custom \
  -e GEO_BOUNDARY_PATH=/gis/syntheticDataGIS/ares/europe "$image" bash -euc "
  mkdir -p /work/rlib
  $install_achilles
  export R_LIBS=/work/rlib
  Rscript -e 'if (!requireNamespace(\"AresIndexer\", quietly = TRUE)) remotes::install_github(\"OHDSI/AresIndexer\", lib = \"/work/rlib\", upgrade = \"never\")'
  Rscript /gis/syntheticDataGIS/ares/europe/build_cdm_europe.R /gis/syntheticDataGIS/ares/europe/out/cdm /gis/syntheticDataGIS/data /gis/inst/ddl/5.4/duckdb /work/cdm.duckdb
  Rscript /gis/syntheticDataGIS/ares/run_ares_pipeline.R /work/cdm.duckdb /work/out 'Synthetic European NUTS Exposure Dataset'
  cp -R /work/out/ares/. /work/ares-all/
  Rscript /gis/syntheticDataGIS/ares/index_ares_data.R /work/ares-all
"
rm -rf "$here/demo-data"
cp -R "$work/ares-all" "$here/demo-data"
echo "wrote $here/demo-data ($(du -sh "$here/demo-data" | cut -f1))"
