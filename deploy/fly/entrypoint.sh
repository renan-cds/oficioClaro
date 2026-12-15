#!/bin/bash
set -euo pipefail
DATA="${OFICIO_DATA_DIR:-/data}"
mkdir -p "$DATA/raw" "$DATA/index" "$DATA/extracted" "$DATA/processed"

if [ ! -f "$DATA/index/oficio_claro.db" ] && [ -n "${OFICIO_DB_URL:-}" ]; then
  echo "Baixando índice a partir de OFICIO_DB_URL…"
  /usr/local/bin/python - <<'PY' || echo "Aviso: falha ao baixar OFICIO_DB_URL; usando índice embutido."
import os
import sys
import time
import urllib.request
import zlib

url = os.environ["OFICIO_DB_URL"].strip()
data_dir = os.environ.get("OFICIO_DATA_DIR", "/data")
dest = os.path.join(data_dir, "index", "oficio_claro.db")
tmp = dest + ".tmp"

last_exc = None
for attempt in range(1, 5):
    try:
        if os.path.exists(tmp):
            os.remove(tmp)
        t0 = time.monotonic()
        req = urllib.request.Request(url, headers={"User-Agent": "OficioClaro/1.0"})
        with urllib.request.urlopen(req, timeout=300) as resp:
            is_gz = url.endswith(".gz") or resp.headers.get("Content-Encoding") == "gzip"
            decomp = zlib.decompressobj(16 + zlib.MAX_WBITS) if is_gz else None
            total = 0
            with open(tmp, "wb") as out:
                while True:
                    chunk = resp.read(2 * 1024 * 1024)
                    if not chunk:
                        break
                    data = decomp.decompress(chunk) if decomp is not None else chunk
                    if data:
                        out.write(data)
                        total += len(data)
                if decomp is not None:
                    tail = decomp.flush()
                    if tail:
                        out.write(tail)
                        total += len(tail)
        if total < 100_000:
            raise RuntimeError(f"Arquivo baixado pequeno demais ({total} bytes)")
        os.replace(tmp, dest)
        print(
            f"Índice baixado com sucesso na tentativa {attempt}: "
            f"{total / (1024 * 1024):.1f} MB em {time.monotonic() - t0:.1f}s",
            flush=True,
        )
        last_exc = None
        break
    except Exception as exc:
        last_exc = exc
        print(f"Tentativa {attempt}/4 falhou ao baixar OFICIO_DB_URL: {exc}", file=sys.stderr, flush=True)
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass
        if attempt < 4:
            time.sleep(3 * attempt)

if last_exc is not None:
    raise last_exc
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