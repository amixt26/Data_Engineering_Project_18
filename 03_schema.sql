CREATE TABLE IF NOT EXISTS crawl_runs (
    run_id BIGINT AUTO_INCREMENT PRIMARY KEY,
    source_domain VARCHAR(128) NOT NULL,
    target_url TEXT NOT NULL,
    snapshot_id VARCHAR(64) NOT NULL,
    payload_sha256 CHAR(64) NOT NULL,
    robots_allowed TINYINT(1) NOT NULL DEFAULT 1,
    http_status INT NULL,
    records_collected INT NOT NULL DEFAULT 0,
    hdfs_path VARCHAR(512) NULL,
    manifest_hdfs_path VARCHAR(512) NULL,
    status VARCHAR(32) NOT NULL DEFAULT 'started',
    error_message TEXT NULL,
    started_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    completed_at TIMESTAMP NULL,
    KEY idx_source_sha_status (source_domain, payload_sha256, status),
    KEY idx_snapshot_id (snapshot_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS web_page_routes (
    route_id BIGINT AUTO_INCREMENT PRIMARY KEY,
    source_domain VARCHAR(128) NOT NULL,
    canonical_url VARCHAR(512) NOT NULL,
    route_slug VARCHAR(255) NOT NULL,
    locale_code VARCHAR(16) NOT NULL DEFAULT 'root',
    img_count INT NOT NULL DEFAULT 0,
    audio_count INT NOT NULL DEFAULT 0,
    video_count INT NOT NULL DEFAULT 0,
    xhr_event_count INT NOT NULL DEFAULT 0,
    snapshot_id VARCHAR(64) NOT NULL,
    run_id BIGINT NOT NULL,
    first_seen_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_seen_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uq_source_canonical (source_domain, canonical_url),
    KEY idx_run_id (run_id),
    CONSTRAINT fk_routes_run FOREIGN KEY (run_id) REFERENCES crawl_runs(run_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS media_assets (
    record_origin VARCHAR(32) NOT NULL DEFAULT 'web_crawl',
    dq_status VARCHAR(24) NOT NULL DEFAULT 'valid',
    asset_id BIGINT AUTO_INCREMENT PRIMARY KEY,
    source_domain VARCHAR(128) NOT NULL,
    asset_key VARCHAR(128) NOT NULL,
    asset_title VARCHAR(512) NOT NULL,
    scientific_name VARCHAR(255) NULL,
    media_kind VARCHAR(32) NOT NULL DEFAULT 'other',
    mime_type VARCHAR(128) NULL,
    license_name VARCHAR(128) NULL,
    file_size_bytes BIGINT NULL,
    latitude DECIMAL(10, 6) NULL,
    longitude DECIMAL(10, 6) NULL,
    asset_url TEXT NOT NULL,
    hdfs_path VARCHAR(512) NULL,
    snapshot_id VARCHAR(64) NOT NULL,
    run_id BIGINT NOT NULL,
    first_seen_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_seen_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uq_source_asset (source_domain, asset_key),
    KEY idx_media_kind (media_kind),
    KEY idx_run_id (run_id),
    CONSTRAINT fk_media_run FOREIGN KEY (run_id) REFERENCES crawl_runs(run_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS acoustic_stations (
    record_origin VARCHAR(32) NOT NULL DEFAULT 'web_crawl',
    dq_status VARCHAR(24) NOT NULL DEFAULT 'valid',
    station_id VARCHAR(64) PRIMARY KEY,
    station_name VARCHAR(255) NULL,
    station_type VARCHAR(64) NULL,
    country_name VARCHAR(128) NULL,
    continent_name VARCHAR(64) NULL,
    latitude DECIMAL(10, 6) NULL,
    longitude DECIMAL(10, 6) NULL,
    snapshot_id VARCHAR(64) NOT NULL,
    run_id BIGINT NOT NULL,
    first_seen_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_seen_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    KEY idx_country (country_name),
    KEY idx_run_id (run_id),
    CONSTRAINT fk_stations_run FOREIGN KEY (run_id) REFERENCES crawl_runs(run_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS species_detections (
    record_origin VARCHAR(32) NOT NULL DEFAULT 'web_crawl',
    dq_status VARCHAR(24) NOT NULL DEFAULT 'valid',
    detection_id VARCHAR(128) PRIMARY KEY,
    station_id VARCHAR(64) NOT NULL,
    scientific_name VARCHAR(255) NOT NULL,
    common_name VARCHAR(255) NULL,
    confidence DECIMAL(6, 4) NULL,
    score DECIMAL(10, 4) NULL,
    detected_at DATETIME NULL,
    snapshot_id VARCHAR(64) NOT NULL,
    run_id BIGINT NOT NULL,
    first_seen_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_seen_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    KEY idx_station_id (station_id),
    KEY idx_scientific_name (scientific_name),
    KEY idx_detected_at (detected_at),
    KEY idx_run_id (run_id),
    CONSTRAINT fk_detections_run FOREIGN KEY (run_id) REFERENCES crawl_runs(run_id),
    CONSTRAINT fk_detections_station FOREIGN KEY (station_id) REFERENCES acoustic_stations(station_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS protected_areas (
    record_origin VARCHAR(32) NOT NULL DEFAULT 'web_crawl',
    dq_status VARCHAR(24) NOT NULL DEFAULT 'valid',
    site_id BIGINT NOT NULL,
    site_type VARCHAR(32) NOT NULL DEFAULT 'pa',
    name_english VARCHAR(512) NULL,
    country_iso3 CHAR(3) NULL,
    realm_name VARCHAR(128) NULL,
    latitude DECIMAL(10, 6) NULL,
    longitude DECIMAL(10, 6) NULL,
    snapshot_id VARCHAR(64) NOT NULL,
    run_id BIGINT NOT NULL,
    first_seen_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_seen_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (site_id, site_type),
    KEY idx_country_iso3 (country_iso3),
    KEY idx_run_id (run_id),
    CONSTRAINT fk_pa_run FOREIGN KEY (run_id) REFERENCES crawl_runs(run_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS source_catalog (
    source_domain VARCHAR(128) PRIMARY KEY,
    primary_table VARCHAR(64) NOT NULL,
    ingestion_mode VARCHAR(32) NOT NULL DEFAULT 'default',
    data_quality_tier VARCHAR(32) NOT NULL DEFAULT 'needs_review',
    notes VARCHAR(512) NULL,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
);

-- ============================================================================
-- Amendment 1: Raw vs. Enriched / Synthetic Provenance Columns (Idempotent)
-- ============================================================================
DROP PROCEDURE IF EXISTS add_provenance_columns;
DELIMITER //
CREATE PROCEDURE add_provenance_columns()
BEGIN
    DECLARE done INT DEFAULT 0;
    DECLARE tbl_name VARCHAR(64);
    DECLARE cur CURSOR FOR
        SELECT t.table_name
        FROM information_schema.tables t
        WHERE t.table_schema = DATABASE()
          AND t.table_name IN (
              'media_assets',
              'web_page_routes',
              'acoustic_stations',
              'species_detections',
              'protected_areas'
          );
    DECLARE CONTINUE HANDLER FOR NOT FOUND SET done = 1;

    OPEN cur;
    read_loop: LOOP
        FETCH cur INTO tbl_name;
        IF done THEN
            LEAVE read_loop;
        END IF;

        IF NOT EXISTS (
            SELECT 1 FROM information_schema.columns
            WHERE table_schema = DATABASE()
              AND table_name = tbl_name
              AND column_name = 'record_origin'
        ) THEN
            SET @sql_origin = CONCAT(
                'ALTER TABLE `', tbl_name,
                '` ADD COLUMN `record_origin` VARCHAR(64) NOT NULL DEFAULT ''web_crawl'''
            );
            PREPARE stmt_origin FROM @sql_origin;
            EXECUTE stmt_origin;
            DEALLOCATE PREPARE stmt_origin;
        END IF;

        IF NOT EXISTS (
            SELECT 1 FROM information_schema.columns
            WHERE table_schema = DATABASE()
              AND table_name = tbl_name
              AND column_name = 'is_synthetic'
        ) THEN
            SET @sql_synth = CONCAT(
                'ALTER TABLE `', tbl_name,
                '` ADD COLUMN `is_synthetic` TINYINT(1) NOT NULL DEFAULT 0'
            );
            PREPARE stmt_synth FROM @sql_synth;
            EXECUTE stmt_synth;
            DEALLOCATE PREPARE stmt_synth;
        END IF;
    END LOOP;
    CLOSE cur;
END //
DELIMITER ;

CALL add_provenance_columns();
DROP PROCEDURE IF EXISTS add_provenance_columns;

-- ============================================================================
-- Amendment 1: Raw vs. Enriched / Synthetic Provenance Columns (Idempotent)
-- ============================================================================
DROP PROCEDURE IF EXISTS add_provenance_columns;
DELIMITER //
CREATE PROCEDURE add_provenance_columns()
BEGIN
    DECLARE done INT DEFAULT 0;
    DECLARE tbl_name VARCHAR(64);
    DECLARE cur CURSOR FOR
        SELECT t.table_name
        FROM information_schema.tables t
        WHERE t.table_schema = DATABASE()
          AND t.table_name IN (
              'media_assets',
              'web_page_routes',
              'acoustic_stations',
              'species_detections',
              'protected_areas'
          );
    DECLARE CONTINUE HANDLER FOR NOT FOUND SET done = 1;

    OPEN cur;
    read_loop: LOOP
        FETCH cur INTO tbl_name;
        IF done THEN
            LEAVE read_loop;
        END IF;

        IF NOT EXISTS (
            SELECT 1 FROM information_schema.columns
            WHERE table_schema = DATABASE()
              AND table_name = tbl_name
              AND column_name = 'record_origin'
        ) THEN
            SET @sql_origin = CONCAT(
                'ALTER TABLE `', tbl_name,
                '` ADD COLUMN `record_origin` VARCHAR(64) NOT NULL DEFAULT ''web_crawl'''
            );
            PREPARE stmt_origin FROM @sql_origin;
            EXECUTE stmt_origin;
            DEALLOCATE PREPARE stmt_origin;
        END IF;

        IF NOT EXISTS (
            SELECT 1 FROM information_schema.columns
            WHERE table_schema = DATABASE()
              AND table_name = tbl_name
              AND column_name = 'is_synthetic'
        ) THEN
            SET @sql_synth = CONCAT(
                'ALTER TABLE `', tbl_name,
                '` ADD COLUMN `is_synthetic` TINYINT(1) NOT NULL DEFAULT 0'
            );
            PREPARE stmt_synth FROM @sql_synth;
            EXECUTE stmt_synth;
            DEALLOCATE PREPARE stmt_synth;
        END IF;
    END LOOP;
    CLOSE cur;
END //
DELIMITER ;

CALL add_provenance_columns();
DROP PROCEDURE IF EXISTS add_provenance_columns;
