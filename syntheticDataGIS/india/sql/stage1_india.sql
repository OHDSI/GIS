-- Stage 1b (India): persons, residences and location history from persons.csv; exports LOCATION.csv / LOCATION_HISTORY.csv for gaiaDB.
-- Expects demo.persons_src (persons.csv) and demo.district_reference (district_reference.csv) to be filled by the build script.

INSERT INTO omopgis.PERSON(person_id, gender_concept_id, year_of_birth, month_of_birth, race_concept_id, ethnicity_concept_id,
                           location_id, person_source_value, gender_source_value)
SELECT person_id,
       CASE WHEN male = 1 THEN 8507 ELSE 8532 END,
       2018 - age_2018,
       1 + person_id % 12,
       0, 0, person_id,
       'FAKE PERSON: ' || substr(md5(person_id::text), 1, 9),
       CASE WHEN male = 1 THEN 'M' ELSE 'F' END
FROM demo.persons_src;

INSERT INTO omopgis.OBSERVATION_PERIOD(observation_period_id, person_id, observation_period_start_date, observation_period_end_date, period_type_concept_id)
SELECT person_id, person_id, '2018-01-01', '2023-12-31', 32817 FROM demo.persons_src;

-- Each residence is a random point inside the real district polygon, so a spatial join recovers the district.
INSERT INTO omopgis.LOCATION(location_id, address_1, city, state, county, location_source_value, country_concept_id, country_source_value, latitude, longitude)
SELECT s.person_id,
       NULL,
       d.shapename,
       CASE d.state WHEN 'Andhra Pradesh' THEN 'AP' WHEN 'Karnataka' THEN 'KA' WHEN 'Kerala' THEN 'KL' WHEN 'Puducherry' THEN 'PY'
                    WHEN 'Tamil Nadu' THEN 'TN' WHEN 'Telangana' THEN 'TG' ELSE left(d.state, 2) END,   -- location.state is varchar(2): ISO 3166-2:IN codes
       d.shapename,
       'DISTRICT-' || d.shapeid,
       0, 'IN',
       ST_Y(pt.geom), ST_X(pt.geom)
FROM demo.persons_src s
JOIN public.in_2021_adm2_geoboundaries g ON g.shapeid = s.shapeid
JOIN demo.district_reference d ON d.shapeid = s.shapeid
-- ST_GeneratePoints can return nothing for fragmented multipolygons (Puducherry): retry with other seeds, then fall back to the largest part
CROSS JOIN LATERAL (SELECT COALESCE(
        ST_GeometryN(ST_GeneratePoints(g.geom_local, 1, s.person_id), 1),
        ST_GeometryN(ST_GeneratePoints(g.geom_local, 1, s.person_id + 1000000), 1),
        ST_GeometryN(ST_GeneratePoints(g.geom_local, 1, s.person_id + 2000000), 1),
        ST_GeometryN(ST_GeneratePoints((SELECT p.geom FROM ST_Dump(g.geom_local) p ORDER BY ST_Area(p.geom) DESC LIMIT 1), 1, s.person_id), 1)) AS geom) pt
ORDER BY s.person_id;

-- Residence relationship 2052496995 (OMOP GIS 'Patient Residence'); domain 1147314 = Person. Static residence in this version.
INSERT INTO omopgis.location_history(location_id, relationship_type_concept_id, domain_id, entity_id, start_date, end_date)
SELECT person_id, 2052496995, 1147314, person_id, '2018-01-01'::date, '2023-12-31'::date FROM demo.persons_src;

COPY (SELECT location_id, address_1, address_2, city, state, zip, county, location_source_value,
             country_concept_id, country_source_value, latitude, longitude
      FROM omopgis.location ORDER BY location_id)
  TO '/tmp/LOCATION.csv' WITH (FORMAT csv, HEADER true);
COPY (SELECT location_id, relationship_type_concept_id, domain_id, entity_id, start_date, end_date
      FROM omopgis.location_history ORDER BY entity_id, start_date)
  TO '/tmp/LOCATION_HISTORY.csv' WITH (FORMAT csv, HEADER true);
