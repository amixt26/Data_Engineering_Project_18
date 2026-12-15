# Data_Engineering_Project_18

Biodiversity and environmental data ingestion pipeline running on `de4-master` with `robots.txt`-verified web/XML/HTML fetching, append-only Hadoop HDFS raw snapshot archiving, SHA-256 payload deduplication, and MySQL (`project18_bio`) relational storage and analytics[cite: 1].

## Overview

This project collects biodiversity, bioacoustic, protected-area, web route, and media metadata from public non-API web sources, stages immutable raw snapshots on HDFS, enforces idempotency via SHA-256 hashing and database constraints, and loads structured records into MySQL (`project18_bio`) for analytical querying and completeness auditing[cite: 1].

### Data Sources & Target Tables

| Source | Content Type | Target MySQL Table(s) (`project18_bio`) |
| --- | --- | --- |
| `commons.wikimedia.org` | Audio / media files & metadata | `media_assets` |
| `earthpane.com` | Sitemap & web routes | `web_page_routes` |
| `app.birdweather.com` | Bioacoustic stations & detections | `acoustic_stations`, `species_detections` |
| `www.protectedplanet.net` | Protected areas data | `protected_areas` |

*Pipeline ingestion runs also track execution and deduplication metadata (such as `crawl_runs` and SHA-256 payload hashes) so repeated runs skip duplicate payloads cleanly[cite: 1].*

## Architecture & Pipeline Flow

1. **Compliance & Content Probing (`check_robots.py`, `lib/compliance.py`)**: Checks `robots.txt` rules and inspects HTTP headers/content types before fetching targets.
2. **Fetching & Parsing (`lib/fetchers.py`, `04_pipeline.py`)**: Retrieves web, XML/sitemap, HTML, and media/JSON responses politely with a custom user agent and timeout handling.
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
│   ├── fetchers.py           # HTTP / XML / HTML / media fetchers
│   └── hdfs_client.py        # HDFS snapshot upload & client helpers
├── .env.example              # Environment variable template
├── .gitignore                # Ignored artifacts, venvs, local data & *.bak* files
├── .query_metrics_snapshot.json
├── 01_requirements.txt       # Python package dependencies
├── 02_setup.sh               # Environment & setup script
├── 03_schema.sql             # MySQL schema for project18_bio
├── 04_pipeline.py            # Main end-to-end ingestion pipeline
├── 05_queries.sql            # Analytical SQL queries
├── 06_run_queries.sh         # Runner for 05_queries.sql against project18_bio
├── 07_audit_completeness.sh  # Data completeness & audit check script
├── check_robots.py           # Standalone robots.txt & content-type checker
├── make_readme.py            # README generator script (if used)
├── presentation.html         # Project presentation / summary deck
└── README.md
```
[cite: 1]

## Setup & Execution

Run scripts sequentially from the repository root (`~/Data_Engineering_Project_18`) inside your virtual environment (`.venv`):

### 1. Environment & Dependencies

```bash
python3 -m venv .venv
source .venv/bin/activate
cp .env.example .env
# Edit .env with your MySQL, HDFS, and path settings
./02_setup.sh
```

### 2. Database Schema (`project18_bio`)

Apply `03_schema.sql` to initialize `project18_bio` and its tables/constraints before running ingestion:

```bash
mysql -h "${MYSQL_HOST:-127.0.0.1}" -P "${MYSQL_PORT:-3306}" -u "${MYSQL_USER:-root}" -p "${MYSQL_DB:-project18_bio}" < 03_schema.sql
```

### 3. Compliance Check & Pipeline Run

Verify `robots.txt` rules and content types, then execute the ingestion pipeline:

```bash
python check_robots.py
python 04_pipeline.py
```

### 4. Analytical Queries & Completeness Audit

Run the analytical SQL suite and completeness audit scripts:

```bash
./06_run_queries.sh
./07_audit_completeness.sh
```

## Reliability & Hygiene Practices

* **Polite Crawling**: Enforces `robots.txt` checks and explicit `User-Agent` headers prior to data retrieval[cite: 1].
* **Idempotency & Deduplication**: Uses SHA-256 payload digests and database unique constraints so re-runs do not corrupt state or duplicate records[cite: 1].
* **Immutable Raw Staging**: Preserves timestamped/partitioned raw snapshots in HDFS with multi-node block replication across DataNodes.
* **Clean Repository Hygiene**: Excludes virtual environments, secrets (`.env`), local scratch/data directories, and backup files (`*.bak*`) via `.gitignore`.
