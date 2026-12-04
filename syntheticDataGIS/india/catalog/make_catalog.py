"""Writes the two gaiaCatalog entries used by the India example (copied into gaiaCatalog/datastore/data by the build).
Templates follow the synthetic_county_ses and us_2023_county_tl entries."""
import json, pathlib, stat
ROOT = pathlib.Path(__file__).parent
GEO, EXP = "in_2021_adm2_geoboundaries", "in_south_district_month_exposure"
GB_URL = "https://www.geoboundaries.org/data/snapshots/1c423398df24ddf6e730b116567d2181c9782778d0459c3f3b76ca2f9f12b6bc/gbOpen/IND/ADM2/geoBoundaries-IND-ADM2.geojson"
EXP_URL = "https://raw.githubusercontent.com/OHDSI/GIS/main/syntheticDataGIS/india/data/exposure_district_month_south.csv"

HEAD = """#!/bin/bash

# {id}_osgeo.sh
# Download and ETL into postGIS from osgeo_postgis container
#
# Data source: {url}
# Destination postGIS table: {id}

# set credentials from postgres defaults and secret files
export POSTGRES_PASSWORD=$(cat $PG_PASSWORD_FILE)

# create directory structure and move into it
mkdir -p /data/{id}/download -p /data/{id}/etl
chmod -R 777 /data/{id}
cd /data/{id}

# check for existence
export TZ=EST5EDT
do_update=0
list=$(ls)
file=datestamp
exists=$(test "${{list#*$file}}" != "$list" && echo 1)
if [[ $exists ]]; then
  update_frequency='Never'
  no_update='-- As Needed Never'
  no_update=$(test "${{no_update#*$update_frequency}}" != "$no_update" && echo 1)
  if [[ ! $no_update ]]; then
    last_update=$(date -d "$(cat datestamp)" '+%s')
    check_date="$(date -d '-'"$update_frequency" '+%s')"
    if [[ "$check_date -ge $last_update" ]]; then do_update=1; fi
  fi
else do_update=1; fi

# download if needed
if [[ $do_update = 1 ]]; then
  attempts=0
  until (
    wget --retry-connrefused --waitretry=1 --read-timeout=20 --timeout=15 -t 10 -O download/{id}.{ext} '{url}' 2>&1
  ); do
    ((attempts++))
    if (( attempts > 3 )); then echo $?; break; fi
  done
  echo $(date '+%F %T') > datestamp
fi

"""
GEO_LOAD = """# load into postGIS (all India districts; the south subset is selected by the exposure entry's join)
ogr2ogr -lco GEOMETRY_NAME=geom -f PostgreSQL PG:"dbname=$POSTGRES_DB port=$POSTGRES_PORT user=$POSTGRES_USER password=$POSTGRES_PASSWORD host='gaia-db'" download/{id}.geojson -nlt multipolygon -nln {id}
echo success: {id}.geojson loaded with ogr2ogr
"""
EXP_SQL = ("-dialect sqlite -sql \"SELECT shapeID AS shapeid, "
  "JSON_GROUP_OBJECT(start_date || '/' || DATE(start_date, '+1 month', '-1 day'), pm25) AS pm25_mean, "
  "JSON_GROUP_OBJECT(start_date || '/' || DATE(start_date, '+1 month', '-1 day'), hot_days_p95) AS hot_days_p95 "
  "FROM (SELECT shapeID, DATE(PRINTF('%04d-%02d-01', year, month)) AS start_date, CAST(pm25 AS decimal) AS pm25, CAST(hot_days_p95 AS decimal) AS hot_days_p95 FROM {id}) GROUP BY shapeID\" "
  "-lco COLUMN_TYPES=\"pm25_mean=jsonb,hot_days_p95=jsonb\" -nlt NONE")
EXP_LOAD = ("# load into a plain table; the district polygons are joined in the postgis step\n"
  "ogr2ogr -f PostgreSQL PG:\"dbname=$POSTGRES_DB port=$POSTGRES_PORT user=$POSTGRES_USER password=$POSTGRES_PASSWORD host='gaia-db'\" download/{id}.csv "
  + EXP_SQL + " -nln {id}\necho success: {id}.csv loaded with ogr2ogr\n")

GEO_PG = """#!/bin/bash
# {id}_postgis.sh: finish ETL (clean geometries, add the local geometry column)
psql -d $POSTGRES_DB -U $POSTGRES_USER -p $POSTGRES_PORT -h gaia-db -c "
UPDATE {id}
  SET geom=ST_MakeValid(ST_RemoveRepeatedPoints(geom));" 2>&1
psql -d $POSTGRES_DB -U $POSTGRES_USER -p $POSTGRES_PORT -h gaia-db -c "
ALTER TABLE {id} DROP COLUMN IF EXISTS geom_local CASCADE;
SELECT AddGeometryColumn ('{id}', 'geom_local', 4326, 'multipolygon', 2);
UPDATE {id}
  SET geom_local=ST_MakeValid(ST_RemoveRepeatedPoints(ST_Transform(ST_Multi(geom),4326)));
CREATE INDEX {id}_geom_local_idx ON {id} USING GIST (geom_local);
NOTIFY pgrst, 'reload schema';
" 2>&1
"""
EXP_PG = """#!/bin/bash
# {id}_postgis.sh: copy the district polygons and join the monthly series on shapeid
psql -d $POSTGRES_DB -U $POSTGRES_USER -p $POSTGRES_PORT -h gaia-db -c "
ALTER SEQUENCE IF EXISTS {id}_ogc_fid_seq RENAME TO temp_ogc_fid_seq;
ALTER INDEX IF EXISTS {id}_geom_geom_idx RENAME TO temp_geom_idx;
ALTER TABLE IF EXISTS {id} RENAME CONSTRAINT {id}_pkey TO temp_pkey;
ALTER TABLE IF EXISTS {id} RENAME TO temp;
"
# copy of the polygon dependency
pg_dump -d $POSTGRES_DB -U $POSTGRES_USER -p $POSTGRES_PORT -h gaia-db -t {geo} | sed 's/{geo}/{id}/g' | psql -d $POSTGRES_DB -U $POSTGRES_USER -p $POSTGRES_PORT -h gaia-db
psql -d $POSTGRES_DB -U $POSTGRES_USER -p $POSTGRES_PORT -h gaia-db -c "
ALTER TABLE {id}
  ADD COLUMN IF NOT EXISTS pm25_mean jsonb,
  ADD COLUMN IF NOT EXISTS hot_days_p95 jsonb;
UPDATE {id}
SET pm25_mean = temp.pm25_mean, hot_days_p95 = temp.hot_days_p95
FROM temp
WHERE {id}.shapeid = temp.shapeid;
DROP TABLE temp CASCADE;
"
"""

def ld(id_, name, desc, url, lic, extra_vars, based_on=None):
    d = {"@context": {"@vocab": "https://schema.org/", "dct": "http://purl.org/dc/terms/", "qudt": "http://qudt.org/schema/qudt/"},
         "@type": "Dataset", "@id": f"https://github.com/OHDSI/gaiaCatalog/tree/main/datastore/data/{id_}", "name": name,
         "creator": [{"@type": "Organization", "name": "OHDSI GIS Working Group"}], "url": url,
         "provider": [{"@type": "Organization", "name": "OHDSI GIS Working Group"}], "license": lic,
         "spatialCoverage": [{"@type": "Place", "name": "Southern India (Andhra Pradesh, Karnataka, Kerala, Puducherry, Tamil Nadu, Telangana)"}],
         "temporalCoverage": "2018-01-01/2023-12-31", "type": "Vector Dataset", "datePublished": "2026-12-03", "dateModified": "2026-12-03",
         "description": desc, "keywords": ["India", "district", "PM2.5", "heat", "OHDSI tutorial"], "@language": "en",
         "measurementTechnique": [
           {"@type": "DefinedTerm", "description": "GIS Data Structure for Representation", "inDefinedTermSet": {"@type": "DefinedTermSet", "name": "dataRepresentation"}, "termCode": "vector"},
           {"@type": "DefinedTerm", "description": "GIS Vector Geometery", "inDefinedTermSet": {"@type": "DefinedTermSet", "name": "vectorGeometry"}, "termCode": "multipolygon"}],
         "additionalProperty": [{"@type": "PropertyValue", "propertyID": "http://dbpedia.org/resource/Spatial_reference_system", "value": "https://epsg.io/4326"}],
         "variableMeasured": extra_vars, "version": "2026-12-03"}
    if based_on: d["isBasedOn"] = [{"@id": f"https://gdsc.idsc.miami.edu/details/{based_on}", "@type": "Dataset", "name": based_on}]
    return d

def var(name, desc, concept, unit_code, unit_text, lo, hi):
    return {"@type": "PropertyValue", "name": name, "description": desc, "propertyID": str(concept), "qudt:dataType": "jsonb",
            "unitCode": str(unit_code), "unitText": unit_text, "minValue": str(lo), "maxValue": str(hi), "startDate": "2018-01-01", "endDate": "2023-12-31"}

def write(id_, etl, ldj, osgeo, pg, ext):
    d = ROOT / id_; (d / "etl").mkdir(parents=True, exist_ok=True)
    (d / f"meta_etl_{id_}.json").write_text(json.dumps(etl, indent=2) + "\n")
    (d / f"meta_json-ld_{id_}.json").write_text(json.dumps(ldj, indent=2) + "\n")
    for n, t in ((f"{id_}_osgeo.sh", osgeo), (f"{id_}_postgis.sh", pg)):
        p = d / "etl" / n; p.write_text(t); p.chmod(0o755)

# --- districts
write(GEO,
  {"rights": "ODbL-1.0", "structure": "vector", "geometry": "multipolygon", "epsg": "EPSG:4326", "local_epsg": "EPSG:4326", "source": GB_URL,
   "file": [GEO], "extension": "geojson", "download": "wget", "table": GEO, "format": "geojson", "up": "true", "podID": "gaia-db",
   "update_frequency": "Never", "checksum": "TBD"},
  ld(GEO, "India district boundaries (ADM2), geoBoundaries gbOpen",
     "District boundaries of India (ADM2, about 2021 vintage) from geoBoundaries gbOpen (Runfola et al. 2020), 735 features keyed by shapeID. Licence ODbL 1.0 (database rights): attribute geoBoundaries and share-alike for derived databases.",
     "https://www.geoboundaries.org/", "odbl-1.0", []),
  HEAD.format(id=GEO, url=GB_URL, ext="geojson") + GEO_LOAD.format(id=GEO), GEO_PG.format(id=GEO), "geojson")

# --- monthly exposure
PM_CONCEPT, HOT_CONCEPT = 2052499839, 0
write(EXP,
  {"rights": "CC-BY-4.0", "temporal_extent": ["2018-01-01", "2023-12-31"], "structure": "vector", "geometry": "multipolygon", "temporal_dimension": "1 month",
   "epsg": "EPSG:4326", "fields": ["shapeid", "pm25_mean", "hot_days_p95"],
   "attributes": [
     "shapeid;geoBoundaries shapeID of the district;geoBoundaries;varchar;;;;",
     f"pm25_mean;Series of monthly mean PM2.5 (ACAG V6.GL.03, 0.1 degree) averaged over the grid cells inside each district, jsonb keyed by YYYY-MM-DD/YYYY-MM-DD;ACAG V6.GL.03;jsonb;micrograms/cubic meter;32964;5.57;95.39;2018-01-01;2023-12-31;{PM_CONCEPT}",
     f"hot_days_p95;Series of the number of days in the month with daily maximum 2 m temperature (05-12 UTC maximum, ERA5-Land) above the district's own 95th percentile for 2018-2023, jsonb keyed by YYYY-MM-DD/YYYY-MM-DD;ERA5-Land;jsonb;days;;0;31;2018-01-01;2023-12-31;{HOT_CONCEPT}"],
   "local_epsg": "EPSG:4326", "derive": [], "service": ["file"], "source": EXP_URL, "file": [EXP], "extension": "csv", "download": "wget", "table": EXP, "format": "csv",
   "dependency": [GEO], "etl_parameters": EXP_SQL.replace("{id}", EXP), "custom_etl": "join", "custom_parameters": "column;temp;shapeID;pm25_mean;jsonb;shapeID;hot_days_p95;jsonb",
   "up": "true", "podID": "gaia-db", "update_frequency": "Never", "checksum": "TBD"},
  ld(EXP, "Monthly PM2.5 and heat exposure by southern India district, 2018-2023",
     "Monthly district series for 129 southern-India districts: PM2.5 from the ACAG V6.GL.03 satellite-derived product (0.1 degree) and the monthly count of hot days (daily maximum 2 m temperature from ERA5-Land above the district's own 95th percentile). Cell values are averaged over grid-cell centres inside each district. Attached to the geoBoundaries ADM2 polygons.",
     "https://github.com/OHDSI/GIS/tree/main/syntheticDataGIS/india", "cc-by-4.0",
     [var("pm25_mean", "Monthly mean PM2.5 (jsonb, date-range keys)", PM_CONCEPT, 32964, "micrograms/cubic meter", 5.57, 95.39),
      var("hot_days_p95", "Days per month above the district's own 95th percentile of daily maximum temperature (jsonb, date-range keys)", HOT_CONCEPT, "", "days", 0, 31)],
     based_on=GEO),
  HEAD.format(id=EXP, url=EXP_URL, ext="csv") + EXP_LOAD.replace("{id}", EXP), EXP_PG.format(id=EXP, geo=GEO), "csv")
print("wrote", GEO, EXP)
