#!/usr/bin/env bash
# Rode no seu PC (gh com permissão de admin no repo renan-cds/oficioClaro).
set -euo pipefail
export PATH="${HOME}/.fly/bin:${PATH}"
APP="${FLY_APP:-oficio-claro-bauru}"
REPO="${GITHUB_REPO:-renan-cds/oficioClaro}"

flyctl auth whoami
echo "Gerando token de deploy para ${APP}…"
TOKEN="$(flyctl tokens create deploy -a "$APP" -x 175200h)"
gh secret set FLY_API_TOKEN --repo "$REPO" --body "$TOKEN"
echo "OK: secret FLY_API_TOKEN gravado em ${REPO}"
echo "Dispare um teste: gh workflow run fly-deploy.yml --repo ${REPO} --ref main"