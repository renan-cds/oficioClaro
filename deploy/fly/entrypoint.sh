#!/bin/bash
set -euo pipefail
DATA="${OFICIO_DATA_DIR:-/data}"
mkdir -p "$DATA/raw" "$DATA/index" "$DATA/extracted" "$DATA/processed"

if [ ! -f "$DATA/index/oficio_claro.db" ] && [ -n "${OFICIO_DB_URL:-}" ]; then
  echo "Baixando índice a partir de OFICIO_DB_URL…"
  /usr/local/bin/python - <<'PY' || echo "Aviso: falha ao baixar OFICIO_DB_URL; usando índice embutido."
import gzip
import os
import shutil
import urllib.request

url = os.environ["OFICIO_DB_URL"].strip()
data_dir = os.environ.get("OFICIO_DATA_DIR", "/data")
dest = os.path.join(data_dir, "index", "oficio_claro.db")
tmp = dest + ".tmp"
req = urllib.request.Request(url, headers={"User-Agent": "OficioClaro/1.0"})
with urllib.request.urlopen(req, timeout=300) as resp:
    if url.endswith(".gz") or resp.headers.get("Content-Encoding") == "gzip":
        with gzip.GzipFile(fileobj=resp) as gz, open(tmp, "wb") as out:
            shutil.copyfileobj(gz, out, length=1024 * 1024)
    else:
        with open(tmp, "wb") as out:
            shutil.copyfileobj(resp, out, length=1024 * 1024)
os.replace(tmp, dest)
PY
fi

if [ ! -f "$DATA/index/oficio_claro.db" ]; then
  echo "Inicializando volume vazio a partir do índice embutido…"
  cp -a /app/data/. "$DATA/" || true
  if [ ! -f "$DATA/index/oficio_claro.db" ]; then
    OFICIO_DATA_DIR=/app/data /usr/local/bin/python /app/scripts/run_pipeline.py \
      --use-fixtures --skip-discovery --demo-static-export || true
    cp -a /app/data/. "$DATA/"
  fi
fi

if [ -f "$DATA/index/oficio_claro.db" ]; then
  /usr/local/bin/python - <<'PY' || true
import os, sqlite3
db = os.path.join(os.environ.get("OFICIO_DATA_DIR", "/data"), "index", "oficio_claro.db")
conn = sqlite3.connect(db, timeout=60.0)
try:
    conn.execute("CREATE INDEX IF NOT EXISTS idx_chunks_doc_page ON chunks(document_id, page_number)")
    conn.commit()
finally:
    conn.close()
PY
fi

exec /usr/local/bin/uvicorn backend.api.main:app --host 0.0.0.0 --port "${PORT:-8080}"