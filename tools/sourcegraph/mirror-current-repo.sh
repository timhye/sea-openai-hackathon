#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
MIRRORS="$ROOT/.sourcegraph/local-repos"
DEST="$MIRRORS/hackathons.git"

mkdir -p "$MIRRORS"

if [[ ! -d "$DEST" ]]; then
  git clone --mirror "$ROOT" "$DEST"
else
  git -C "$DEST" remote update --prune
fi

cat <<EOF
Bare mirror is ready:
  $DEST

This mirror reflects committed git refs, not uncommitted working-tree changes.
EOF
