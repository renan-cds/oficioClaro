#!/usr/bin/env bash
# Bootstrap produção R$0 — Oracle BR ou Ubuntu 22.04+ (docs/infra-decisao.md)
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
REPO_URL="${OFICIO_REPO:-https://github.com/renan-cds/oficioClaro.git}"

export OFICIO_CLARO_AUTO_LLM="${OFICIO_CLARO_AUTO_LLM:-0}"

run_app_setup() {
  cd "$ROOT"
  python3 -m venv .venv
  .venv/bin/pip install -q --upgrade pip
  .venv/bin/pip install -q -r requirements.txt
  python scripts/run_pipeline.py --use-fixtures --skip-discovery --demo-static-export || true
  if [ -x scripts/smoke_api.sh ]; then
    scripts/smoke_api.sh http://127.0.0.1:8000 || true
  fi
}

if [ "$(id -u)" -eq 0 ]; then
  if ! id oficio &>/dev/null; then
    useradd -m -s /bin/bash oficio || true
  fi
  if [ ! -d "$ROOT/.git" ]; then
    git clone "$REPO_URL" "$ROOT"
  fi
  chown -R oficio:oficio "$ROOT"
  sudo -u oficio bash "$ROOT/scripts/production_bootstrap.sh"
  cp "$ROOT/deploy/oficio-claro-api.service" /etc/systemd/system/
  cp "$ROOT/deploy/nginx-oficioclaro.conf" /etc/nginx/sites-available/oficioclaro
  sed -i 's/server_name oficioclaro.example.com;/server_name _;/' /etc/nginx/sites-available/oficioclaro
  ln -sf /etc/nginx/sites-available/oficioclaro /etc/nginx/sites-enabled/oficioclaro
  rm -f /etc/nginx/sites-enabled/default
  systemctl daemon-reload
  systemctl enable --now oficio-claro-api
  nginx -t
  systemctl reload nginx
  echo "Bootstrap root concluído: $ROOT"
  exit 0
fi

run_app_setup
echo "Bootstrap app concluído: $ROOT"