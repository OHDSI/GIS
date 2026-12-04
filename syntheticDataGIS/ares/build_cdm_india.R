#!/usr/bin/env Rscript
# Builds a DuckDB OMOP CDM v5.4 (+ GIS extension tables) for the South India example so that Achilles,
# DQD and exportToAres() can run on it.
#
# Inputs: the CDM extract written by syntheticDataGIS/india/build_india_dataset.sh (out/cdm/*.csv) and
# the tutorial vocabulary tables (syntheticDataGIS/data), which already hold the PM2.5 exposure concept,
# the COPD and asthma concepts and the standard metadata concepts.
#
# Regions outside the US have no FIPS column, so the district id (geoBoundaries shapeID, kept in
# location_source_value as 'DISTRICT-<shapeID>') is added as the non-standard location.district_id
# column that the geographic export reads (see run_pipeline_india.sh for the region options).
#
# Usage: Rscript build_cdm_india.R <India CDM extract dir> <tutorial data dir> <GIS ddl dir> <output .duckdb>
args <- commandArgs(trailingOnly = TRUE)
extractDir <- args[1]; vocabDir <- args[2]; ddlDir <- args[3]; dbFile <- args[4]

suppressMessages({
  library(DatabaseConnector)
  library(DBI)
})
unlink(dbFile)
connectionDetails <- createConnectionDetails(dbms = "duckdb", server = dbFile)

CommonDataModel::executeDdl(
  connectionDetails = connectionDetails, cdmVersion = "5.4", cdmDatabaseSchema = "main",
  executePrimaryKey = FALSE, executeForeignKey = FALSE
)
con <- connect(connectionDetails)
on.exit(disconnect(con))

ddl <- paste(readLines(file.path(ddlDir, "OMOPCDM_duckdb_5.4_ddl.sql")), collapse = "\n")
ddl <- SqlRender::render(ddl, cdmDatabaseSchema = "main")
for (stmt in SqlRender::splitSql(ddl)) executeSql(con, stmt, progressBar = FALSE, reportOverallTime = FALSE)
executeSql(con, "ALTER TABLE location ADD COLUMN district_id VARCHAR(30)", progressBar = FALSE, reportOverallTime = FALSE)

load <- function(table, file, transform = NULL) {
  cols <- tolower(dbGetQuery(con, sprintf("SELECT name FROM pragma_table_info('%s')", table))$name)
  src <- dbGetQuery(con, sprintf("SELECT * FROM read_csv_auto('%s', sample_size=-1) LIMIT 0", file))
  use <- intersect(tolower(names(src)), cols)
  list_ <- paste(sprintf('"%s"', use), collapse = ", ")
  n <- dbExecute(con, sprintf(
    "INSERT INTO %s (%s) SELECT %s FROM read_csv_auto('%s', sample_size=-1, all_varchar=true)",
    table, list_, list_, file
  ))
  cat(sprintf("%-22s %9d rows (%d columns)\n", table, n, length(use)))
}

for (t in c("concept", "concept_ancestor", "concept_relationship", "concept_synonym", "concept_class",
            "vocabulary", "domain", "relationship")) {
  load(t, file.path(vocabDir, paste0(t, ".csv")))
}
for (t in c("person", "observation_period", "condition_occurrence", "location", "location_history",
            "external_exposure")) {
  load(t, file.path(extractDir, paste0(t, ".csv")))
}
dbExecute(con, "UPDATE location SET district_id = replace(location_source_value, 'DISTRICT-', '')")

# Placeholder concept for the monthly hot-day exposure (the exposure was loaded with concept 0). This id
# is a local stand-in, see india/vocabulary_gaps.csv; it is not an approved OMOP concept.
hot <- 2082599601
dbExecute(con, sprintf("
  INSERT INTO concept VALUES (%d, 'Days in month above the district 95th percentile of daily maximum 2 m temperature (placeholder)',
    'Observation', 'OMOP SDOH', 'AHRQ Item', 'S', 'PLACEHOLDER_HOT_DAYS_P95', DATE '2026-01-01', DATE '2099-12-31', NULL)", hot))
dbExecute(con, sprintf("UPDATE external_exposure SET exposure_concept_id = %d WHERE exposure_source_value = 'hot_days_p95'", hot))
dbExecute(con, "UPDATE external_exposure SET exposure_concept_id = 2052499839 WHERE exposure_source_value = 'pm25_mean'")
dbExecute(con, "UPDATE concept SET concept_name = replace(concept_name, '(?g/M3)', '(µg/M3)')")

dbExecute(con, sprintf("
  INSERT INTO cdm_source (cdm_source_name, cdm_source_abbreviation, cdm_holder, source_description,
    source_documentation_reference, cdm_etl_reference, source_release_date, cdm_release_date, cdm_version,
    cdm_version_concept_id, vocabulary_version)
  VALUES ('Synthetic South India Exposure Dataset', 'SYNTH-INDIA', 'OHDSI GIS Working Group',
    'Synthetic dataset with 50,000 persons placed in 129 districts of Andhra Pradesh, Karnataka, Kerala, Puducherry, Tamil Nadu and Telangana (2018-2023). Real monthly district PM2.5 (ACAG V6.GL.03) and extreme-heat days (ERA5-Land) are linked to residence by the Gaia pipeline; five outcomes are drawn from a documented logistic risk model with known effects. Persons, residences and clinical events are entirely synthetic. Deterministic. Credits: PM2.5 from the Atmospheric Composition Analysis Group, Washington University in St. Louis (SatPM2.5 V6.GL.03, CC BY 4.0). Contains modified Copernicus Climate Change Service information 2026 (ERA5-Land); neither the European Commission nor ECMWF is responsible for any use made of it. District boundaries from geoBoundaries gbOpen, source Pathways Data Pvt. Ltd. / lgdirectory.gov.in, ODbL 1.0 (adapted: simplified). Population weights from WorldPop (University of Southampton). Not an official depiction of India borders.',
    'https://github.com/OHDSI/GIS', 'syntheticDataGIS/india/build_india_dataset.sh', DATE '2026-12-03', DATE '2026-12-03',
    '5.4', 756265, 'GIS v1.0 (placeholder concepts)')"))
cat("cdm_source written\n")
