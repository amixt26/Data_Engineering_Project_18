import argparse
import os
from pathlib import Path

from lib.compliance import compute_payload_sha256, is_allowed_by_robots
from lib.db_client import (
    create_crawl_run,
    find_existing_loaded_run,
    get_db_cursor,
    purge_pipeline_tables,
    update_crawl_run_status,
    upsert_media_assets,
    upsert_protected_areas,
    upsert_stations_and_detections,
    upsert_web_page_routes,
)
from lib.fetchers import (
    fetch_birdweather_detections,
    fetch_birdweather_stations,
    fetch_commons_media,
    fetch_earthpane_routes,
    fetch_protected_planet,
)
from lib.hdfs_client import hdfs_path_exists, make_snapshot_id, upload_snapshot


def get_mysql_config() -> dict:
    return {
        "host": os.environ.get("MYSQL_HOST", "127.0.0.1"),
        "port": int(os.environ.get("MYSQL_PORT", "3306")),
        "user": os.environ.get("MYSQL_USER", "root"),
        "password": os.environ.get("MYSQL_PASSWORD", ""),
        "database": os.environ.get("MYSQL_DB", "project18_bio"),
    }


def run_source(
    source_domain: str,
    mode: str,
    limit: int,
    query: str,
    seed_file: Path | None,
    hdfs_base: str,
    staging_dir: Path,
    user_agent: str | None,
    purge: bool = False,
    force: bool = False,
) -> None:
    if source_domain == "commons.wikimedia.org":
        fetched = fetch_commons_media(query=query, limit=limit, user_agent=user_agent)
    elif source_domain == "earthpane.com":
        fetched = fetch_earthpane_routes(
            limit=limit,
            local_json_path=seed_file,
            user_agent=user_agent,
        )
    elif source_domain == "app.birdweather.com":
        if mode == "detections":
            fetched = fetch_birdweather_detections(limit=limit, user_agent=user_agent)
        else:
            fetched = fetch_birdweather_stations(limit=limit, user_agent=user_agent)
    elif source_domain == "www.protectedplanet.net":
        fetched = fetch_protected_planet(
            limit=limit,
            local_json_path=seed_file,
            user_agent=user_agent,
        )
    else:
        raise ValueError(f"Unsupported source: {source_domain}")

    records = fetched["records"]
    target_url = fetched["target_url"]
    http_status = fetched["http_status"]
    table_name = fetched["table"]

    payload_sha256, raw_bytes = compute_payload_sha256({
        "source_domain": source_domain,
        "mode": mode,
        "query": query,
        "records": records,
    })
    robots_ok = True if target_url.startswith("file://") else is_allowed_by_robots(target_url, user_agent=user_agent)
    if not robots_ok:
        raise PermissionError(f"robots.txt disallowed access to {target_url}")

    db_cfg = get_mysql_config()
    with get_db_cursor(db_cfg) as (_, cur):
        if purge:
            deleted = purge_pipeline_tables(cur, source_domain=source_domain)
            print(f"[PURGE] source={source_domain} deleted_rows={deleted}")

        existing = None if (purge or force) else find_existing_loaded_run(cur, source_domain, payload_sha256)
        if existing and existing.get("hdfs_path") and hdfs_path_exists(existing["hdfs_path"]):
            dup_snap_id, _ = make_snapshot_id(0)
            dup_snap_id = f"{dup_snap_id}_idem"
            run_id = create_crawl_run(
                cur,
                source_domain=source_domain,
                target_url=target_url,
                snapshot_id=dup_snap_id,
                payload_sha256=payload_sha256,
                robots_allowed=robots_ok,
                http_status=http_status,
                records_collected=0,
            )
            update_crawl_run_status(
                cur,
                run_id=run_id,
                status="skipped_duplicate",
                hdfs_path=existing["hdfs_path"],
                manifest_hdfs_path=existing.get("manifest_hdfs_path"),
                records_collected=0,
                error_message=f"Identical payload already loaded in run_id={existing['run_id']}",
            )
            print(
                f"[IDEMPOTENT SKIP] {source_domain} sha256={payload_sha256[:12]} "
                f"already loaded in run_id={existing['run_id']} ({existing['hdfs_path']})"
            )
            return

        init_snap_id, _ = make_snapshot_id(0)
        run_id = create_crawl_run(
            cur,
            source_domain=source_domain,
            target_url=target_url,
            snapshot_id=init_snap_id,
            payload_sha256=payload_sha256,
            robots_allowed=robots_ok,
            http_status=http_status,
            records_collected=len(records),
        )
        snap_info = upload_snapshot(
            local_staging_dir=staging_dir,
            hdfs_base=hdfs_base,
            source_domain=source_domain,
            run_id=run_id,
            payload_sha256=payload_sha256,
            raw_bytes=raw_bytes,
            record_count=len(records),
        )
        cur.execute(
            "UPDATE crawl_runs SET snapshot_id = %s, status = 'uploaded_hdfs' WHERE run_id = %s",
            (snap_info["snapshot_id"], run_id),
        )

        if table_name == "media_assets":
            for r in records:
                r["hdfs_path"] = snap_info["hdfs_payload_path"]
                r["asset_title"] = r.get("asset_title") or r.get("file_title") or r["asset_key"]
                r["asset_url"] = r.get("asset_url") or r.get("file_url") or ""
            loaded_count = upsert_media_assets(cur, records, snap_info["snapshot_id"], run_id)
        elif table_name == "web_page_routes":
            loaded_count = upsert_web_page_routes(cur, records, snap_info["snapshot_id"], run_id)
        elif table_name == "acoustic_stations":
            loaded_count = upsert_stations_and_detections(cur, records, [], snap_info["snapshot_id"], run_id)
        elif table_name == "species_detections":
            loaded_count = upsert_stations_and_detections(cur, [], records, snap_info["snapshot_id"], run_id)
        elif table_name == "protected_areas":
            loaded_count = upsert_protected_areas(cur, records, snap_info["snapshot_id"], run_id)
        else:
            loaded_count = 0

        update_crawl_run_status(
            cur,
            run_id=run_id,
            status="loaded_mysql",
            hdfs_path=snap_info["hdfs_payload_path"],
            manifest_hdfs_path=snap_info["hdfs_manifest_path"],
            records_collected=loaded_count,
        )
        print(
            f"[OK] run_id={run_id} source={source_domain} mode={mode} query={query!r} "
            f"status={http_status} snapshot={snap_info['snapshot_id']} records={loaded_count} "
            f"hdfs={snap_info['hdfs_payload_path']}"
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="Project 18 Idempotent Ingestion Pipeline")
    parser.add_argument(
        "--source",
        required=True,
        choices=[
            "commons.wikimedia.org",
            "earthpane.com",
            "app.birdweather.com",
            "www.protectedplanet.net",
        ],
    )
    parser.add_argument("--mode", type=str, default="stations", choices=["stations", "detections"])
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--query", type=str, default="Fish")
    parser.add_argument("--seed-file", type=Path, default=None)
    parser.add_argument("--hdfs-base", type=str, default=os.environ.get("HDFS_BASE", "/user/hadoop/project18/raw"))
    parser.add_argument("--staging-dir", type=Path, default=Path("staging"))
    parser.add_argument("--user-agent", type=str, default=os.environ.get("PIPELINE_USER_AGENT"))
    parser.add_argument("--purge", action="store_true", help="Delete prior rows for this source before loading")
    parser.add_argument("--force", action="store_true", help="Bypass idempotent skip even if payload_sha256 matches")
    args = parser.parse_args()

    run_source(
        source_domain=args.source,
        mode=args.mode,
        limit=args.limit,
        query=args.query,
        seed_file=args.seed_file,
        hdfs_base=args.hdfs_base,
        staging_dir=args.staging_dir,
        user_agent=args.user_agent,
        purge=args.purge,
        force=args.force,
    )


if __name__ == "__main__":
    main()
