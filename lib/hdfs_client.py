from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess


def make_snapshot_id(run_id: int) -> tuple[str, str]:
    now = datetime.now(timezone.utc)
    dt_str = now.strftime("%Y-%m-%d")
    ts_str = now.strftime("%Y%m%dT%H%M%SZ")
    suffix = f"_run{run_id}" if run_id > 0 else ""
    return f"{ts_str}{suffix}", dt_str


def hdfs_path_exists(hdfs_path: str) -> bool:
    proc = subprocess.run(
        ["hdfs", "dfs", "-test", "-e", hdfs_path],
        capture_output=True,
        text=True,
    )
    return proc.returncode == 0


def _stage_to_namenode(local_path: Path, container_path: str) -> None:
    parent_dir = str(Path(container_path).parent)
    subprocess.run(
        ["docker", "exec", "namenode", "mkdir", "-p", parent_dir],
        check=True,
    )
    subprocess.run(
        ["docker", "cp", str(local_path), f"namenode:{container_path}"],
        check=True,
    )


def upload_snapshot(
    local_staging_dir: Path,
    hdfs_base: str,
    source_domain: str,
    run_id: int,
    payload_sha256: str,
    raw_bytes: bytes,
    record_count: int,
) -> dict:
    snapshot_id, dt_str = make_snapshot_id(run_id)
    rel_dir = f"source={source_domain}/dt={dt_str}/snapshot={snapshot_id}"

    local_snap_dir = local_staging_dir / rel_dir
    local_snap_dir.mkdir(parents=True, exist_ok=True)

    payload_filename = f"payload_{payload_sha256[:12]}.json"
    manifest_filename = "manifest.json"

    local_payload_path = local_snap_dir / payload_filename
    local_manifest_path = local_snap_dir / manifest_filename

    local_payload_path.write_bytes(raw_bytes)

    hdfs_base_clean = hdfs_base.rstrip("/")
    hdfs_snap_dir = f"{hdfs_base_clean}/{rel_dir}"
    hdfs_payload_path = f"{hdfs_snap_dir}/{payload_filename}"
    hdfs_manifest_path = f"{hdfs_snap_dir}/{manifest_filename}"

    manifest_obj = {
        "snapshot_id": snapshot_id,
        "dt": dt_str,
        "source_domain": source_domain,
        "run_id": run_id,
        "payload_sha256": payload_sha256,
        "record_count": record_count,
        "payload_bytes": len(raw_bytes),
        "hdfs_payload_path": hdfs_payload_path,
        "hdfs_manifest_path": hdfs_manifest_path,
    }
    local_manifest_path.write_text(
        json.dumps(manifest_obj, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    container_snap_dir = f"/tmp/project18_staging/{rel_dir}"
    container_payload_path = f"{container_snap_dir}/{payload_filename}"
    container_manifest_path = f"{container_snap_dir}/{manifest_filename}"

    _stage_to_namenode(local_payload_path, container_payload_path)
    _stage_to_namenode(local_manifest_path, container_manifest_path)

    subprocess.run(
        ["hdfs", "dfs", "-mkdir", "-p", hdfs_snap_dir],
        check=True,
    )
    subprocess.run(
        ["hdfs", "dfs", "-put", "-f", container_payload_path, hdfs_payload_path],
        check=True,
    )
    subprocess.run(
        ["hdfs", "dfs", "-put", "-f", container_manifest_path, hdfs_manifest_path],
        check=True,
    )

    return {
        "snapshot_id": snapshot_id,
        "dt": dt_str,
        "local_payload_path": str(local_payload_path),
        "local_manifest_path": str(local_manifest_path),
        "hdfs_payload_path": hdfs_payload_path,
        "hdfs_manifest_path": hdfs_manifest_path,
    }
