#!/usr/bin/env Rscript
# Builds a DuckDB OMOP CDM v5.4 (+ GIS extension tables) for the European NUTS example so that Achilles,
# DQD and exportToAres() can run on it.
#
# Inputs: the CDM extract written by syntheticDataGIS/ares/europe/generate_cohort.py (<out>/cdm/*.csv) and
# the tutorial vocabulary tables (syntheticDataGIS/data) with the standard metadata concepts.
#
# Regions outside the US have no FIPS column, so the NUTS 3 id (kept in location_source_value as
# 'NUTS3-<id>') is added as the non-standard location.nuts3_id column, and its NUTS 2 parent as nuts2_id; the
# geographic export reads them (see run_pipeline_europe.sh for the region options).
#
# Usage: Rscript build_cdm_europe.R <CDM extract dir> <tutorial data dir> <GIS ddl dir> <output .duckdb>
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
for (col in c("nuts3_id", "nuts2_id")) executeSql(con, sprintf("ALTER TABLE location ADD COLUMN %s VARCHAR(10)", col), progressBar = FALSE, reportOverallTime = FALSE)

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
dbExecute(con, "UPDATE location SET nuts3_id = replace(location_source_value, 'NUTS3-', '')")
dbExecute(con, "UPDATE location SET nuts2_id = substr(nuts3_id, 1, 4)")

# Placeholder concepts for the regional exposures (local stand-ins, not approved OMOP concepts; see vocabulary_gaps.csv).
ph <- list(c(2082599701, "Material and social deprivation rate, % of population (NUTS 2, annual; placeholder)", "PLACEHOLDER_DEPRIVATION"),
           c(2082599702, "Degree of urbanisation class of the NUTS 3 region, 1 city 2 town or suburb 3 rural (placeholder)", "PLACEHOLDER_DEGURBA"),
           c(2082599704, "Life expectancy at birth, both sexes, years (NUTS 2, annual; placeholder)", "PLACEHOLDER_LIFE_EXPECTANCY"),
           c(2082599705, "Physicians (medical doctors) per 100,000 inhabitants (NUTS 2, annual; placeholder)", "PLACEHOLDER_PHYSICIANS"),
           c(2082599703, "Industrial emission index, log10(1 + kg per year) of air releases per NUTS 3 region (placeholder)", "PLACEHOLDER_INDUSTRIAL"))
for (p in ph) dbExecute(con, sprintf("
  INSERT INTO concept VALUES (%s, '%s', 'Observation', 'OMOP SDOH', 'AHRQ Item', 'S', '%s', DATE '2026-01-01', DATE '2099-12-31', NULL)",
  p[1], p[2], p[3]))

dbExecute(con, sprintf("
  INSERT INTO cdm_source (cdm_source_name, cdm_source_abbreviation, cdm_holder, source_description,
    source_documentation_reference, cdm_etl_reference, source_release_date, cdm_release_date, cdm_version,
    cdm_version_concept_id, vocabulary_version)
  VALUES ('Synthetic European NUTS Exposure Dataset', 'SYNTH-EUROPE', 'OHDSI GIS Working Group',
    'Synthetic dataset with 30,000 persons placed in 198 NUTS 3 regions of the Netherlands, Spain (mainland and Balearics), Poland and Austria (2018-2023). Regional exposures are real: the Eurostat material and social deprivation rate (ilc_mdsd08, NUTS 2) and the degree of urbanisation class of the NUTS 3 region (GISCO NUTS 2021). Persons, residences and clinical events are entirely synthetic; outcomes are drawn from a documented logistic risk model with known effects. Deterministic. Boundaries: Eurostat GISCO NUTS 2021, (c) EuroGeographics, reproduced with acknowledgement of the source (simplified).',
    'https://github.com/OHDSI/GIS', 'syntheticDataGIS/ares/europe/generate_cohort.py', DATE '2026-12-16', DATE '2026-12-16',
    '5.4', 756265, 'GIS v1.0 (placeholder concepts)')"))
cat("cdm_source written\n")
