from contextlib import contextmanager
import mysql.connector


@contextmanager
def get_db_cursor(config: dict):
    conn = mysql.connector.connect(**config)
    cur = conn.cursor(dictionary=True)
    try:
        yield conn, cur
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


def purge_pipeline_tables(cur, source_domain: str | None = None) -> dict[str, int]:
    """Safely removes existing rows for a source_domain (or all rows if source_domain is None) and returns deleted counts."""
    counts: dict[str, int] = {}
    if source_domain:
        for tbl in ("media_assets", "web_page_routes", "crawl_runs"):
            cur.execute(f"DELETE FROM {tbl} WHERE source_domain = %s", (source_domain,))
            counts[tbl] = cur.rowcount
    else:
        for tbl in (
            "species_detections",
            "acoustic_stations",
            "media_assets",
            "web_page_routes",
            "protected_areas",
            "crawl_runs",
        ):
            cur.execute(f"DELETE FROM {tbl}")
            counts[tbl] = cur.rowcount
    return counts


def find_existing_loaded_run(cur, source_domain: str, payload_sha256: str) -> dict | None:
    cur.execute(
        """
        SELECT run_id, snapshot_id, hdfs_path, manifest_hdfs_path, records_collected, completed_at
        FROM crawl_runs
        WHERE source_domain = %s
          AND payload_sha256 = %s
          AND status = 'loaded_mysql'
        ORDER BY run_id DESC
        LIMIT 1
        """,
        (source_domain, payload_sha256),
    )
    return cur.fetchone()


def create_crawl_run(
    cur,
    source_domain: str,
    target_url: str,
    snapshot_id: str,
    payload_sha256: str,
    robots_allowed: bool,
    http_status: int | None,
    records_collected: int,
) -> int:
    cur.execute(
        """
        INSERT INTO crawl_runs (
            source_domain, target_url, snapshot_id, payload_sha256,
            robots_allowed, http_status, records_collected, status
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, 'started')
        """,
        (
            source_domain,
            target_url,
            snapshot_id,
            payload_sha256,
            1 if robots_allowed else 0,
            http_status,
            records_collected,
        ),
    )
    return cur.lastrowid


def update_crawl_run_status(
    cur,
    run_id: int,
    status: str,
    hdfs_path: str | None = None,
    manifest_hdfs_path: str | None = None,
    records_collected: int | None = None,
    error_message: str | None = None,
) -> None:
    cur.execute(
        """
        UPDATE crawl_runs
        SET status = %s,
            hdfs_path = COALESCE(%s, hdfs_path),
            manifest_hdfs_path = COALESCE(%s, manifest_hdfs_path),
            records_collected = COALESCE(%s, records_collected),
            error_message = %s,
            completed_at = CURRENT_TIMESTAMP
        WHERE run_id = %s
        """,
        (status, hdfs_path, manifest_hdfs_path, records_collected, error_message, run_id),
    )


def upsert_web_page_routes(cur, rows: list[dict], snapshot_id: str, run_id: int) -> int:
    if not rows:
        return 0
    for r in rows:
        cur.execute(
            "SELECT route_slug, locale_code FROM web_page_routes WHERE source_domain = %s AND canonical_url = %s",
            (r["source_domain"], r["canonical_url"]),
        )
        existing = cur.fetchone()
        if existing and (
            existing.get("route_slug") != r["route_slug"]
            or existing.get("locale_code") != r["locale_code"]
        ):
            print(
                f"[INTEGRITY NOTICE] web_page_routes key={r['canonical_url']} changed slug/locale: "
                f"({existing.get('route_slug')}, {existing.get('locale_code')}) -> ({r['route_slug']}, {r['locale_code']})"
            )

    sql = """
    INSERT INTO web_page_routes (
        source_domain, canonical_url, route_slug, locale_code,
        img_count, audio_count, video_count, xhr_event_count,
        snapshot_id, run_id
    )
    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) AS new_row
    ON DUPLICATE KEY UPDATE
        route_slug = new_row.route_slug,
        locale_code = new_row.locale_code,
        img_count = new_row.img_count,
        audio_count = new_row.audio_count,
        video_count = new_row.video_count,
        xhr_event_count = new_row.xhr_event_count,
        snapshot_id = new_row.snapshot_id,
        run_id = new_row.run_id,
        last_seen_at = CURRENT_TIMESTAMP
    """
    params = [
        (
            r["source_domain"],
            r["canonical_url"],
            r["route_slug"],
            r["locale_code"],
            r.get("img_count", 0),
            r.get("audio_count", 0),
            r.get("video_count", 0),
            r.get("xhr_event_count", 0),
            snapshot_id,
            run_id,
        )
        for r in rows
    ]
    cur.executemany(sql, params)
    return len(params)


def upsert_media_assets(cur, rows: list[dict], snapshot_id: str, run_id: int) -> int:
    if not rows:
        return 0
    for r in rows:
        asset_title = r.get("asset_title") or r.get("file_title") or r["asset_key"]
        asset_url = r.get("asset_url") or r.get("file_url") or ""
        cur.execute(
            "SELECT asset_title, asset_url, file_size_bytes FROM media_assets WHERE source_domain = %s AND asset_key = %s",
            (r["source_domain"], r["asset_key"]),
        )
        existing = cur.fetchone()
        if existing and (
            existing.get("asset_url") != asset_url
            or (
                r.get("file_size_bytes") is not None
                and existing.get("file_size_bytes") is not None
                and existing.get("file_size_bytes") != r.get("file_size_bytes")
            )
        ):
            print(
                f"[COLLISION/CORRUPTION CHECK] media_assets key={r['asset_key']} mismatch: "
                f"url=({existing.get('asset_url')} -> {asset_url}), "
                f"size=({existing.get('file_size_bytes')} -> {r.get('file_size_bytes')})"
            )

    sql = """
    INSERT INTO media_assets (
        source_domain, asset_key, asset_title, scientific_name, media_kind,
        mime_type, license_name, file_size_bytes, latitude, longitude,
        asset_url, hdfs_path, snapshot_id, run_id
    )
    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) AS new_row
    ON DUPLICATE KEY UPDATE
        asset_title = new_row.asset_title,
        scientific_name = COALESCE(new_row.scientific_name, media_assets.scientific_name),
        mime_type = COALESCE(new_row.mime_type, media_assets.mime_type),
        license_name = COALESCE(new_row.license_name, media_assets.license_name),
        file_size_bytes = COALESCE(new_row.file_size_bytes, media_assets.file_size_bytes),
        latitude = COALESCE(new_row.latitude, media_assets.latitude),
        longitude = COALESCE(new_row.longitude, media_assets.longitude),
        asset_url = new_row.asset_url,
        hdfs_path = COALESCE(new_row.hdfs_path, media_assets.hdfs_path),
        snapshot_id = new_row.snapshot_id,
        run_id = new_row.run_id,
        last_seen_at = CURRENT_TIMESTAMP
    """
    params = [
        (
            r["source_domain"],
            r["asset_key"],
            r.get("asset_title") or r.get("file_title") or r["asset_key"],
            r.get("scientific_name"),
            r.get("media_kind", "other"),
            r.get("mime_type"),
            r.get("license_name"),
            r.get("file_size_bytes"),
            r.get("latitude"),
            r.get("longitude"),
            r.get("asset_url") or r.get("file_url") or "",
            r.get("hdfs_path"),
            snapshot_id,
            run_id,
        )
        for r in rows
    ]
    cur.executemany(sql, params)
    return len(params)


def upsert_stations_and_detections(
    cur,
    stations: list[dict],
    detections: list[dict],
    snapshot_id: str,
    run_id: int,
) -> int:
    loaded = 0
    if stations:
        for s in stations:
            cur.execute(
                "SELECT station_name FROM acoustic_stations WHERE station_id = %s",
                (s["station_id"],),
            )
            existing = cur.fetchone()
            if existing and s.get("station_name") and existing.get("station_name") != s.get("station_name"):
                print(
                    f"[INTEGRITY NOTICE] acoustic_stations id={s['station_id']} name changed: "
                    f"{existing.get('station_name')} -> {s.get('station_name')}"
                )

        st_sql = """
        INSERT INTO acoustic_stations (
            station_id, station_name, station_type, country_name, continent_name,
            latitude, longitude, snapshot_id, run_id
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) AS new_row
        ON DUPLICATE KEY UPDATE
            station_name = COALESCE(new_row.station_name, acoustic_stations.station_name),
            station_type = COALESCE(new_row.station_type, acoustic_stations.station_type),
            country_name = COALESCE(new_row.country_name, acoustic_stations.country_name),
            continent_name = COALESCE(new_row.continent_name, acoustic_stations.continent_name),
            latitude = COALESCE(new_row.latitude, acoustic_stations.latitude),
            longitude = COALESCE(new_row.longitude, acoustic_stations.longitude),
            snapshot_id = new_row.snapshot_id,
            run_id = new_row.run_id,
            last_seen_at = CURRENT_TIMESTAMP
        """
        st_params = [
            (
                s["station_id"],
                s.get("station_name"),
                s.get("station_type"),
                s.get("country_name"),
                s.get("continent_name"),
                s.get("latitude"),
                s.get("longitude"),
                snapshot_id,
                run_id,
            )
            for s in stations
        ]
        cur.executemany(st_sql, st_params)
        loaded += len(st_params)

    if detections:
        needed_stations = {
            str(d["station_id"]).strip()
            for d in detections
            if d.get("station_id") and str(d["station_id"]).strip() != ""
        }
        existing_in_batch = {
            str(s["station_id"]).strip()
            for s in (stations or [])
            if s.get("station_id")
        }
        for sid in sorted(needed_stations - existing_in_batch):
            cur.execute(
                """
                INSERT INTO acoustic_stations (
                    station_id, station_name, station_type, country_name, continent_name,
                    latitude, longitude, snapshot_id, run_id, record_origin, is_synthetic
                )
                VALUES (%s, %s, 'web_portal', NULL, NULL, NULL, NULL, %s, %s, 'web_crawl', 0) AS new_row
                ON DUPLICATE KEY UPDATE
                    station_name = COALESCE(acoustic_stations.station_name, new_row.station_name),
                    snapshot_id = new_row.snapshot_id,
                    run_id = new_row.run_id,
                    record_origin = 'web_crawl',
                    is_synthetic = 0,
                    last_seen_at = CURRENT_TIMESTAMP
                """,
                (sid, f"BirdWeather Station ({sid})", snapshot_id, run_id),
            )

        for d in detections:
            cur.execute(
                "SELECT scientific_name FROM species_detections WHERE detection_id = %s",
                (d["detection_id"],),
            )
            existing = cur.fetchone()
            if existing and existing.get("scientific_name") != d.get("scientific_name"):
                print(
                    f"[COLLISION/CORRUPTION CHECK] species_detections id={d['detection_id']} species changed: "
                    f"{existing.get('scientific_name')} -> {d.get('scientific_name')}"
                )

        det_sql = """
        INSERT INTO species_detections (
            detection_id, station_id, scientific_name, common_name,
            confidence, score, detected_at, snapshot_id, run_id
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) AS new_row
        ON DUPLICATE KEY UPDATE
            scientific_name = new_row.scientific_name,
            common_name = COALESCE(new_row.common_name, species_detections.common_name),
            confidence = COALESCE(new_row.confidence, species_detections.confidence),
            score = COALESCE(new_row.score, species_detections.score),
            detected_at = COALESCE(new_row.detected_at, species_detections.detected_at),
            snapshot_id = new_row.snapshot_id,
            run_id = new_row.run_id,
            last_seen_at = CURRENT_TIMESTAMP
        """
        det_params = [
            (
                d["detection_id"],
                d["station_id"],
                d["scientific_name"],
                d.get("common_name"),
                d.get("confidence"),
                d.get("score"),
                d.get("detected_at"),
                snapshot_id,
                run_id,
            )
            for d in detections
        ]
        cur.executemany(det_sql, det_params)
        loaded += len(det_params)

    return loaded


def upsert_protected_areas(cur, rows: list[dict], snapshot_id: str, run_id: int) -> int:
    if not rows:
        return 0
    for r in rows:
        cur.execute(
            "SELECT name_english FROM protected_areas WHERE site_id = %s AND site_type = %s",
            (r["site_id"], r.get("site_type", "pa")),
        )
        existing = cur.fetchone()
        if existing and r.get("name_english") and existing.get("name_english") != r.get("name_english"):
            print(
                f"[COLLISION CHECK] protected_areas ({r['site_id']}, {r.get('site_type', 'pa')}) name changed: "
                f"{existing.get('name_english')} -> {r.get('name_english')}"
            )

    sql = """
    INSERT INTO protected_areas (
        site_id, site_type, name_english, country_iso3, realm_name,
        latitude, longitude, snapshot_id, run_id
    )
    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) AS new_row
    ON DUPLICATE KEY UPDATE
        name_english = COALESCE(new_row.name_english, protected_areas.name_english),
        country_iso3 = COALESCE(new_row.country_iso3, protected_areas.country_iso3),
        realm_name = COALESCE(new_row.realm_name, protected_areas.realm_name),
        latitude = COALESCE(new_row.latitude, protected_areas.latitude),
        longitude = COALESCE(new_row.longitude, protected_areas.longitude),
        snapshot_id = new_row.snapshot_id,
        run_id = new_row.run_id,
        last_seen_at = CURRENT_TIMESTAMP
    """
    params = [
        (
            r["site_id"],
            r.get("site_type", "pa"),
            r.get("name_english"),
            r.get("country_iso3"),
            r.get("realm_name"),
            r.get("latitude"),
            r.get("longitude"),
            snapshot_id,
            run_id,
        )
        for r in rows
    ]
    cur.executemany(sql, params)
    return len(params)
