#!/usr/bin/env bash
# Builds the India example through the real Gaia pipeline (see README.md):
#   generate_cohort.py (persons + direct-join reference) -> gaiaDB ingests two catalog entries (geoBoundaries districts, monthly
#   PM2.5/heat) -> persons/locations in OMOP -> gaiaDB derives external_exposure -> draw_from_gaia.py draws outcomes from it -> verify.
# Needs docker, git, python3. The gaia-db image is linux/amd64 only (slow on Apple Silicon).
# Usage: ./build_india_dataset.sh [--clean] [--keep-running]
# Env:   GAIA_DB_IMAGE, GAIA_CATALOG_REPO, GAIA_CATALOG_REF, BUILD_DIR
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SYN="$(cd "$HERE/.." && pwd)"
BUILD_DIR="${BUILD_DIR:-$HERE/build}"
OUT_DIR="$HERE/out"
GAIA_DB_IMAGE="${GAIA_DB_IMAGE:-ohdsi/gaia-db@sha256:bd044e2931b11d98a99e730582ab11788fc5beac1442b5c0ada1871c6398957a}"
GAIA_CATALOG_REPO="${GAIA_CATALOG_REPO:-https://github.com/OHDSI/gaiaCatalog.git}"
GAIA_CATALOG_REF="${GAIA_CATALOG_REF:-830b75aa6ae7febb926b05a5dd27e33a00c848d4}"
CONTAINER="${CONTAINER:-gaia-db-india-build}"
VOLUME="${VOLUME:-gaia-india-build-pgdata}"
DB=gaiacore; DBUSER=postgres
GEO_TABLE=in_2021_adm2_geoboundaries
EXP_TABLE=in_south_district_month_exposure
PM25_VARIABLE=pm25_mean
HOT_VARIABLE=hot_days_p95
EXPOSURE_TYPE_CONCEPT=2052499878   # Exposure Type Concept: Air Quality Database

CLEAN=0; KEEP=0
for a in "$@"; do case "$a" in --clean) CLEAN=1;; --keep-running) KEEP=1;; -h|--help) sed -n '2,8p' "${BASH_SOURCE[0]}"; exit 0;; *) echo "unknown option: $a" >&2; exit 2;; esac; done
log() { printf '\n==> %s\n' "$*"; }
die() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }
dbpsql() { docker exec -i "$CONTAINER" psql -U "$DBUSER" -d "$DB" -v ON_ERROR_STOP=1 -q "$@"; }
dbquery() { dbpsql -At -c "$1"; }
pyrun() { docker run --rm -v "$HERE":/w -w /tmp python:3.12-slim bash -c "pip install -q numpy pandas >/dev/null 2>&1; python /w/$*"; }

log "0. Preflight"
for t in docker git python3; do command -v "$t" >/dev/null || die "$t is required"; done
docker info >/dev/null 2>&1 || die "docker daemon is not reachable"
if [ "$CLEAN" = 1 ]; then
  docker rm -f "$CONTAINER" >/dev/null 2>&1 || true; docker volume rm "$VOLUME" >/dev/null 2>&1 || true
  rm -rf "$BUILD_DIR"
fi
mkdir -p "$BUILD_DIR" "$OUT_DIR"

log "1. Persons and the direct-join reference (generate_cohort.py)"
docker run --rm -m 12g -v "$HERE":/w -w /tmp python:3.12-slim bash -c "pip install -q numpy pandas >/dev/null 2>&1; python /w/generate_cohort.py /w/data /w/out"

log "2. gaiaCatalog @ $GAIA_CATALOG_REF plus the two India entries"
CATALOG_DIR="$BUILD_DIR/gaiaCatalog"
[ -d "$CATALOG_DIR/.git" ] || git clone --quiet "$GAIA_CATALOG_REPO" "$CATALOG_DIR"
git -C "$CATALOG_DIR" config core.fileMode false
git -C "$CATALOG_DIR" fetch --quiet origin
git -C "$CATALOG_DIR" checkout --quiet "$GAIA_CATALOG_REF"
CATALOG_SHA="$(git -C "$CATALOG_DIR" rev-parse HEAD)"
python3 "$HERE/catalog/make_catalog.py" >/dev/null
for id in $GEO_TABLE $EXP_TABLE; do
  rm -rf "$CATALOG_DIR/datastore/data/$id"; cp -R "$HERE/catalog/$id" "$CATALOG_DIR/datastore/data/$id"
done
# the exposure entry downloads from GitHub main; for a local build use the checked-in copy instead (datestamp = already downloaded)
mkdir -p "$CATALOG_DIR/datastore/data/$EXP_TABLE/download"
cp "$HERE/data/exposure_district_month_south.csv" "$CATALOG_DIR/datastore/data/$EXP_TABLE/download/$EXP_TABLE.csv"
date '+%F %T' > "$CATALOG_DIR/datastore/data/$EXP_TABLE/datestamp"
chmod -R a+rwX "$CATALOG_DIR/datastore/data"

log "3. gaiaDB container ($GAIA_DB_IMAGE)"
SECRETS_DIR="$BUILD_DIR/secrets"; mkdir -p "$SECRETS_DIR"
[ -f "$SECRETS_DIR/PG_PASSWORD" ] || printf 'gaia-build-local' > "$SECRETS_DIR/PG_PASSWORD"
[ -f "$SECRETS_DIR/AUTH_PASSWORD" ] || printf 'gaia-build-local' > "$SECRETS_DIR/AUTH_PASSWORD"
for f in CDC_APP_TOKEN AIRNOW_API_KEY USGS_USER USGS_PASSWORD CENSUS_API_KEY COPERNICUS_KEY; do [ -f "$SECRETS_DIR/$f" ] || : > "$SECRETS_DIR/$f"; done
chmod -R a+rX "$SECRETS_DIR"
if ! docker ps --format '{{.Names}}' | grep -qx "$CONTAINER"; then
  docker rm -f "$CONTAINER" >/dev/null 2>&1 || true
  docker pull --platform linux/amd64 "$GAIA_DB_IMAGE" >/dev/null
  docker run -d --name "$CONTAINER" --hostname gaia-db --platform linux/amd64 --user postgres:postgres \
    -e POSTGRES_USER="$DBUSER" -e PGUSER="$DBUSER" -e POSTGRES_DB="$DB" -e PGDATABASE="$DB" \
    -e POSTGRES_PASSWORD_FILE=/run/secrets/PG_PASSWORD -e PG_PASSWORD_FILE=/run/secrets/PG_PASSWORD \
    -e AUTHENTICATOR_PASSWORD_FILE=/run/secrets/AUTH_PASSWORD -e INIT_WITH_DATASOURCE_MOUNT=TRUE -e POSTGRES_PORT=5432 -e PGPORT=5432 \
    -e GAIA_COPERNICUS_KEY_FILE=/run/secrets/COPERNICUS_KEY -e USGS_USER_FILE=/run/secrets/USGS_USER -e USGS_PASSWORD_FILE=/run/secrets/USGS_PASSWORD \
    -e CDC_APP_TOKEN_FILE=/run/secrets/CDC_APP_TOKEN -e AIRNOW_API_KEY_FILE=/run/secrets/AIRNOW_API_KEY -e CENSUS_API_KEY_FILE=/run/secrets/CENSUS_API_KEY \
    -v "$VOLUME":/var/lib/postgresql/data -v "$CATALOG_DIR/datastore/data":/data -v "$SECRETS_DIR":/run/secrets:ro "$GAIA_DB_IMAGE" >/dev/null
fi
echo -n "   waiting for the database"
for _ in $(seq 1 120); do
  if docker exec "$CONTAINER" pg_isready -h 127.0.0.1 -U "$DBUSER" -d "$DB" >/dev/null 2>&1 \
     && [ "$(dbquery "SELECT count(*) FROM pg_proc WHERE proname='spatial_join_from_catalog'" 2>/dev/null || echo 0)" -ge 1 ]; then echo " - ready"; break; fi
  echo -n "."; sleep 5
done
dbquery "SELECT 1 FROM pg_proc WHERE proname='spatial_join_from_catalog'" | grep -q 1 || die "gaiaDB did not become ready (docker logs $CONTAINER)"

table_rows() { dbquery "SELECT CASE WHEN to_regclass('$1') IS NULL THEN 0 ELSE (xpath('/row/c/text()', query_to_xml('SELECT count(*) AS c FROM $1', false, true, '')))[1]::text::bigint END"; }
ingest() {
  local id="$1" min="$2" n; n="$(table_rows "public.$id")"
  if [ "$n" -ge "$min" ]; then echo "   $id already ingested ($n rows)"; return; fi
  echo "   ingesting $id ..."
  dbpsql -c "SELECT * FROM backbone.ingest_datasource('$id')" >"$BUILD_DIR/ingest_$id.log" 2>&1 || { tail -n 30 "$BUILD_DIR/ingest_$id.log"; die "ingestion of $id failed"; }
  n="$(table_rows "public.$id")"; [ "$n" -ge "$min" ] || { tail -n 30 "$BUILD_DIR/ingest_$id.log"; die "$id has only $n rows"; }
  echo "   $id: $n rows"
}
log "4. Ingest the catalog entries"
ingest "$GEO_TABLE" 700
ingest "$EXP_TABLE" 700
dbquery "SELECT count(*) FROM public.$EXP_TABLE WHERE $PM25_VARIABLE IS NOT NULL" | grep -qx 129 || die "expected 129 districts with exposure series"

log "5. Stage 1 - OMOP tables, vocabulary, persons, residences"
dbpsql < "$SYN/sql/stage1_ddl.sql" >/dev/null
{
  cat "$SYN/sql/stage1_vocabulary_head.sql"
  for tbl in concept vocabulary domain concept_class relationship concept_relationship concept_ancestor concept_synonym; do
    for f in "$SYN/vocabulary/$tbl.csv" "$SYN/vocab_temp/${tbl}_delta.csv"; do
      [ -f "$f" ] || continue
      echo "COPY stg_$tbl FROM STDIN WITH (FORMAT csv, HEADER true);"; cat "$f"; [ -z "$(tail -c1 "$f")" ] || echo; echo '\.'
    done
  done
  cat "$SYN/sql/stage1_vocabulary_tail.sql"
} | dbpsql >/dev/null
dbpsql <<SQL
CREATE TABLE demo.persons_src (person_id integer PRIMARY KEY, shapeid text, age_2018 integer, male integer, ses_index numeric);
CREATE TABLE demo.district_reference (shapeid text PRIMARY KEY, shapename text, state text, pop2020 numeric, ses_district numeric, re_district numeric);
CREATE TABLE demo.build_info (key varchar(40) PRIMARY KEY, value text NOT NULL);
INSERT INTO demo.build_info VALUES ('built_on', to_char(now() AT TIME ZONE 'UTC', 'YYYY-MM-DD')),
  ('gaia_db_image', '$GAIA_DB_IMAGE'), ('gaia_catalog_commit', '$CATALOG_SHA'),
  ('districts_dataset', '$GEO_TABLE (geoBoundaries gbOpen ADM2, ODbL 1.0)'),
  ('exposure_dataset', '$EXP_TABLE (ACAG V6.GL.03 PM2.5, ERA5-Land hot days)');
SQL
dbpsql -c "\\copy demo.persons_src FROM STDIN WITH (FORMAT csv, HEADER true)" < <(python3 -c "
import csv,sys
r=csv.DictReader(open('$OUT_DIR/persons.csv')); w=csv.writer(sys.stdout); w.writerow(['person_id','shapeid','age_2018','male','ses_index'])
for x in r: w.writerow([x['person_id'],x['shapeID'],x['age_2018'],x['male'],x['ses_index']])")
dbpsql -c "\\copy demo.district_reference FROM STDIN WITH (FORMAT csv, HEADER true)" < "$OUT_DIR/district_reference.csv"
dbpsql < "$HERE/sql/stage1_india.sql" >/dev/null
echo "   $(dbquery 'SELECT count(*) FROM omopgis.person') persons, $(dbquery 'SELECT count(*) FROM omopgis.location') locations"

log "6. gaiaDB: load locations, derive exposure with the catalog spatial join"
dbpsql -c "TRUNCATE working.external_exposure; TRUNCATE working.location_history, working.location CASCADE;"
dbpsql -c "SELECT * FROM working.load_location_data('/tmp/LOCATION.csv', '/tmp/LOCATION_HISTORY.csv')"
dbpsql -c "SELECT * FROM backbone.gdsc_load_all_variables(p_table_id => '$EXP_TABLE', p_geom_label => 'shapename', p_variable_nodata => -999, p_source => 'ACAG PM2.5 and ERA5-Land hot days by district')" | tee "$BUILD_DIR/gdsc_load.log" | cat
if grep -q ' error ' "$BUILD_DIR/gdsc_load.log"; then die "gdsc_load_all_variables reported an error"; fi
dbpsql -c "SELECT working.spatial_join_from_catalog('$PM25_VARIABLE', '$EXP_TABLE', p_exposure_type_concept_id => $EXPOSURE_TYPE_CONCEPT)"
dbpsql -c "SELECT working.spatial_join_from_catalog('$HOT_VARIABLE', '$EXP_TABLE', p_exposure_type_concept_id => $EXPOSURE_TYPE_CONCEPT)"
echo "   $(dbquery 'SELECT count(*) FROM working.external_exposure') exposure rows derived by gaiaDB"

log "7. Stage 2 - outcomes drawn from the derived exposure"
mkdir -p "$OUT_DIR/gaia"
dbpsql -c "\\copy (SELECT e.person_id, e.exposure_start_date, e.exposure_end_date, v.variable_name AS exposure_source_value, e.value_as_number FROM working.external_exposure e JOIN backbone.variable_source v ON v.variable_source_id = e.exposure_source_value::integer ORDER BY 1, 2, 4) TO STDOUT WITH (FORMAT csv, HEADER true)" > "$OUT_DIR/gaia/external_exposure.csv"
docker run --rm -m 12g -v "$HERE":/w -w /tmp python:3.12-slim bash -c "pip install -q numpy pandas >/dev/null 2>&1; python /w/draw_from_gaia.py /w/out /w/out/gaia/external_exposure.csv" | tee "$BUILD_DIR/draw.log"
dbpsql -c "\\copy omopgis.condition_occurrence(person_id, condition_source_value, condition_start_date, condition_concept_id, condition_type_concept_id) FROM STDIN WITH (FORMAT csv, HEADER true)" \
  < <(python3 -c "
import csv,sys
r=csv.DictReader(open('$OUT_DIR/gaia/condition_occurrence.csv')); w=csv.writer(sys.stdout); w.writerow(['person_id','condition_source_value','condition_start_date','condition_concept_id','condition_type_concept_id'])
for x in r: w.writerow([x['person_id'],x['condition_source_value'],x['condition_start_date'],x['condition_concept_id'],32817])")
echo "   $(dbquery 'SELECT count(*) FROM omopgis.condition_occurrence') condition rows"

log "8. Verify"
dbpsql <<'SQL'
SELECT 'persons' AS check, count(*) FROM omopgis.person
UNION ALL SELECT 'exposure rows (expect 2 x 72 x persons)', count(*) FROM working.external_exposure
UNION ALL SELECT 'persons without a location_history row', count(*) FROM omopgis.person p WHERE NOT EXISTS (SELECT 1 FROM omopgis.location_history h WHERE h.entity_id = p.person_id)
UNION ALL SELECT 'points outside their district', count(*) FROM omopgis.location l JOIN public.in_2021_adm2_geoboundaries g ON 'DISTRICT-' || g.shapeid = l.location_source_value WHERE NOT ST_Within(ST_SetSRID(ST_MakePoint(l.longitude, l.latitude), 4326), g.geom_local);
SQL

log "9. CDM extract for the ARES demo (out/cdm)"
mkdir -p "$OUT_DIR/cdm"
for t in person observation_period location location_history condition_occurrence; do
  dbpsql -c "\\copy (SELECT * FROM omopgis.$t ORDER BY 1) TO STDOUT WITH (FORMAT csv, HEADER true)" > "$OUT_DIR/cdm/$t.csv"
done
dbpsql -c "\\copy (SELECT e.external_exposure_id, e.location_id, e.person_id, e.exposure_concept_id, e.exposure_start_date, e.exposure_end_date, e.exposure_type_concept_id, e.exposure_relationship_concept_id, v.variable_name AS exposure_source_value, e.value_as_number, e.unit_concept_id FROM working.external_exposure e JOIN backbone.variable_source v ON v.variable_source_id = e.exposure_source_value::integer ORDER BY 1) TO STDOUT WITH (FORMAT csv, HEADER true)" > "$OUT_DIR/cdm/external_exposure.csv"

log "Done. Outputs in $OUT_DIR (gaia/external_exposure.csv, gaia/condition_occurrence.csv)"
[ "$KEEP" = 1 ] || { docker rm -f "$CONTAINER" >/dev/null; echo "container stopped (volume $VOLUME kept)"; }
