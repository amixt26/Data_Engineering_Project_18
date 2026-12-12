-- Q1: Items per source
SELECT s.name AS source_name, COUNT(i.item_id) AS total_items
FROM sources s
LEFT JOIN items i ON i.source_id = s.source_id
GROUP BY s.source_id, s.name
ORDER BY total_items DESC;

-- Q2: Media coverage rate (%) per source
SELECT
    s.name AS source_name,
    COUNT(DISTINCT i.item_id) AS total_items,
    COUNT(DISTINCT m.item_id) AS items_with_media,
    ROUND(100.0 * COUNT(DISTINCT m.item_id) / NULLIF(COUNT(DISTINCT i.item_id), 0), 2) AS media_coverage_pct
FROM sources s
LEFT JOIN items i ON i.source_id = s.source_id
LEFT JOIN media_assets m ON m.item_id = i.item_id
GROUP BY s.source_id, s.name
ORDER BY media_coverage_pct DESC;

-- Q3: HDFS storage footprint by media type
SELECT
    media_type,
    COUNT(*) AS asset_count,
    SUM(file_size_bytes) AS total_bytes,
    ROUND(SUM(file_size_bytes) / (1024.0 * 1024.0), 2) AS total_mb,
    ROUND(AVG(file_size_bytes), 0) AS avg_bytes
FROM media_assets
GROUP BY media_type
ORDER BY total_bytes DESC;

-- Q4: Top categories per source (count + average metric)
SELECT
    s.name AS source_name,
    i.category,
    COUNT(*) AS item_count,
    ROUND(AVG(i.numeric_metric), 2) AS avg_metric
FROM items i
JOIN sources s ON s.source_id = i.source_id
GROUP BY s.name, i.category
ORDER BY s.name, item_count DESC;

-- Q5: Most common item attributes
SELECT attr_key, attr_value, COUNT(*) AS occurrences
FROM item_attributes
GROUP BY attr_key, attr_value
ORDER BY occurrences DESC
LIMIT 15;

-- Q6: Crawl run throughput (records per minute) & status
SELECT
    cr.run_id,
    s.name AS source_name,
    cr.status,
    cr.records_collected,
    cr.media_collected,
    ROUND(
        cr.records_collected / NULLIF(
            TIMESTAMPDIFF(SECOND, cr.started_at, COALESCE(cr.finished_at, CURRENT_TIMESTAMP)) / 60.0, 0
        ), 2
    ) AS records_per_minute
FROM crawl_runs cr
JOIN sources s ON s.source_id = cr.source_id
ORDER BY cr.started_at DESC;

-- Q7: Daily ingested items
SELECT DATE(crawled_at) AS crawl_day, COUNT(*) AS new_items
FROM items
GROUP BY DATE(crawled_at)
ORDER BY crawl_day DESC;
