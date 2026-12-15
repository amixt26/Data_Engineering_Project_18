text = """# Data_Engineering_Project_18

Biodiversity and environmental ingestion pipeline on `de4-master` using `robots.txt`-checked non-API web/XML/HTML fetching, HDFS raw snapshot staging (`namenode`), SHA-256 deduplication in `crawl_runs`, and MySQL (`project18_bio`) upserts.

## Business Problem & Case Study
Ecological analysts need repeatable, auditable collection of public biodiversity signals—media recordings (`commons.wikimedia.org`), web routes (`earthpane.com`), acoustic station/species routes (`app.birdweather.com`), and protected-area views (`www.protectedplanet.net`)—without relying on brittle private APIs, violating `robots.txt`, duplicating payloads on re-runs, or failing during DataNode timeouts/relays.

## Run Commands
```bash
cd ~/Data_Engineering_Project_18
set -a && source .env && set +a
python 04_pipeline.py --source commons.wikimedia.org --query "Category:Audio_files_of_Aves" --limit 3
python 04_pipeline.py --source earthpane.com
python 04_pipeline.py --source app.birdweather.com --mode stations --limit 10
python 04_pipeline.py --source app.birdweather.com --mode detections --limit 10
python 04_pipeline.py --source www.protectedplanet.net --limit 10
./06_run_queries.sh
