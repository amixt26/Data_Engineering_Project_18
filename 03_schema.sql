CREATE DATABASE IF NOT EXISTS hadoop_project
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE hadoop_project;

CREATE TABLE IF NOT EXISTS sources (
    source_id INT AUTO_INCREMENT PRIMARY KEY,
    source_key VARCHAR(100) NOT NULL UNIQUE,
    name VARCHAR(255) NOT NULL,
    base_url VARCHAR(500) NOT NULL,
    website_type VARCHAR(100) NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS crawl_runs (
    run_id INT AUTO_INCREMENT PRIMARY KEY,
    source_id INT NOT NULL,
    started_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    finished_at TIMESTAMP NULL,
    records_collected INT NOT NULL DEFAULT 0,
    media_collected INT NOT NULL DEFAULT 0,
    status VARCHAR(32) NOT NULL DEFAULT 'RUNNING',
    error_message TEXT,
    CONSTRAINT fk_runs_source FOREIGN KEY (source_id) REFERENCES sources(source_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS items (
    item_id INT AUTO_INCREMENT PRIMARY KEY,
    source_id INT NOT NULL,
    external_id VARCHAR(255) NOT NULL,
    content_hash CHAR(64) NOT NULL,
    title VARCHAR(500) NOT NULL,
    category VARCHAR(150) NOT NULL DEFAULT 'uncategorized',
    numeric_metric DECIMAL(12, 2) NULL,
    source_url VARCHAR(500) NOT NULL,
    crawled_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uq_source_external (source_id, external_id),
    UNIQUE KEY uq_source_hash (source_id, content_hash),
    CONSTRAINT fk_items_source FOREIGN KEY (source_id) REFERENCES sources(source_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS media_assets (
    media_id INT AUTO_INCREMENT PRIMARY KEY,
    item_id INT NOT NULL,
    media_type VARCHAR(32) NOT NULL,
    media_url VARCHAR(500) NOT NULL,
    hdfs_path VARCHAR(500) NOT NULL UNIQUE,
    mime_type VARCHAR(120) NULL,
    file_size_bytes BIGINT NOT NULL DEFAULT 0,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uq_item_media_url (item_id, media_url),
    CONSTRAINT fk_media_item FOREIGN KEY (item_id) REFERENCES items(item_id) ON DELETE CASCADE,
    CONSTRAINT chk_media_type CHECK (media_type IN ('image', 'audio', 'video')),
    CONSTRAINT chk_file_size CHECK (file_size_bytes >= 0)
);

CREATE TABLE IF NOT EXISTS item_attributes (
    attribute_id INT AUTO_INCREMENT PRIMARY KEY,
    item_id INT NOT NULL,
    attr_key VARCHAR(120) NOT NULL,
    attr_value VARCHAR(500) NOT NULL,
    UNIQUE KEY uq_item_attr (item_id, attr_key, attr_value),
    CONSTRAINT fk_attr_item FOREIGN KEY (item_id) REFERENCES items(item_id) ON DELETE CASCADE
);

