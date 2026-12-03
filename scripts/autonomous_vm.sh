#!/usr/bin/env bash
# Modo 100% autônomo na VM do agente (sem depender do PC do usuário).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

if [[ ! -d .venv ]]; then python3 -m venv .venv; fi
# shellcheck disable=SC1091
source .venv/bin/activate
pip install -q -r requirements.txt

UPLOAD_GLOB="/home/ubuntu/.cursor/projects/workspace/uploads/do-*.pdf"
if compgen -G "$UPLOAD_GLOB" >/dev/null; then
  python scripts/import_official_pdfs.py "$UPLOAD_GLOB" || true
fi

if [[ -f data/raw/dom_20230914_3745.pdf ]]; then
  python scripts/run_pipeline.py --skip-download --skip-discovery --demo-static-export || true
else
  python scripts/run_pipeline.py --use-fixtures --skip-discovery --demo-static-export
fi

# Textos capturados via WebFetch (pasta data/catalog/fetched_text)
if compgen -G "data/catalog/fetched_text/*.txt" >/dev/null; then
  python -c "from backend.ingestion.web_text_ingest import ingest_all_fetched; import json; print(json.dumps(ingest_all_fetched()))"
  python -c "
from backend.processing.chunker import process_extracted
from backend.indexing.database import build_index
import json
print(json.dumps({'chunk': process_extracted(), 'index': build_index()}))
"
fi

python scripts/ingest_listing_markdown.py data/catalog/html/*.md 2>/dev/null || true
python scripts/run_eval.py || true

if command -v ollama >/dev/null 2>&1; then
  export OFICIO_CLARO_AUTO_LLM=1
  export OFICIO_CLARO_OLLAMA_MODEL="${OFICIO_CLARO_OLLAMA_MODEL:-tinyllama}"
  if ! curl -fsS http://127.0.0.1:11434/api/tags >/dev/null 2>&1; then
    nohup ollama serve >/tmp/ollama.log 2>&1 &
    sleep 2
  fi
fi

echo "Autônomo pronto: uvicorn ou ./scripts/ia_up.sh"
echo "Para corpus extra: agente preenche data/catalog/fetched_text/*.txt via WebFetch do portal."