#!/usr/bin/env bash
# Reindexação em janelas curtas (Fly trial ~5 min). Rode na máquina com volume /data.
set -euo pipefail
cd /app
export OFICIO_DATA_DIR="${OFICIO_DATA_DIR:-/data}"
BATCH="${REINDEX_BATCH:-18}"
SOURCES="${OFICIO_DATA_DIR}/sources_merged.json"
LOG="${OFICIO_DATA_DIR}/reindex_incremental.log"

exec >>"$LOG" 2>&1
echo "=== reindex_incremental $(date -Is) batch=$BATCH INDEX_ONLY=${INDEX_ONLY:-0} SKIP_INDEX=${SKIP_INDEX:-0} ==="

_run_index() {
  echo ">> Chunk + índice (acumulado)"
  python <<'PY'
import sys

sys.path.insert(0, "/app")
from backend.processing.chunker import process_extracted
from backend.indexing.database import build_index
from backend.ingestion.quality_report import write_quality_report

print("chunk", process_extracted())
print("index", build_index())
print("quality", write_quality_report())
PY
}

if [ "${IDENTIFIERS_ONLY:-0}" = "1" ]; then
  echo ">> Só tabela identifiers (sem rechunk)"
  python scripts/refresh_identifiers_index.py
  echo "=== fim identifiers $(date -Is) ==="
  exit 0
fi

if [ "${INDEX_ONLY:-0}" = "1" ]; then
  _run_index
  python -c "from pathlib import Path; print('extracted_files=', len(list(Path('${OFICIO_DATA_DIR}/extracted').glob('*.json'))))"
  echo "=== fim index $(date -Is) ==="
  exit 0
fi

python scripts/harvest_dom.py --write-merged-sources

python - "$BATCH" "$SOURCES" "${SKIP_LARGE_MB:-120}" <<'PY'
import json
import os
import sys
from pathlib import Path

batch = int(sys.argv[1])
sources_path = Path(sys.argv[2])
max_mb = int(sys.argv[3])
data = json.loads(sources_path.read_text(encoding="utf-8"))
if isinstance(data, list):
    items = data
elif isinstance(data, dict):
    items = data.get("documents") or data.get("sources") or []
else:
    items = []
raw = Path("/data/raw")
extracted = Path("/data/extracted")
skip_log = Path("/data/skipped_large_pdfs.json")
skip_ids: set[str] = set()
newly_skipped: list[str] = []
if skip_log.exists():
    raw_skip = json.loads(skip_log.read_text()).get("document_ids", [])
    for entry in raw_skip:
        if isinstance(entry, str):
            skip_ids.add(entry)
        elif isinstance(entry, dict) and entry.get("document_id"):
            skip_ids.add(entry["document_id"])
pending: list[tuple[int, str]] = []
for item in items:
    doc_id = item["document_id"]
    if doc_id in skip_ids:
        continue
    pdf = raw / item.get("filename", f"{doc_id}.pdf")
    ex = extracted / f"{doc_id}.json"
    if not pdf.exists() or ex.exists():
        continue
    size = pdf.stat().st_size
    if size > max_mb * 1024 * 1024:
        skip_ids.add(doc_id)
        newly_skipped.append(doc_id)
        continue
    pending.append((size, doc_id))
pending.sort(key=lambda t: t[0])
ids = [doc_id for _, doc_id in pending[:batch]]
Path("/tmp/reindex_batch_ids.json").write_text(json.dumps(ids), encoding="utf-8")
if newly_skipped:
    skip_log.write_text(
        json.dumps({"document_ids": sorted(skip_ids)}, indent=2) + "\n",
        encoding="utf-8",
    )
print(
    json.dumps(
        {
            "pending_total": len(pending),
            "skipped_large": len(skip_ids),
            "this_batch": len(ids),
        },
        ensure_ascii=False,
    )
)
PY

COUNT=$(python -c "import json; print(len(json.load(open('/tmp/reindex_batch_ids.json'))))")
if [ "$COUNT" = "0" ]; then
  echo ">> Nada pendente de extração; pipeline completo"
  python scripts/run_pipeline.py --skip-download --skip-discovery --sources "$SOURCES"
  python -c "import json; from pathlib import Path; q=json.loads(Path('${OFICIO_DATA_DIR}/processed/quality_report.json').read_text()); print('indexed', len(q.get('indexed_document_ids',[])), 'acceptance', q.get('acceptance'))"
  echo "=== fim completo $(date -Is) ==="
  exit 0
fi

echo ">> Extraindo lote de $COUNT PDFs"
python <<'PY'
import json
import sys
from pathlib import Path

sys.path.insert(0, "/app")
from backend.ingestion.metadata import load_sources
from backend.ingestion.pdf_extractor import extract_pdf
from backend.ingestion.downloader import load_manifest
from backend.paths import RAW_DIR, EXTRACTED_DIR

ids = set(json.loads(Path("/tmp/reindex_batch_ids.json").read_text()))
sources_path = Path("/data/sources_merged.json")
manifest = load_manifest(RAW_DIR)
EXTRACTED_DIR.mkdir(parents=True, exist_ok=True)
done = 0
for source in load_sources(sources_path):
    if source.document_id not in ids:
        continue
    pdf_path = RAW_DIR / source.filename
    recorded = manifest.get("documents", {}).get(source.document_id, {})
    document = extract_pdf(pdf_path, source, sha256=recorded.get("sha256"))
    out_path = EXTRACTED_DIR / f"{source.document_id}.json"
    out_path.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    done += 1
print(json.dumps({"extracted_in_batch": done}))
PY

if [ "${SKIP_INDEX:-0}" != "1" ]; then
  _run_index
else
  echo ">> Índice adiado (SKIP_INDEX=1)"
fi

python -c "from pathlib import Path; print('extracted_files=', len(list(Path('${OFICIO_DATA_DIR}/extracted').glob('*.json'))))"
echo "=== fim lote $(date -Is) ==="
