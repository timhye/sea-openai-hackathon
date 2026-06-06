#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
DEPLOY="$ROOT/.sourcegraph/deploy-sourcegraph-docker"

if [[ ! -d "$DEPLOY/docker-compose" ]]; then
  echo "Missing Sourcegraph deployment checkout. Run tools/sourcegraph/bootstrap.sh first." >&2
  exit 1
fi

cd "$DEPLOY"
docker compose \
  -f docker-compose/docker-compose.yaml \
  -f docker-compose/dev/docker-compose.yaml \
  -f "$ROOT/tools/sourcegraph/docker-compose.localhost.yaml" \
  "$@"
