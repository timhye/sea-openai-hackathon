#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
DEST="$ROOT/.sourcegraph/deploy-sourcegraph-docker"
VERSION="${SOURCEGRAPH_VERSION:-v7.3.0}"

mkdir -p "$ROOT/.sourcegraph"

if [[ ! -d "$DEST/.git" ]]; then
  git clone https://github.com/sourcegraph/deploy-sourcegraph-docker.git "$DEST"
fi

git -C "$DEST" fetch --tags --quiet
git -C "$DEST" checkout "$VERSION"

cat <<EOF
Sourcegraph deployment checkout is ready:
  $DEST
  version: $VERSION

To start:
  cd "$DEST/docker-compose"
  docker compose up -d

Then open:
  http://localhost
EOF
