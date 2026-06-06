#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
MIRRORS="$ROOT/.sourcegraph/local-repos"
NETWORK="${SOURCEGRAPH_DOCKER_NETWORK:-docker-compose_sourcegraph}"

if [[ ! -d "$MIRRORS" ]]; then
  echo "Missing local repo mirrors. Run tools/sourcegraph/mirror-current-repo.sh first." >&2
  exit 1
fi

if ! docker network inspect "$NETWORK" >/dev/null 2>&1; then
  echo "Missing Docker network '$NETWORK'. Start Sourcegraph first with tools/sourcegraph/compose.sh up -d." >&2
  exit 1
fi

docker run \
  --rm=true \
  --name sourcegraph-src-serve-git \
  --network "$NETWORK" \
  --network-alias src-serve-git \
  --volume "$MIRRORS:/data/repos:ro" \
  sourcegraph/src-cli:latest serve-git -addr :3434 /data/repos
