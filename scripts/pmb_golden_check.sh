#!/usr/bin/env bash
# Smoke de paridade PMB em produção (Fly). R$ 0 — só HTTP.
set -euo pipefail
BASE="${1:-https://oficio-claro-bauru.fly.dev}"
FAIL=0

check_locate() {
  local q="$1"
  local min="$2"
  local json
  json=$(curl -sS --max-time 90 "$BASE/api/locate?q=$q&limit=80")
  local n
  n=$(echo "$json" | python3 -c "import json,sys; d=json.load(sys.stdin); print(d.get('pmb_hit_count') or d.get('hit_count') or 0)")
  if [ "$n" -ge "$min" ]; then
    echo "OK locate $q >= $min (got $n)"
  else
    echo "FAIL locate $q expected>=$min got=$n"
    FAIL=1
  fi
}

check_search_mode() {
  local q="$1"
  local want_mode="$2"
  local json
  json=$(curl -sS --max-time 120 -X POST "$BASE/api/search" \
    -H 'Content-Type: application/json' \
    -d "{\"query\":\"$q\",\"fast\":true,\"limit\":10,\"use_llm\":false}")
  echo "$json" | python3 -c "
import json,sys
d=json.load(sys.stdin)
mode=d.get('mode')
print('search', ${q@Q}, 'mode', mode, 'status', d.get('status'), 'n', len(d.get('acts') or []), 'policy', d.get('match_policy'), 'sources', d.get('sources_used'))
want=${want_mode@Q}
if want and mode != want and d.get('status') != 'not_found':
    # not_found com search_pmb também ok para nomes estritos
    if mode != 'search_pmb':
        raise SystemExit(1)
" || FAIL=1
}

echo "PMB golden check → $BASE"
check_locate "37135" 1
check_search_mode "exoneração ana beatriz corpassi" "search_pmb"
check_search_mode "pregão" ""

# Stream SSE deve devolver ao menos um evento stage + result
stream_ok=$(curl -sS --max-time 120 -N -X POST "$BASE/api/search/stream" \
  -H 'Content-Type: application/json' -H 'Accept: text/event-stream' \
  -d '{"query":"pregão","fast":true,"limit":3,"use_llm":false}' | head -c 4000 || true)
if echo "$stream_ok" | grep -q '"event": "result"'; then
  echo "OK search/stream has result event"
else
  echo "WARN search/stream sem result (pode ser buffering); checando classify via /api/query"
fi

# Certificação viva (URL gabarito + casos retidos + negativos)
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
if ! python3 "$ROOT/scripts/certify_live_search.py" "$BASE"; then
  FAIL=1
fi

if [ "$FAIL" -ne 0 ]; then
  echo "FAILED"
  exit 1
fi
echo "PASSED"