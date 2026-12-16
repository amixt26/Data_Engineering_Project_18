# Data_Engineering_Project_18

Biodiversity and environmental data ingestion pipeline running on `de4-master` with `robots.txt`-verified structured/media (JSON, XML/sitemap, audio/media) fetching, append-only Hadoop HDFS raw snapshot archiving, SHA-256 payload deduplication, and MySQL (`project18_bio`) relational storage and analytics.

## Overview

This project collects biodiversity, bioacoustic, protected-area, sitemap route, and media metadata from public structured and media endpoints, stages immutable raw snapshots on HDFS, enforces idempotency via SHA-256 hashing and database constraints, and loads structured records into MySQL (`project18_bio`) for analytical querying and completeness auditing.

## Cluster Architecture & Pipeline Flow

- **Cluster Topology (`hosts.example`):** Multi-node Dockerized Apache Hadoop cluster connected over Tailscale (`de4-master` hosting NameNode, YARN ResourceManager, and MySQL `project18_bio`; worker nodes `de4-dn1` through `de4-dn4` running DataNodes and NodeManagers with `3x` HDFS block replication).
- **Pipeline Flow:**
  1. **Compliance & Content Probing (`check_robots.py`, `lib/compliance.py`):** Checks `robots.txt` rules and inspects response headers and content types before fetching targets.
  2. **Fetching & Parsing (`lib/fetchers.py`, `04_pipeline.py`):** Retrieves structured JSON, XML/sitemap, and audio/media responses politely with a custom user agent and timeout handling.
  3. **Raw HDFS Archival (`lib/hdfs_client.py`, `cluster/`):** Writes append-only partitioned snapshots to HDFS (`source=.../dt=.../snapshot=...`) backed by the Dockerized Hadoop cluster (`de4-master` NameNode/ResourceManager and DataNodes `de4-dn1`–`de4-dn4` with `3x` replication).
  4. **Deduplication & MySQL Upserts (`03_schema.sql`, `lib/db_client.py`):** Computes SHA-256 hashes to avoid redundant processing and upserts normalized records into `project18_bio` using unique constraints and idempotent SQL statements.
  5. **Analytics & Completeness Audits (`05_queries.sql`, `06_run_queries.sh`, `07_audit_completeness.sh`):** Executes 20 analytical SQL queries and audits row counts and completeness across tables.

## Data Sources & Target Tables

| Source | Payload / Data Type | Target MySQL Table(s) (`project18_bio`) |
| :--- | :--- | :--- |
| `commons.wikimedia.org` | Audio / media files & metadata | `media_assets` |
| `earthpane.com` | Sitemap / XML routes | `web_page_routes` |
| `app.birdweather.com` | Bioacoustic stations & detections (JSON) | `acoustic_stations`, `species_detections` |
| `www.protectedplanet.net` | Protected areas data | `protected_areas` |

Ingestion runs also record execution and deduplication metadata (such as `crawl_runs` and SHA-256 payload hashes) so repeated runs skip duplicate payloads cleanly.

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
├── check_robots.py           # Standalone robots.txt & endpoint compliance checker
├── hosts.example             # Cluster node IP-to-hostname mapping template
├── 01_requirements.txt       # Python package dependencies
├── 02_setup.sh               # Environment & setup script
├── 03_schema.sql             # MySQL schema for project18_bio
├── 04_pipeline.py            # Main end-to-end ingestion pipeline
<<<<<<< HEAD
├── 05_queries.sql            # Analytical SQL queries
├── 06_run_queries.sh         # Query execution script
├── 07_audit_completeness.sh  # Row-count & completeness audit script
└── README.md

## Setup & Execution

```bash
# 1. Navigate to the project repository
cd ~/Data_Engineering_Project_18

# 2. Configure cluster host mappings (update IPs as needed)
sudo cp hosts.example /etc/hosts

# 3. Configure environment variables and virtual environment
cp .env.example .env
python3 -m venv .venv
source .venv/bin/activate
pip install -r 01_requirements.txt

# 4. Bootstrap environment, initialize MySQL schema, and verify compliance
bash 02_setup.sh
mysql -u root -p < 03_schema.sql
python check_robots.py

# 5. Run the ingestion pipeline, analytical queries, and completeness audit
python 04_pipeline.py
bash 06_run_queries.sh
bash 07_audit_completeness.sh
=======
├── 05_

## Execution & Verification

- **Pipeline Ingestion & Deduplication:** Running `python 04_pipeline.py` checks `robots.txt`, writes date-partitioned raw snapshots (`source=.../dt=.../snapshot=...`) to HDFS, computes SHA-256 payload hashes, and upserts records into MySQL (`project18_bio`) across `media_assets`, `web_page_routes`, `acoustic_stations`, `species_detections`, and `protected_areas` while skipping duplicate payloads on repeat runs.
- **HDFS Fault Tolerance:** Stopping a DataNode container (such as `de4-dn1`) during active writes confirms automatic `3x` block replication recovery across the remaining DataNodes (`de4-dn2`–`de4-dn4`).
- **Analytics & Completeness:** Running `bash 06_run_queries.sh` executes the analytical SQL suite from `05_queries.sql` (exporting results to `db_exports_csv/`), and `bash 07_audit_completeness.sh` verifies row counts and field completeness across tables.
>>>>>>> 437415a (Update setup files and add query output check)
