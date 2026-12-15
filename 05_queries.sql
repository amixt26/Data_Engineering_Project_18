-- ============================================================================
-- Project 18: Problem-Driven Ecological & Pipeline SQL Queries (P1-P14)
-- Database: project18_bio
-- ============================================================================

-- P1. Which species are most active and clear our >= 0.80 confidence alert bar?
SELECT
    scientific_name,
    MAX(common_name) AS common_name,
    COUNT(*) AS total_detections,
    SUM(CASE WHEN confidence >= 0.80 THEN 1 ELSE 0 END) AS high_conf_alerts,
    ROUND(100.0 * SUM(CASE WHEN confidence >= 0.80 THEN 1 ELSE 0 END) / NULLIF(COUNT(*), 0), 1) AS pct_high_conf,
    ROUND(AVG(confidence), 4) AS avg_confidence
FROM species_detections
WHERE scientific_name IS NOT NULL
  AND TRIM(scientific_name) <> ''
  AND LOWER(TRIM(scientific_name)) <> 'species'
  AND confidence IS NOT NULL
GROUP BY scientific_name
ORDER BY high_conf_alerts DESC, avg_confidence DESC, scientific_name ASC;

-- P2. What is the active observation window and recency for each detected species?
SELECT
    scientific_name,
    MAX(common_name) AS common_name,
    COUNT(*) AS observations,
    MIN(detected_at) AS first_seen_at,
    MAX(detected_at) AS latest_seen_at,
    ROUND(100.0 * SUM(CASE WHEN detected_at IS NOT NULL THEN 1 ELSE 0 END) / NULLIF(COUNT(*), 0), 1) AS pct_timed
FROM species_detections
WHERE scientific_name IS NOT NULL
  AND TRIM(scientific_name) <> ''
  AND LOWER(TRIM(scientific_name)) <> 'species'
  AND confidence IS NOT NULL
GROUP BY scientific_name
ORDER BY latest_seen_at DESC, scientific_name ASC;

-- P3. Which stations drive detections vs. sitting silent with zero recorded events?
SELECT
    s.station_id,
    COALESCE(s.station_name, 'unassigned') AS station_name,
    s.station_type,
    COALESCE(s.country_name, 'unknown') AS country_name,
    COUNT(d.detection_id) AS detection_count,
    ROUND(100.0 * COUNT(d.detection_id) / NULLIF((SELECT COUNT(*) FROM species_detections), 0), 1) AS pct_share,
    COUNT(DISTINCT d.scientific_name) AS distinct_species,
    ROUND(AVG(d.confidence), 4) AS avg_confidence
FROM acoustic_stations s
LEFT JOIN species_detections d ON s.station_id = d.station_id
GROUP BY s.station_id, s.station_name, s.station_type, s.country_name
ORDER BY detection_count DESC, s.station_id ASC;

-- P4. Where do acoustic stations have geographic blind spots (missing coords/country/continent)?
SELECT
    COALESCE(station_type, 'unspecified') AS station_type,
    COUNT(*) AS total_stations,
    ROUND(100.0 * SUM(CASE WHEN latitude IS NOT NULL AND longitude IS NOT NULL THEN 1 ELSE 0 END) / NULLIF(COUNT(*), 0), 1) AS pct_mapped,
    ROUND(100.0 * SUM(CASE WHEN country_name IS NOT NULL AND country_name <> '' THEN 1 ELSE 0 END) / NULLIF(COUNT(*), 0), 1) AS pct_country,
    ROUND(100.0 * SUM(CASE WHEN continent_name IS NOT NULL AND continent_name <> '' THEN 1 ELSE 0 END) / NULLIF(COUNT(*), 0), 1) AS pct_continent
FROM acoustic_stations
GROUP BY COALESCE(station_type, 'unspecified')
ORDER BY total_stations DESC, station_type ASC;

-- P5. How are protected areas split across marine vs. terrestrial site types?
SELECT
    site_type,
    COUNT(*) AS total_sites,
    ROUND(100.0 * COUNT(*) / NULLIF((SELECT COUNT(*) FROM protected_areas), 0), 1) AS pct_portfolio,
    COUNT(DISTINCT country_iso3) AS countries_covered
FROM protected_areas
GROUP BY site_type
ORDER BY total_sites DESC, site_type ASC;

-- P6. Which countries and biogeographic realms hold the largest protected-area footprint?
SELECT
    COALESCE(country_iso3, 'UNSPECIFIED') AS country_iso3,
    COALESCE(realm_name, 'UNSPECIFIED') AS realm_name,
    site_type,
    COUNT(*) AS protected_sites
FROM protected_areas
GROUP BY COALESCE(country_iso3, 'UNSPECIFIED'), COALESCE(realm_name, 'UNSPECIFIED'), site_type
ORDER BY protected_sites DESC, country_iso3 ASC
LIMIT 25;

-- P7. Which protected areas are ready for GIS field maps vs. missing coordinates or names?
SELECT
    site_type,
    COUNT(*) AS total_sites,
    SUM(CASE WHEN latitude IS NOT NULL AND longitude IS NOT NULL AND name_english IS NOT NULL AND TRIM(name_english) <> '' THEN 1 ELSE 0 END) AS map_ready_sites,
    ROUND(100.0 * SUM(CASE WHEN latitude IS NOT NULL AND longitude IS NOT NULL AND name_english IS NOT NULL AND TRIM(name_english) <> '' THEN 1 ELSE 0 END) / NULLIF(COUNT(*), 0), 1) AS pct_map_ready
FROM protected_areas
GROUP BY site_type
ORDER BY site_type ASC;

-- P8. How much biodiversity media is cleared with license metadata for public use?
SELECT
    media_kind,
    COUNT(*) AS total_assets,
    SUM(CASE WHEN license_name IS NOT NULL AND TRIM(license_name) <> '' THEN 1 ELSE 0 END) AS licensed_assets,
    ROUND(100.0 * SUM(CASE WHEN license_name IS NOT NULL AND TRIM(license_name) <> '' THEN 1 ELSE 0 END) / NULLIF(COUNT(*), 0), 1) AS pct_licensed
FROM media_assets
GROUP BY media_kind
ORDER BY total_assets DESC, media_kind ASC;

-- P9. How much species-tagged media inventory is ready for ML & field guides?
SELECT
    media_kind,
    COUNT(*) AS total_assets,
    SUM(CASE WHEN scientific_name IS NOT NULL AND TRIM(scientific_name) <> '' THEN 1 ELSE 0 END) AS species_tagged_assets,
    ROUND(100.0 * SUM(CASE WHEN scientific_name IS NOT NULL AND TRIM(scientific_name) <> '' THEN 1 ELSE 0 END) / NULLIF(COUNT(*), 0), 1) AS pct_species_tagged
FROM media_assets
GROUP BY media_kind
ORDER BY total_assets DESC, media_kind ASC;

-- P10. What is the storage footprint (total & average KB) by media format for capacity planning?
SELECT
    media_kind,
    COUNT(*) AS asset_count,
    COALESCE(SUM(file_size_bytes), 0) AS total_bytes,
    ROUND(COALESCE(AVG(file_size_bytes), 0) / 1024, 1) AS avg_size_kb,
    ROUND(100.0 * SUM(CASE WHEN file_size_bytes IS NOT NULL AND file_size_bytes > 0 THEN 1 ELSE 0 END) / NULLIF(COUNT(*), 0), 1) AS pct_sized
FROM media_assets
GROUP BY media_kind
ORDER BY total_bytes DESC, media_kind ASC;

-- P11. Which web portal routes and locales carry interactive media & telemetry?
SELECT
    source_domain,
    locale_code,
    COUNT(*) AS route_count,
    SUM(CASE WHEN (img_count + audio_count + video_count + xhr_event_count) > 0 THEN 1 ELSE 0 END) AS active_telemetry_routes,
    SUM(img_count) AS total_images,
    SUM(xhr_event_count) AS total_xhr_events
FROM web_page_routes
GROUP BY source_domain, locale_code
ORDER BY route_count DESC, source_domain ASC;

-- P12. How well does SHA-256 deduplication block redundant database loads on re-crawls?
SELECT
    source_domain,
    COUNT(*) AS total_runs,
    SUM(CASE WHEN status = 'loaded_mysql' THEN 1 ELSE 0 END) AS loaded_runs,
    SUM(CASE WHEN status = 'skipped_duplicate' THEN 1 ELSE 0 END) AS skipped_duplicates,
    ROUND(100.0 * SUM(CASE WHEN status = 'skipped_duplicate' THEN 1 ELSE 0 END) / NULLIF(COUNT(*), 0), 1) AS pct_dedup_saved,
    COALESCE(SUM(records_collected), 0) AS total_records_collected
FROM crawl_runs
GROUP BY source_domain
ORDER BY total_runs DESC, source_domain ASC;

-- P13. Do runs maintain full 3x-replicated HDFS snapshot/manifest paths & robots.txt compliance?
SELECT
    source_domain,
    status,
    COUNT(*) AS run_count,
    ROUND(100.0 * SUM(CASE WHEN hdfs_path IS NOT NULL AND hdfs_path <> '' AND manifest_hdfs_path IS NOT NULL AND manifest_hdfs_path <> '' THEN 1 ELSE 0 END) / NULLIF(COUNT(*), 0), 1) AS pct_hdfs_lineage,
    ROUND(100.0 * SUM(CASE WHEN robots_allowed = 1 THEN 1 ELSE 0 END) / NULLIF(COUNT(*), 0), 1) AS pct_robots_ok
FROM crawl_runs
GROUP BY source_domain, status
ORDER BY source_domain ASC, status ASC;

-- P14. Does the warehouse pass core data-quality & lineage SLAs before reporting?
SELECT
    'species_detections_valid_rate' AS sla_metric,
    ROUND(100.0 * SUM(CASE WHEN scientific_name IS NOT NULL AND TRIM(scientific_name) <> '' AND LOWER(TRIM(scientific_name)) <> 'species' AND confidence IS NOT NULL THEN 1 ELSE 0 END) / NULLIF(COUNT(*), 0), 1) AS actual_pct,
    95.0 AS target_pct,
    CASE WHEN 100.0 * SUM(CASE WHEN scientific_name IS NOT NULL AND TRIM(scientific_name) <> '' AND LOWER(TRIM(scientific_name)) <> 'species' AND confidence IS NOT NULL THEN 1 ELSE 0 END) / NULLIF(COUNT(*), 0) >= 95.0 THEN 'PASS' ELSE 'ACTION_NEEDED' END AS sla_status
FROM species_detections
UNION ALL
SELECT
    'protected_areas_mappable_rate',
    ROUND(100.0 * SUM(CASE WHEN latitude IS NOT NULL AND longitude IS NOT NULL THEN 1 ELSE 0 END) / NULLIF(COUNT(*), 0), 1),
    90.0,
    CASE WHEN 100.0 * SUM(CASE WHEN latitude IS NOT NULL AND longitude IS NOT NULL THEN 1 ELSE 0 END) / NULLIF(COUNT(*), 0) >= 90.0 THEN 'PASS' ELSE 'ACTION_NEEDED' END
FROM protected_areas
UNION ALL
SELECT
    'crawl_runs_hdfs_lineage_rate',
    ROUND(100.0 * SUM(CASE WHEN hdfs_path IS NOT NULL AND manifest_hdfs_path IS NOT NULL AND robots_allowed = 1 THEN 1 ELSE 0 END) / NULLIF(COUNT(*), 0), 1),
    100.0,
    CASE WHEN 100.0 * SUM(CASE WHEN hdfs_path IS NOT NULL AND manifest_hdfs_path IS NOT NULL AND robots_allowed = 1 THEN 1 ELSE 0 END) / NULLIF(COUNT(*), 0) >= 100.0 THEN 'PASS' ELSE 'ACTION_NEEDED' END
FROM crawl_runs;
