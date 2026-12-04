#!/bin/bash

# in_south_district_month_exposure_osgeo.sh
# Download and ETL into postGIS from osgeo_postgis container
#
# Data source: https://raw.githubusercontent.com/OHDSI/GIS/main/syntheticDataGIS/india/data/exposure_district_month_south.csv
# Destination postGIS table: in_south_district_month_exposure

# set credentials from postgres defaults and secret files
export POSTGRES_PASSWORD=$(cat $PG_PASSWORD_FILE)

# create directory structure and move into it
mkdir -p /data/in_south_district_month_exposure/download -p /data/in_south_district_month_exposure/etl
chmod -R 777 /data/in_south_district_month_exposure
cd /data/in_south_district_month_exposure

# check for existence
export TZ=EST5EDT
do_update=0
list=$(ls)
file=datestamp
exists=$(test "${list#*$file}" != "$list" && echo 1)
if [[ $exists ]]; then
  update_frequency='Never'
  no_update='-- As Needed Never'
  no_update=$(test "${no_update#*$update_frequency}" != "$no_update" && echo 1)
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
    wget --retry-connrefused --waitretry=1 --read-timeout=20 --timeout=15 -t 10 -O download/in_south_district_month_exposure.csv 'https://raw.githubusercontent.com/OHDSI/GIS/main/syntheticDataGIS/india/data/exposure_district_month_south.csv' 2>&1
  ); do
    ((attempts++))
    if (( attempts > 3 )); then echo $?; break; fi
  done
  echo $(date '+%F %T') > datestamp
fi

# load into a plain table; the district polygons are joined in the postgis step
ogr2ogr -f PostgreSQL PG:"dbname=$POSTGRES_DB port=$POSTGRES_PORT user=$POSTGRES_USER password=$POSTGRES_PASSWORD host='gaia-db'" download/in_south_district_month_exposure.csv -dialect sqlite -sql "SELECT shapeID AS shapeid, JSON_GROUP_OBJECT(start_date || '/' || DATE(start_date, '+1 month', '-1 day'), pm25) AS pm25_mean, JSON_GROUP_OBJECT(start_date || '/' || DATE(start_date, '+1 month', '-1 day'), hot_days_p95) AS hot_days_p95 FROM (SELECT shapeID, DATE(PRINTF('%04d-%02d-01', year, month)) AS start_date, CAST(pm25 AS decimal) AS pm25, CAST(hot_days_p95 AS decimal) AS hot_days_p95 FROM in_south_district_month_exposure) GROUP BY shapeID" -lco COLUMN_TYPES="pm25_mean=jsonb,hot_days_p95=jsonb" -nlt NONE -nln in_south_district_month_exposure
echo success: in_south_district_month_exposure.csv loaded with ogr2ogr
