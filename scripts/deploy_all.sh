#!/usr/bin/env bash
# Implantação completa: pipeline → avaliação → etapa 2 (opcional) → export estático.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

if [[ ! -d .venv ]]; then
  python3 -m venv .venv
fi
# shellcheck disable=SC1091
source .venv/bin/activate
pip install -q -r requirements.txt

STAGE2="${OFICIO_CLARO_STAGE2:-auto}"
SKIP_DISCOVERY="${OFICIO_CLARO_SKIP_DISCOVERY:-0}"
DEMO_EXPORT=1

echo "== Etapa 1: download + índice =="
if python scripts/run_pipeline.py \
  ${SKIP_DISCOVERY:+--skip-discovery} \
  --demo-static-export 2>/dev/null; then
  echo "Pipeline oficial concluído com aceite."
  DEMO_EXPORT=0
else
  echo "Portal inacessível ou aceite pendente; fixtures + export demo."
  python scripts/run_pipeline.py --use-fixtures --skip-discovery --demo-static-export
fi

echo "== Avaliação (casos-ouro 2× + falhas) =="
python scripts/run_eval.py

if [[ "$STAGE2" == "1" ]] || { [[ "$STAGE2" == "auto" ]] && python -c "
import json, pathlib
p = pathlib.Path('data/processed/quality_report.json')
print('1' if p.exists() and json.loads(p.read_text()).get('acceptance') else '0')
" | grep -q 1; }; then
  echo "== Etapa 2: embeddings locais =="
  pip install -q -r requirements-embeddings.txt
  OFICIO_CLARO_STAGE2=1 python -c "
from backend.indexing.embeddings import build_vector_index
import json
print(json.dumps(build_vector_index(), indent=2))
"
else
  echo "Etapa 2 omitida (defina OFICIO_CLARO_STAGE2=1 para forçar demo com fixtures)."
fi

if [[ ! -f frontend/data/search_index.json ]]; then
  python scripts/export_static_index.py --demo
fi

echo "== Coleta DOM (opcional; rede local) =="
echo "   python scripts/harvest_dom.py --discover --from-year 2015 --to-year \$(date +%Y)"

echo "== Discovery (opcional) =="
if [[ "$SKIP_DISCOVERY" != "1" ]]; then
  python -c "from backend.ingestion.discovery import write_discovery_report; write_discovery_report()" || true
fi

cat <<EOF

Implantação local pronta.
  API completa:  ./scripts/ia_up.sh   ou   uvicorn backend.api.main:app --app-dir .
  Índice estático: frontend/data/search_index.json (demo=$DEMO_EXPORT)
  Relatórios:      data/processed/quality_report.json, eval_report.json
  GitHub Pages:    publique a pasta frontend/ (workflow .github/workflows/pages.yml)
EOF