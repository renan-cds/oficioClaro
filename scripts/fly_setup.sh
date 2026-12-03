#!/usr/bin/env bash
# Provisionamento Fly (após flyctl auth login). Sem prompts interativos extras.
set -euo pipefail
export PATH="${HOME}/.fly/bin:${PATH}"
cd "$(dirname "$0")/.."
APP="${FLY_APP:-oficio-claro-bauru}"
REGION="${FLY_REGION:-gru}"
VOL="${FLY_VOLUME:-oficio_data}"

flyctl auth whoami

if ! flyctl apps list 2>/dev/null | grep -q "$APP"; then
  flyctl apps create "$APP" --org personal || flyctl apps create "$APP"
fi

if ! flyctl volumes list -a "$APP" 2>/dev/null | grep -q "$VOL"; then
  flyctl volumes create "$VOL" --region "$REGION" --size 5 -a "$APP" -y
fi

flyctl deploy --remote-only --ha=false -a "$APP"

echo "---"
echo "URL: https://${APP}.fly.dev"
echo "Smoke: ./scripts/smoke_api.sh https://${APP}.fly.dev"
echo "GitHub secret (opcional):"
flyctl tokens create deploy -a "$APP" -x 175200h