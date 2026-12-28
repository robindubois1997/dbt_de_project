# London Bicycles — dbt Core Portfolio Project

## Architecture & Lineage
- **Sources:** `bigquery-public-data.london_bicycles` (`cycle_hire`, `cycle_stations`, EU)
- **Staging (`models/staging/`, views):** `stg_london_bicycles__cycle_hire`, `stg_london_bicycles__cycle_stations`
- **Marts (`models/marts/`, tables):** `fct_cycle_trips` (left-joined with station names)
- **Tests (`tests/` & `schema.yml`):** `assert_positive_duration.sql`, `unique`, `not_null`, and `relationships` (dbt 1.11 `arguments:` syntax)

## Grain & Nullability Contracts
- **Grain:** One row per bicycle hire (all-hires grain, including open/unfinished hires).
- **Keys & required fields:** `rental_id` (`unique`, `not_null`), `start_date` (`not_null`).
- **Nullable fields:** `end_date` and `duration_seconds` may be `NULL` for unfinished/open hires; `assert_positive_duration.sql` guards against negative durations (`duration_seconds < 0`).

## Environment & Sandbox Trade-offs (Exam Notes)
- **60-day expiration limit:** BigQuery Sandbox enforces a 60-day default dataset/partition expiration without billing and blocks `bq update` overrides. Historical `london_bicycles` trips (2015–2023) fall outside that window, so `dev` gates `partition_by` off while `prod`/CI retains daily partitioning on `start_date`.
- **Known non-blocking warning:** `models.de_practice_lab.intermediate` remains in `dbt_project.yml` as a placeholder for future intermediate models.

## CI / CD (`.github/workflows/dbt-ci.yml`)
- Runs `dbt parse --show-all-deprecations --no-partial-parse`
- Compiles `fct_cycle_trips` with `--target prod` and asserts `partition by` is rendered in `target/compiled/de_practice_lab/models/marts/fct_cycle_trips.sql`
- Runs `sqlfluff lint models tests --dialect bigquery` using `.github/ci/profiles.yml` and `.sqlfluff`