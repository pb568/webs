#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
umask 077
export ANTHROPIC_API_KEY="${ANTHROPIC_API_KEY:-${claudeapikey:-}}"
export RUNPOD_API_KEY="${RUNPOD_API_KEY:-${runpodapikey:-}}"
export DATA_DIR="${DATA_DIR:-/workspace/studio-data}"
export STUDIO_MODELS="${STUDIO_MODELS:-$DATA_DIR/models}"
export PLANNER_MODEL="${PLANNER_MODEL:-claude-sonnet-4-6}"
for name in ANTHROPIC_API_KEY RUNPOD_API_KEY SERVICE_TOKEN; do
  value="${!name:-}"
  if [[ -z "$value" || "$value" == *'{{'* ]]; then
    echo "Missing secret: $name" >&2
    exit 1
  fi
done
unset value claudeapikey runpodapikey
if [[ "${#SERVICE_TOKEN}" -lt 32 ]]; then
  echo "Use a randomly generated website token of at least 32 characters." >&2
  exit 1
fi
mkdir -p "$DATA_DIR" "$STUDIO_MODELS"
sha256sum --check --quiet bundles.sha256
if [[ ! -d studio/kit/assets ]]; then
  tar -xzf studio/assets.tgz -C studio
fi
if [[ "${1:-}" == --check ]]; then
  echo "Configuration and asset checks passed. No API calls made."
  exit 0
fi
exec python3 -m gunicorn --bind 0.0.0.0:8080 --workers 1 --threads 4 --timeout 180 service:app
