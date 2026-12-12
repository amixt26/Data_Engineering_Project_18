import hashlib
import json
import os
import subprocess
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import Request, urlopen
from urllib.robotparser import RobotFileParser

import mysql.connector
from playwright.sync_api import sync_playwright

BASE_DIR = Path(__file__).resolve().parent
STAGING_DIR = BASE_DIR / "staging"

NAMENODE_CONTAINER = os.getenv("NAMENODE_CONTAINER", "namenode")
HDFS_ROOT = "/raw/crawler"
USER_AGENT = "DataEngineeringBot/1.0"

DB_CONFIG = {
    "host": os.getenv("DB_HOST", "127.0.0.1"),
    "port": int(os.getenv("DB_PORT", "3306")),
    "database": os.getenv("DB_NAME", "hadoop_project"),
    "user": os.getenv("DB_USER", "root"),
    "password": os.getenv("DB_PASSWORD", "rootpassword"),
}

# TODO: Replace these dummy targets once you finalize your 3-4 dynamic websites
TARGETS = [
    {"key": "site_1", "name": "Dummy Dynamic Site 1", "url": "https://example.com/site1", "type": "catalog"},
    {"key": "site_2", "name": "Dummy Dynamic Site 2", "url": "https://example.com/site2", "type": "media"},
    {"key": "site_3", "name": "Dummy Dynamic Site 3", "url": "https://example.com/site3", "type": "listings"},
]


def is_allowed_by_robots(target_url: str, user_agent: str = USER_AGENT) -> bool:
    """Fetch and check robots.txt rules for target_url. Defaults to True if robots.txt is unreachable."""
    parsed = urlparse(target_url)
    if not parsed.scheme or not parsed.netloc:
        return False
    robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
    rp = RobotFileParser()
    rp.set_url(robots_url)
    try:
        req = Request(robots_url, headers={"User-Agent": user_agent})
        with urlopen(req, timeout=10) as resp:
            content = resp.read().decode("utf-8", errors="ignore")
        rp.parse(content.splitlines())
        return rp.can_fetch(user_agent, target_url)
    except Exception:
        return True


def content_hash(title: str, category: str, metric, url: str) -> str:
    raw = f"{title.strip().lower()}|{category.strip().lower()}|{metric}|{url.strip()}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def fetch_pages(url: str, max_pages: int = 3) -> list[str]:
    if not is_allowed_by_robots(url):
        print(f"[ROBOTS] Disallowed by robots.txt, skipping crawl: {url}")
        return []

    pages = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(user_agent=USER_AGENT)
        page.goto(url, wait_until="networkidle")
        for _ in range(max_pages):
            current_url = page.url
            if not is_allowed_by_robots(current_url):
                print(f"[ROBOTS] Disallowed page skipped: {current_url}")
                break
            page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            page.wait_for_timeout(1000)
            pages.append(page.content())
            nxt = page.locator("a[rel='next'], button:has-text('Next')").first
            if nxt.count() == 0 or not nxt.is_enabled():
                break
            nxt.click()
            page.wait_for_load_state("networkidle")
        browser.close()
    return pages


def download_media(url: str, out_dir: Path, filename: str) -> tuple[Path, int] | None:
    if not is_allowed_by_robots(url):
        print(f"[ROBOTS] Disallowed media URL skipped: {url}")
        return None
    out_dir.mkdir(parents=True, exist_ok=True)
    dest = out_dir / filename
    try:
        req = Request(url, headers={"User-Agent": USER_AGENT})
        with urlopen(req, timeout=20) as resp:
            data = resp.read()
        dest.write_bytes(data)
        return dest, len(data)
    except Exception:
        return None


def scrape_and_dedup(source_key: str, html_pages: list[str], media_dir: Path) -> tuple[list[dict], list[dict]]:
    seen_ids, seen_hashes = set(), set()
    records, media_list = [], []
    duplicates_skipped = 0

    for idx, _html in enumerate(html_pages):
        # TODO: Replace sample rows with real HTML parsing (BeautifulSoup) for each site
        parsed_rows = [
            {
                "external_id": f"{source_key}-item-{idx + 1}",
                "title": f"Sample Item {idx + 1}",
                "category": "general",
                "numeric_metric": 10.0,
                "source_url": f"https://example.com/{source_key}/{idx + 1}",
                "media": [],
                "attributes": {"page": str(idx + 1)},
            }
        ]
        for row in parsed_rows:
            ext_id = str(row["external_id"]).strip()
            h = content_hash(row["title"], row["category"], row["numeric_metric"], row["source_url"])
            if not ext_id or ext_id in seen_ids or h in seen_hashes:
                duplicates_skipped += 1
                continue
            seen_ids.add(ext_id)
            seen_hashes.add(h)
            records.append({**row, "source_key": source_key, "content_hash": h})

            for m_idx, m in enumerate(row.get("media", [])):
                fname = f"{source_key}_{ext_id}_{m_idx}.{m.get('ext', 'bin')}"
                dl = download_media(m["url"], media_dir, fname)
                if dl:
                    local_path, size_bytes = dl
                    media_list.append({
                        "external_id": ext_id,
                        "media_type": m["media_type"],
                        "media_url": m["url"],
                        "local_path": str(local_path),
                        "filename": fname,
                        "file_size_bytes": size_bytes,
                    })

    print(f"[DEDUP] {source_key}: kept {len(records)} unique, skipped {duplicates_skipped} duplicates")
    return records, media_list


def hdfs_cmd(args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["docker", "exec", NAMENODE_CONTAINER, "hdfs", "dfs"] + args,
        check=True,
        capture_output=True,
        text=True,
    )


def run_crawl_and_scrape() -> dict:
    # Load previous manifest if present so previous run metadata isn't lost
    manifest_file = STAGING_DIR / "manifest.json"
    history = json.loads(manifest_file.read_text(encoding="utf-8")) if manifest_file.exists() else {}
    if not isinstance(history, dict) or "batches" not in history:
        history = {"batches": []}

    batch_id = f"{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    batch_entries = []

    for t in TARGETS:
        key = t["key"]
        pages = fetch_pages(t["url"], max_pages=3)
        records, media_list = scrape_and_dedup(key, pages, STAGING_DIR / "media" / batch_id / key)

        rec_dir = STAGING_DIR / "records" / batch_id
        rec_dir.mkdir(parents=True, exist_ok=True)
        jsonl_path = rec_dir / f"{key}_{batch_id}.jsonl"
        with jsonl_path.open("w", encoding="utf-8") as f:
            for r in records:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")

        batch_entries.append({
            "batch_id": batch_id,
            "meta": t,
            "jsonl_path": str(jsonl_path),
            "media_list": media_list,
            "uploaded_media": {},
        })
        print(f"[SCRAPE] {key} ({batch_id}): {len(records)} unique records, {len(media_list)} media files")

    history["batches"].append({"batch_id": batch_id, "entries": batch_entries})
    manifest_file.write_text(json.dumps(history, indent=2), encoding="utf-8")
    return history


def run_hdfs_upload(history: dict) -> dict:
    latest_batch = history["batches"][-1]
    batch_id = latest_batch["batch_id"]

    for entry in latest_batch["entries"]:
        key = entry["meta"]["key"]
        jsonl_path = Path(entry["jsonl_path"])
        hdfs_rec_dir = f"{HDFS_ROOT}/records/{key}/batch_{batch_id}"
        hdfs_med_dir = f"{HDFS_ROOT}/media/{key}/batch_{batch_id}"
        hdfs_cmd(["-mkdir", "-p", hdfs_rec_dir, hdfs_med_dir])

        # Copy to unique container temp name and use -put (no -f) so existing files are never overwritten
        c_rec_tmp = f"/tmp/{jsonl_path.name}"
        subprocess.run(["docker", "cp", str(jsonl_path), f"{NAMENODE_CONTAINER}:{c_rec_tmp}"], check=True)
        hdfs_rec_path = f"{hdfs_rec_dir}/{jsonl_path.name}"
        hdfs_cmd(["-put", c_rec_tmp, hdfs_rec_path])
        entry["hdfs_records_path"] = hdfs_rec_path

        uploaded_media = {}
        for m in entry.get("media_list", []):
            lp = Path(m["local_path"])
            if lp.exists():
                c_med_tmp = f"/tmp/{batch_id}_{m['filename']}"
                subprocess.run(["docker", "cp", str(lp), f"{NAMENODE_CONTAINER}:{c_med_tmp}"], check=True)
                hpath = f"{hdfs_med_dir}/{m['filename']}"
                hdfs_cmd(["-put", c_med_tmp, hpath])
                uploaded_media[m["filename"]] = hpath
        entry["uploaded_media"] = uploaded_media
        print(f"[HDFS] {key} ({batch_id}): appended to HDFS without overwriting prior batches")

    (STAGING_DIR / "manifest.json").write_text(json.dumps(history, indent=2), encoding="utf-8")
    return history


def run_mysql_ingest(history: dict) -> None:
    latest_batch = history["batches"][-1]
    conn = mysql.connector.connect(**DB_CONFIG)
    cur = conn.cursor()
    try:
        for entry in latest_batch["entries"]:
            meta = entry["meta"]
            key = meta["key"]
            cur.execute(
                """
                INSERT INTO sources (source_key, name, base_url, website_type)
                VALUES (%s, %s, %s, %s)
                ON DUPLICATE KEY UPDATE name = VALUES(name), source_id = LAST_INSERT_ID(source_id)
                """,
                (key, meta["name"], meta["url"], meta["type"]),
            )
            source_id = cur.lastrowid

            cur.execute("INSERT INTO crawl_runs (source_id, status) VALUES (%s, 'RUNNING')", (source_id,))
            run_id = cur.lastrowid
            conn.commit()

            try:
                raw_lines = hdfs_cmd(["-cat", entry["hdfs_records_path"]]).stdout.splitlines()
                rows = [json.loads(line) for line in raw_lines if line.strip()]
                item_map = {}

                for r in rows:
                    cur.execute(
                        """
                        INSERT INTO items (source_id, external_id, content_hash, title, category, numeric_metric, source_url)
                        VALUES (%s, %s, %s, %s, %s, %s, %s)
                        ON DUPLICATE KEY UPDATE
                            title = VALUES(title),
                            category = VALUES(category),
                            numeric_metric = VALUES(numeric_metric),
                            content_hash = VALUES(content_hash),
                            item_id = LAST_INSERT_ID(item_id)
                        """,
                        (
                            source_id,
                            r["external_id"],
                            r["content_hash"],
                            r["title"],
                            r.get("category", "uncategorized"),
                            r.get("numeric_metric"),
                            r["source_url"],
                        ),
                    )
                    item_id = cur.lastrowid
                    item_map[r["external_id"]] = item_id

                    for k, v in (r.get("attributes") or {}).items():
                        cur.execute(
                            "INSERT IGNORE INTO item_attributes (item_id, attr_key, attr_value) VALUES (%s, %s, %s)",
                            (item_id, str(k), str(v)),
                        )

                med_count = 0
                for m in entry.get("media_list", []):
                    item_id = item_map.get(m["external_id"])
                    hpath = entry.get("uploaded_media", {}).get(m["filename"])
                    if item_id and hpath:
                        cur.execute(
                            """
                            INSERT IGNORE INTO media_assets (item_id, media_type, media_url, hdfs_path, file_size_bytes)
                            VALUES (%s, %s, %s, %s, %s)
                            """,
                            (item_id, m["media_type"], m["media_url"], hpath, m["file_size_bytes"]),
                        )
                        med_count += cur.rowcount

                cur.execute(
                    """
                    UPDATE crawl_runs
                    SET finished_at = CURRENT_TIMESTAMP, records_collected = %s, media_collected = %s, status = 'SUCCESS'
                    WHERE run_id = %s
                    """,
                    (len(rows), med_count, run_id),
                )
                conn.commit()
                print(f"[MYSQL] {key}: processed {len(rows)} items, inserted {med_count} new media rows (prior data preserved)")
            except Exception as exc:
                conn.rollback()
                cur.execute(
                    "UPDATE crawl_runs SET finished_at = CURRENT_TIMESTAMP, status = 'FAILED', error_message = %s WHERE run_id = %s",
                    (str(exc), run_id),
                )
                conn.commit()
                raise
    finally:
        cur.close()
        conn.close()


def main() -> None:
    mode = sys.argv[1] if len(sys.argv) > 1 else "all"
    manifest_file = STAGING_DIR / "manifest.json"

    if mode == "crawl":
        run_crawl_and_scrape()
    elif mode == "hdfs":
        run_hdfs_upload(json.loads(manifest_file.read_text(encoding="utf-8")))
    elif mode == "db":
        run_mysql_ingest(json.loads(manifest_file.read_text(encoding="utf-8")))
    else:
        history = run_crawl_and_scrape()
        history = run_hdfs_upload(history)
        run_mysql_ingest(history)


if __name__ == "__main__":
    main()
