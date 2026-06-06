#!/usr/bin/env bash
#
# Install the repo's shared git hooks for the current clone.
#
# Git does not track .git/hooks/, so each teammate runs this once after cloning.
# We symlink each tracked hook into .git/hooks/ (least invasive: only the named
# hooks are added; any other local hooks keep working). Falls back to copying if
# symlinks are unavailable (e.g. some Windows-native setups).
#
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
SRC_HOOKS="$ROOT/tools/sourcegraph/hooks"
GIT_DIR="$(git -C "$ROOT" rev-parse --git-dir)"
DEST_HOOKS="$GIT_DIR/hooks"

mkdir -p "$DEST_HOOKS"

for hook_path in "$SRC_HOOKS"/*; do
  [[ -f "$hook_path" ]] || continue
  hook_name="$(basename "$hook_path")"
  dest="$DEST_HOOKS/$hook_name"
  chmod +x "$hook_path" 2>/dev/null || true

  rm -f "$dest"
  if ln -s "$hook_path" "$dest" 2>/dev/null; then
    echo "linked  $hook_name -> tools/sourcegraph/hooks/$hook_name"
  else
    cp "$hook_path" "$dest"
    chmod +x "$dest" 2>/dev/null || true
    echo "copied  $hook_name (symlink unavailable)"
  fi
done

echo "Done. Shared git hooks installed into $DEST_HOOKS."
