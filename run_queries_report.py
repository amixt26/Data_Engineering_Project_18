import json
import os
import re
import subprocess
from datetime import datetime, timezone

SNAPSHOT_FILE = ".query_metrics_snapshot.json"


def to_float(val):
    if val is None:
        return None
    s = str(val).strip()
    if s in ("", "NULL", "None"):
        return None
    s_clean = s.rstrip("%").replace(",", "")
    try:
        return float(s_clean)
    except ValueError:
        return None


def parse_mysql_table(raw_output):
    lines = [ln.strip() for ln in raw_output.splitlines() if ln.strip()]
    data_lines = [ln for ln in lines if ln.startswith("|") and ln.endswith("|")]
    if len(data_lines) < 2:
        return [], []

    def split_row(line):
        return [cell.strip() for cell in line.strip("|").split("|")]

    headers = split_row(data_lines[0])
    rows = [split_row(ln) for ln in data_lines[1:]]
    return headers, rows


def compute_dynamic_stats(q_num, headers, rows, prev_snapshot):
    if not headers or not rows:
        return [], {}

    numeric_cols = {}
    for col_idx, col_name in enumerate(headers):
        vals = []
        for r_idx, r in enumerate(rows):
            if col_idx < len(r):
                num = to_float(r[col_idx])
                if num is not None:
                    vals.append((r_idx, num))
        if vals:
            numeric_cols[col_name] = vals

    notes = []
    current_metrics = {}

    # Row-level percentage share for the first numeric column when there are multiple rows
    first_num_col = next(iter(numeric_cols), None)
    if first_num_col and len(rows) > 1:
        col_idx = headers.index(first_num_col)
        pairs = [(i, to_float(r[col_idx])) for i, r in enumerate(rows)]
        valid_pairs = [(i, v) for i, v in pairs if v is not None]
        total = sum(v for _, v in valid_pairs)
        label_col = headers[0] if headers[0] != first_num_col else (headers[1] if len(headers) > 1 else None)

        if total != 0:
            parts = []
            for i, v in valid_pairs:
                pct = (v / total) * 100.0
                row_label = rows[i][0] if label_col else f"row_{i+1}"
                current_metrics[f"{first_num_col}::{row_label}"] = v
                parts.append(f"{row_label}: {v:g} ({pct:.1f}% of {first_num_col} total {total:g})")
            notes.append("Share % -> " + " | ".join(parts))

    # Store all numeric cells and compute % change against previous run snapshot
    prev_q = prev_snapshot.get(str(q_num), {})
    changes = []

    for r_idx, r in enumerate(rows):
        row_key_base = " | ".join(r[: min(2, len(r))]) or f"row_{r_idx}"
        for c_idx, h in enumerate(headers):
            if c_idx >= len(r):
                continue
            num = to_float(r[c_idx])
            if num is None:
                continue
            metric_key = f"{row_key_base} [{h}]"
            current_metrics[metric_key] = num

            if metric_key in prev_q:
                old_val = prev_q[metric_key]
                if old_val == 0 and num == 0:
                    pct_change_str = "0.0%"
                elif old_val == 0:
                    pct_change_str = "NEW (from 0)"
                else:
                    pct_change = ((num - old_val) / abs(old_val)) * 100.0
                    sign = "+" if pct_change > 0 else ""
                    pct_change_str = f"{sign}{pct_change:.1f}%"
                changes.append(f"{metric_key}: {old_val:g} -> {num:g} ({pct_change_str})")

    if changes:
        notes.append("Change vs last run -> " + " | ".join(changes))
    elif prev_q:
        notes.append("Change vs last run -> No prior matching numeric metrics to compare")
    else:
        notes.append("Change vs last run -> Baseline recorded (run again after new data loads to see % change)")

    return notes, current_metrics


def main():
    set_a_env = os.environ.copy()
    if os.path.exists(".env"):
        with open(".env", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                set_a_env[k.strip()] = v.strip().strip('"').strip("'")

    if set_a_env.get("MYSQL_PASSWORD"):
        set_a_env["MYSQL_PWD"] = set_a_env["MYSQL_PASSWORD"]

    base_cmd = [
        "mysql",
        "--table",
        "-h", set_a_env.get("MYSQL_HOST", "127.0.0.1"),
        "-P", set_a_env.get("MYSQL_PORT", "3306"),
        "-u", set_a_env.get("MYSQL_USER", "root"),
        set_a_env.get("MYSQL_DB", "project18_bio"),
    ]

    prev_snapshot = {}
    if os.path.exists(SNAPSHOT_FILE):
        try:
            with open(SNAPSHOT_FILE, encoding="utf-8") as f:
                prev_snapshot = json.load(f).get("queries", {})
        except Exception:
            prev_snapshot = {}

    with open("05_queries.sql", encoding="utf-8") as f:
        sql_text = f.read()

    blocks = [q.strip() for q in sql_text.split(";") if q.strip()]
    new_snapshot = {}
    q_num = 0

    for block in blocks:
        lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
        comments = [re.sub(r"^--+\s*", "", ln) for ln in lines if ln.startswith("--")]
        sql_only = "\n".join(ln for ln in lines if not ln.startswith("--")).strip()
        if not sql_only:
            continue

        q_num += 1
        title = comments[-1] if comments else f"Query {q_num}"

        proc = subprocess.run(
            base_cmd,
            input=sql_only + ";\n",
            text=True,
            capture_output=True,
            env=set_a_env,
        )

        print("\n" + "=" * 92)
        print(f"{title}")
        print("=" * 92)

        if proc.returncode != 0:
            print("ERROR:", proc.stderr.strip())
            continue

        stdout = proc.stdout.strip()
        if not stdout:
            print("(0 rows returned)")
            continue

        print(stdout)
        headers, rows = parse_mysql_table(stdout)
        notes, q_metrics = compute_dynamic_stats(q_num, headers, rows, prev_snapshot)
        new_snapshot[str(q_num)] = q_metrics

        for note in notes:
            print(note)

    with open(SNAPSHOT_FILE, "w", encoding="utf-8") as f:
        json.dump(
            {
                "updated_at": datetime.now(timezone.utc).isoformat(),
                "queries": new_snapshot,
            },
            f,
            indent=2,
        )


if __name__ == "__main__":
    main()
