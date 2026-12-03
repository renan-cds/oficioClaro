#!/usr/bin/env bash
# Smoke: busca + PDF espelhado (goldens em fixture/dev).
set -euo pipefail
BASE="${1:-http://127.0.0.1:8000}"
echo "Smoke em $BASE"

code_home=$(curl -s -o /dev/null -w "%{http_code}" "$BASE/")
test "$code_home" = "200" || { echo "FAIL / ($code_home)"; exit 1; }

resp=$(curl -s -X POST "$BASE/api/search" \
  -H "Content-Type: application/json" \
  -d '{"query":"Conselho Municipal de Saúde 17.052","fast":true,"use_llm":false,"limit":5}')
echo "$resp" | python3 -c "
import json,sys
d=json.load(sys.stdin)
cards=d.get('result_cards') or []
acts=d.get('acts') or []
n=len(cards) or len(acts)
assert n>0, 'sem resultados'
print('OK search:', d.get('status'), 'itens', n)
"

pdf_code=$(curl -s -o /dev/null -w "%{http_code}" "$BASE/api/pdf/dom_20170314_2803")
if [ "$pdf_code" = "200" ]; then
  head=$(curl -s "$BASE/api/pdf/dom_20170314_2803" | head -c 4)
  test "$head" = "%PDF" || { echo "FAIL pdf magic"; exit 1; }
  echo "OK pdf dom_20170314_2803"
else
  echo "SKIP pdf (HTTP $pdf_code) — espelhe data/raw na VPS"
fi

echo "Smoke concluído."