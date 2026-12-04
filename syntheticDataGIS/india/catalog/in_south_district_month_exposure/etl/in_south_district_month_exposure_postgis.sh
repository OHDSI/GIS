#!/bin/bash
# in_south_district_month_exposure_postgis.sh: copy the district polygons and join the monthly series on shapeid
psql -d $POSTGRES_DB -U $POSTGRES_USER -p $POSTGRES_PORT -h gaia-db -c "
ALTER SEQUENCE IF EXISTS in_south_district_month_exposure_ogc_fid_seq RENAME TO temp_ogc_fid_seq;
ALTER INDEX IF EXISTS in_south_district_month_exposure_geom_geom_idx RENAME TO temp_geom_idx;
ALTER TABLE IF EXISTS in_south_district_month_exposure RENAME CONSTRAINT in_south_district_month_exposure_pkey TO temp_pkey;
ALTER TABLE IF EXISTS in_south_district_month_exposure RENAME TO temp;
"
# copy of the polygon dependency
pg_dump -d $POSTGRES_DB -U $POSTGRES_USER -p $POSTGRES_PORT -h gaia-db -t in_2021_adm2_geoboundaries | sed 's/in_2021_adm2_geoboundaries/in_south_district_month_exposure/g' | psql -d $POSTGRES_DB -U $POSTGRES_USER -p $POSTGRES_PORT -h gaia-db
psql -d $POSTGRES_DB -U $POSTGRES_USER -p $POSTGRES_PORT -h gaia-db -c "
ALTER TABLE in_south_district_month_exposure
  ADD COLUMN IF NOT EXISTS pm25_mean jsonb,
  ADD COLUMN IF NOT EXISTS hot_days_p95 jsonb;
UPDATE in_south_district_month_exposure
SET pm25_mean = temp.pm25_mean, hot_days_p95 = temp.hot_days_p95
FROM temp
WHERE in_south_district_month_exposure.shapeid = temp.shapeid;
DROP TABLE temp CASCADE;
"
