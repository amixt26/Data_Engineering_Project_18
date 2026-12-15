#!/usr/bin/env bash
set -euo pipefail

if [[ -f .env ]]; then
  set -a
  source .env
  set +a
fi

MYSQL_HOST="${MYSQL_HOST:-127.0.0.1}"
MYSQL_PORT="${MYSQL_PORT:-3306}"
MYSQL_USER="${MYSQL_USER:-root}"
MYSQL_DATABASE="${MYSQL_DATABASE:-project18_bio}"
export MYSQL_PWD="${MYSQL_PWD:-${MYSQL_ROOT_PASSWORD:-rootpassword}}"

mysql -h "$MYSQL_HOST" -P "$MYSQL_PORT" -u "$MYSQL_USER" "$MYSQL_DATABASE" --table << 'SQL'
-- 1. Item counts across all 5 domain tables
SELECT 'media_assets' AS tbl, COUNT(*) AS total_rows FROM media_assets
UNION ALL
SELECT 'web_page_routes', COUNT(*) FROM web_page_routes
UNION ALL
SELECT 'species_detections', COUNT(*) FROM species_detections
UNION ALL
SELECT 'protected_areas', COUNT(*) FROM protected_areas
UNION ALL
SELECT 'acoustic_stations', COUNT(*) FROM acoustic_stations;

-- 2. media_assets nulls & completeness %
SELECT
  COUNT(*) AS rows_cnt,
  SUM(asset_title IS NULL OR TRIM(asset_title) = '') AS null_title,
  ROUND(100.0 * SUM(asset_title IS NOT NULL AND TRIM(asset_title) <> '') / COUNT(*), 2) AS pct_title,
  SUM(mime_type IS NULL OR TRIM(mime_type) = '') AS null_mime,
  ROUND(100.0 * SUM(mime_type IS NOT NULL AND TRIM(mime_type) <> '') / COUNT(*), 2) AS pct_mime,
  SUM(hdfs_path IS NULL OR TRIM(hdfs_path) = '') AS null_hdfs,
  ROUND(100.0 * SUM(hdfs_path IS NOT NULL AND TRIM(hdfs_path) <> '') / COUNT(*), 2) AS pct_hdfs,
  SUM(scientific_name IS NULL OR TRIM(scientific_name) = '') AS null_sci_name,
  ROUND(100.0 * SUM(scientific_name IS NOT NULL AND TRIM(scientific_name) <> '') / COUNT(*), 2) AS pct_sci_name,
  SUM(latitude IS NULL OR longitude IS NULL) AS null_coords,
  ROUND(100.0 * SUM(latitude IS NOT NULL AND longitude IS NOT NULL) / COUNT(*), 2) AS pct_coords
FROM media_assets;

-- 3. web_page_routes nulls & completeness %
SELECT
  COUNT(*) AS rows_cnt,
  SUM(canonical_url IS NULL OR TRIM(canonical_url) = '') AS null_url,
  ROUND(100.0 * SUM(canonical_url IS NOT NULL AND TRIM(canonical_url) <> '') / COUNT(*), 2) AS pct_url,
  SUM(route_slug IS NULL OR TRIM(route_slug) = '') AS null_slug,
  ROUND(100.0 * SUM(route_slug IS NOT NULL AND TRIM(route_slug) <> '') / COUNT(*), 2) AS pct_slug,
  SUM(locale_code IS NULL OR TRIM(locale_code) = '') AS null_locale,
  ROUND(100.0 * SUM(locale_code IS NOT NULL AND TRIM(locale_code) <> '') / COUNT(*), 2) AS pct_locale
FROM web_page_routes;

-- 4. species_detections nulls & completeness %
SELECT
  COUNT(*) AS rows_cnt,
  SUM(scientific_name IS NULL OR TRIM(scientific_name) = '') AS null_sci_name,
  ROUND(100.0 * SUM(scientific_name IS NOT NULL AND TRIM(scientific_name) <> '') / COUNT(*), 2) AS pct_sci_name,
  SUM(common_name IS NULL OR TRIM(common_name) = '') AS null_common_name,
  ROUND(100.0 * SUM(common_name IS NOT NULL AND TRIM(common_name) <> '') / COUNT(*), 2) AS pct_common_name,
  SUM(confidence IS NULL OR score IS NULL OR detected_at IS NULL) AS null_metrics,
  ROUND(100.0 * SUM(confidence IS NOT NULL AND score IS NOT NULL AND detected_at IS NOT NULL) / COUNT(*), 2) AS pct_metrics
FROM species_detections;

-- 5. protected_areas nulls & completeness %
SELECT
  COUNT(*) AS rows_cnt,
  SUM(name_english IS NULL OR TRIM(name_english) = '') AS null_name,
  ROUND(100.0 * SUM(name_english IS NOT NULL AND TRIM(name_english) <> '') / COUNT(*), 2) AS pct_name,
  SUM(country_iso3 IS NULL OR TRIM(country_iso3) = '') AS null_iso3,
  ROUND(100.0 * SUM(country_iso3 IS NOT NULL AND TRIM(country_iso3) <> '') / COUNT(*), 2) AS pct_iso3,
  SUM(realm_name IS NULL OR TRIM(realm_name) = '') AS null_realm,
  ROUND(100.0 * SUM(realm_name IS NOT NULL AND TRIM(realm_name) <> '') / COUNT(*), 2) AS pct_realm,
  SUM(latitude IS NULL OR longitude IS NULL) AS null_coords,
  ROUND(100.0 * SUM(latitude IS NOT NULL AND longitude IS NOT NULL) / COUNT(*), 2) AS pct_coords
FROM protected_areas;

-- 6. acoustic_stations nulls & completeness %
SELECT
  COUNT(*) AS rows_cnt,
  SUM(station_name IS NULL OR TRIM(station_name) = '') AS null_name,
  ROUND(100.0 * SUM(station_name IS NOT NULL AND TRIM(station_name) <> '') / COUNT(*), 2) AS pct_name,
  SUM(station_type IS NULL OR TRIM(station_type) = '') AS null_type,
  ROUND(100.0 * SUM(station_type IS NOT NULL AND TRIM(station_type) <> '') / COUNT(*), 2) AS pct_type,
  SUM(country_name IS NULL OR TRIM(country_name) = '') AS null_country,
  ROUND(100.0 * SUM(country_name IS NOT NULL AND TRIM(country_name) <> '') / COUNT(*), 2) AS pct_country,
  SUM(latitude IS NULL OR longitude IS NULL) AS null_coords,
  ROUND(100.0 * SUM(latitude IS NOT NULL AND longitude IS NOT NULL) / COUNT(*), 2) AS pct_coords
FROM acoustic_stations;

-- 7. crawl_runs audit completeness
SELECT
  COUNT(*) AS total_runs,
  SUM(status IS NULL OR TRIM(status) = '') AS missing_status,
  SUM(payload_sha256 IS NULL OR TRIM(payload_sha256) = '') AS missing_sha256,
  SUM(hdfs_path IS NULL OR TRIM(hdfs_path) = '') AS missing_hdfs_path
FROM crawl_runs;
SQL
