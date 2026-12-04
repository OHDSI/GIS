#!/bin/bash
# in_2021_adm2_geoboundaries_postgis.sh: finish ETL (clean geometries, add the local geometry column)
psql -d $POSTGRES_DB -U $POSTGRES_USER -p $POSTGRES_PORT -h gaia-db -c "
UPDATE in_2021_adm2_geoboundaries
  SET geom=ST_MakeValid(ST_RemoveRepeatedPoints(geom));" 2>&1
psql -d $POSTGRES_DB -U $POSTGRES_USER -p $POSTGRES_PORT -h gaia-db -c "
ALTER TABLE in_2021_adm2_geoboundaries DROP COLUMN IF EXISTS geom_local CASCADE;
SELECT AddGeometryColumn ('in_2021_adm2_geoboundaries', 'geom_local', 4326, 'multipolygon', 2);
UPDATE in_2021_adm2_geoboundaries
  SET geom_local=ST_MakeValid(ST_RemoveRepeatedPoints(ST_Transform(ST_Multi(geom),4326)));
CREATE INDEX in_2021_adm2_geoboundaries_geom_local_idx ON in_2021_adm2_geoboundaries USING GIST (geom_local);
NOTIFY pgrst, 'reload schema';
" 2>&1
