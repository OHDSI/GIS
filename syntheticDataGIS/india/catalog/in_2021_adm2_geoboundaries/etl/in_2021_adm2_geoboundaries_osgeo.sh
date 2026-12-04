#!/bin/bash

# in_2021_adm2_geoboundaries_osgeo.sh
# Download and ETL into postGIS from osgeo_postgis container
#
# Data source: https://www.geoboundaries.org/data/snapshots/1c423398df24ddf6e730b116567d2181c9782778d0459c3f3b76ca2f9f12b6bc/gbOpen/IND/ADM2/geoBoundaries-IND-ADM2.geojson
# Destination postGIS table: in_2021_adm2_geoboundaries

# set credentials from postgres defaults and secret files
export POSTGRES_PASSWORD=$(cat $PG_PASSWORD_FILE)

# create directory structure and move into it
mkdir -p /data/in_2021_adm2_geoboundaries/download -p /data/in_2021_adm2_geoboundaries/etl
chmod -R 777 /data/in_2021_adm2_geoboundaries
cd /data/in_2021_adm2_geoboundaries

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
    wget --retry-connrefused --waitretry=1 --read-timeout=20 --timeout=15 -t 10 -O download/in_2021_adm2_geoboundaries.geojson 'https://www.geoboundaries.org/data/snapshots/1c423398df24ddf6e730b116567d2181c9782778d0459c3f3b76ca2f9f12b6bc/gbOpen/IND/ADM2/geoBoundaries-IND-ADM2.geojson' 2>&1
  ); do
    ((attempts++))
    if (( attempts > 3 )); then echo $?; break; fi
  done
  echo $(date '+%F %T') > datestamp
fi

# load into postGIS (all India districts; the south subset is selected by the exposure entry's join)
ogr2ogr -lco GEOMETRY_NAME=geom -f PostgreSQL PG:"dbname=$POSTGRES_DB port=$POSTGRES_PORT user=$POSTGRES_USER password=$POSTGRES_PASSWORD host='gaia-db'" download/in_2021_adm2_geoboundaries.geojson -nlt multipolygon -nln in_2021_adm2_geoboundaries
echo success: in_2021_adm2_geoboundaries.geojson loaded with ogr2ogr
