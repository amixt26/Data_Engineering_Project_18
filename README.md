# Data_Engineering_Project_18

Biodiversity and environmental ingestion pipeline on de4-master using robots.txt-checked non-API web/XML/HTML fetching, HDFS raw snapshot staging, SHA-256 deduplication in crawl_runs, and MySQL (project18_bio) upserts.

## Sources
- commons.wikimedia.org -> media_assets (audio/media files)
- earthpane.com -> web_page_routes (sitemap routes)
- app.birdweather.com -> acoustic_stations, species_detections
- www.protectedplanet.net -> protected_areas
