#!/usr/bin/env bash
set -euo pipefail

DB_PATH="${1:-./data/jivopolis.db}"
OUT_DIR="${2:-./backups}"
mkdir -p "$OUT_DIR"
STAMP="$(date -u +%Y%m%d_%H%M%S)"
DEST="$OUT_DIR/jivopolis_${STAMP}.db"

python3 - "$DB_PATH" "$DEST" <<'PY'
import sqlite3, sys
src = sqlite3.connect(sys.argv[1])
dst = sqlite3.connect(sys.argv[2])
src.backup(dst)
dst.close()
src.close()
print("Backup saved:", sys.argv[2])
PY
