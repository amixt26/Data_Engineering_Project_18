#!/usr/bin/env bash
<<<<<<< HEAD
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$PROJECT_DIR"

if [ -f ".env" ]; then
  set -a
  source .env
  set +a
fi

HDFS_BASE="${HDFS_BASE:-/user/hadoop/project18/raw}"
MYSQL_HOST="${MYSQL_HOST:-127.0.0.1}"
MYSQL_PORT="${MYSQL_PORT:-3306}"
MYSQL_USER="${MYSQL_USER:-root}"
MYSQL_PASSWORD="${MYSQL_PASSWORD:-}"
MYSQL_DB="${MYSQL_DB:-project18_bio}"

echo "[02_setup] Creating local directories..."
mkdir -p staging lib

echo "[02_setup] Setting up isolated virtual environment (.venv)..."
if [ ! -d ".venv" ]; then
  if ! python3 -m venv .venv 2>/dev/null; then
    rm -rf .venv
    python3 -m venv --without-pip .venv
    .venv/bin/python3 -m ensurepip --upgrade --default-pip 2>/dev/null || {
      curl -sS https://bootstrap.pypa.io/get-pip.py -o /tmp/get-pip.py
      .venv/bin/python3 /tmp/get-pip.py
      rm -f /tmp/get-pip.py
    }
  fi
fi
source .venv/bin/activate
export PLAYWRIGHT_BROWSERS_PATH="$PROJECT_DIR/.venv/ms-playwright"
python -m pip install --upgrade pip
pip install -r 01_requirements.txt
if [ -f "requirements.txt" ]; then
  pip install -r requirements.txt
fi

echo "[02_setup] Installing Playwright Chromium inside .venv..."
playwright install chromium

echo "[02_setup] Ensuring HDFS base directory exists: ${HDFS_BASE}"
if command -v hdfs >/dev/null 2>&1; then
  hdfs dfs -mkdir -p "$HDFS_BASE"
else
  echo "[02_setup][WARN] 'hdfs' CLI not in PATH yet; start Hadoop/VM or set PATH before running 04_pipeline.py."
fi

echo "[02_setup] Applying schema 03_schema.sql to MySQL (${MYSQL_DB})..."
if command -v mysql >/dev/null 2>&1; then
  if [ -n "$MYSQL_PASSWORD" ]; then
    MYSQL_PWD="$MYSQL_PASSWORD" mysql -h "$MYSQL_HOST" -P "$MYSQL_PORT" -u "$MYSQL_USER" \
      -e "CREATE DATABASE IF NOT EXISTS \`${MYSQL_DB}\` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"
    MYSQL_PWD="$MYSQL_PASSWORD" mysql -h "$MYSQL_HOST" -P "$MYSQL_PORT" -u "$MYSQL_USER" \
      "$MYSQL_DB" < 03_schema.sql
  else
    echo "[02_setup][WARN] MYSQL_PASSWORD not set in .env; run 03_schema.sql manually if schema is needed."
  fi
else
  echo "[02_setup][WARN] 'mysql' CLI not in PATH; run 03_schema.sql in your MySQL client."
fi

echo "[02_setup] Complete. Activate anytime with: source .venv/bin/activate"
=======
set -e

cd "$(dirname "$0")"

python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r 01_requirements.txt
playwright install chromium

DB_HOST="${DB_HOST:-127.0.0.1}"
DB_PORT="${DB_PORT:-3306}"
DB_USER="${DB_USER:-root}"
DB_PASSWORD="${DB_PASSWORD:-rootpassword}"

mysql -h "$DB_HOST" -P "$DB_PORT" -u "$DB_USER" -p"$DB_PASSWORD" < 03_schema_and_queries.sql
echo "Setup complete: .venv ready and 5 MySQL tables initialized."
>>>>>>> 4a8db7665b197928b5df36a81d9c9c3f1d3f4a21
