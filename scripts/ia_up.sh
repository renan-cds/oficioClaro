#!/usr/bin/env bash
# Sobe o Ofício Claro em modo IA: ambiente, índice e API.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

if [[ ! -d .venv ]]; then
  python3 -m venv .venv
fi
# shellcheck disable=SC1091
source .venv/bin/activate
pip install -q -r requirements.txt

if ! command -v ollama >/dev/null 2>&1; then
  echo "Ollama não encontrado. Instale: curl -fsSL https://ollama.com/install.sh | sudo sh"
else
  if ! curl -fsS http://127.0.0.1:11434/api/tags >/dev/null 2>&1; then
    nohup ollama serve >/tmp/ollama.log 2>&1 &
    sleep 3
  fi
  export OFICIO_CLARO_OLLAMA_MODEL="${OFICIO_CLARO_OLLAMA_MODEL:-tinyllama}"
  ollama pull "$OFICIO_CLARO_OLLAMA_MODEL" || ollama pull tinyllama || true
fi

if compgen -G "/home/ubuntu/.cursor/projects/workspace/uploads/do-*.pdf" >/dev/null 2>&1; then
  python scripts/import_official_pdfs.py /home/ubuntu/.cursor/projects/workspace/uploads/do-*.pdf || true
fi

if ! python scripts/run_pipeline.py --skip-download --skip-discovery 2>/dev/null; then
  if compgen -G "data/catalog/fetched_text/*.txt" >/dev/null; then
    python -c "from backend.ingestion.web_text_ingest import ingest_all_fetched; ingest_all_fetched()"
    python scripts/run_pipeline.py --skip-download --skip-discovery || true
  else
    echo "Download oficial falhou; usando fixtures para demonstração."
    python scripts/run_pipeline.py --use-fixtures --skip-discovery
  fi
fi

export OFICIO_CLARO_AUTO_LLM=1
echo "API em http://127.0.0.1:8000 (modo IA, validação de evidências ativa)"
exec uvicorn backend.api.main:app --reload --app-dir . --host 0.0.0.0 --port 8000