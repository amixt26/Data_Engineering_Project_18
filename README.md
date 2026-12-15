# Data_Engineering_Project_18

Biodiversity and environmental data ingestion pipeline running on `de4-master` with `robots.txt`-verified structured/media (JSON, XML/sitemap, audio/media) fetching, append-only Hadoop HDFS raw snapshot archiving, SHA-256 payload deduplication, and MySQL (`project18_bio`) relational storage and analytics[cite: 1].

## Overview

This project collects biodiversity, bioacoustic, protected-area, sitemap route, and media metadata from public structured and media endpoints, stages immutable raw snapshots on HDFS, enforces idempotency via SHA-256 hashing and database constraints, and loads structured records into MySQL (`project18_bio`) for analytical querying and completeness auditing[cite: 1].

### Data Sources & Target Tables

| Source | Payload / Data Type | Target MySQL Table(s) (`project18_bio`) |
| --- | --- | --- |
| `commons.wikimedia.org` | Audio / media files & metadata | `media_assets` |
| `earthpane.com` | Sitemap / XML routes | `web_page_routes` |
| `app.birdweather.com` | Bioacoustic stations & detections (JSON) | `acoustic_stations`, `species_detections` |
| `www.protectedplanet.net` | Protected areas data | `protected_areas` |[cite: 1]

Ingestion runs also record execution and deduplication metadata (such as `crawl_runs` and SHA-256 payload hashes) so repeated runs skip duplicate payloads cleanly[cite: 1].

## Architecture & Pipeline Flow

1. **Compliance & Content Probing (`check_robots.py`, `lib/compliance.py`)**: Checks `robots.txt` rules and inspects response headers and content types before fetching targets.
2. **Fetching & Parsing (`lib/fetchers.py`, `04_pipeline.py`)**: Retrieves structured JSON, XML/sitemap, and audio/media responses politely with a custom user agent and timeout handling.
3. **Raw HDFS Archival (`lib/hdfs_client.py`, `cluster/`)**: Writes append-only partitioned snapshots to HDFS (`source=.../dt=.../snapshot=...`) backed by the Dockerized Hadoop cluster (`de4-master` NameNode/ResourceManager and DataNodes `de4-dn1`–`de4-dn4` with 3x replication).
4. **Deduplication & MySQL Upserts (`03_schema.sql`, `lib/db_client.py`)**: Computes SHA-256 hashes to avoid redundant processing and upserts normalized records into `project18_bio` using unique constraints and idempotent SQL statements.
5. **Analytics & Completeness Audits (`05_queries.sql`, `06_run_queries.sh`, `07_audit_completeness.sh`)**: Executes analytical SQL queries and audits row counts and completeness across tables.

## Repository Structure

```text
Data_Engineering_Project_18/
├── cluster/                  # Hadoop / cluster configuration files
├── config/                   # Pipeline & source configuration files
├── db_exports_csv/           # Exported CSV datasets / query outputs
├── lib/
│   ├── __init__.py
│   ├── compliance.py         # robots.txt & compliance helpers
│   ├── db_client.py          # MySQL connection, hashing & upsert helpers
│   ├── fetchers.py           # JSON / XML / media fetchers
│   └── hdfs_client.py        # HDFS snapshot upload & client helpers
├── .env.example              # Environment variable template
├── .gitignore                # Ignored artifacts, venvs, local data & *.bak* files
├── .query_metrics_snapshot.json
├── 01_requirements.txt       # Python package dependencies
├── 02_setup.sh               # Environment & setup script
├── 03_schema.sql             # MySQL schema for project18_bio
├── 04_pipeline.py            # Main end-to-end ingestion pipeline
├── 05_
