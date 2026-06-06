#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
NETWORK="${SOURCEGRAPH_DOCKER_NETWORK:-docker-compose_sourcegraph}"
REPO="${SOURCEGRAPH_REPO:-hackathons}"
COMMIT="${SOURCEGRAPH_COMMIT:-$(git -C "$ROOT" rev-parse HEAD)}"
PROJECT_NAME="${SCIP_PROJECT_NAME:-$REPO}"
PROJECT_VERSION="${SCIP_PROJECT_VERSION:-$COMMIT}"
UPLOAD_ROOT="${SCIP_UPLOAD_ROOT:-}"
OUTDIR="${SCIP_OUTDIR:-$ROOT/.sourcegraph/scip}"
INDEX_FILE="${SCIP_INDEX_FILE:-$OUTDIR/index.scip}"
PUBLIC_DOCKER_CONFIG="${SOURCEGRAPH_PUBLIC_DOCKER_CONFIG:-$ROOT/.sourcegraph/docker-public-config}"
ALLOW_DIRTY="${SCIP_ALLOW_DIRTY:-0}"

usage() {
  cat >&2 <<'USAGE'
Usage:
  tools/sourcegraph/scip-python.sh generate
  tools/sourcegraph/scip-python.sh upload
  tools/sourcegraph/scip-python.sh all

Environment overrides:
  SOURCEGRAPH_REPO        Sourcegraph repository name. Default: hackathons
  SOURCEGRAPH_COMMIT      Commit to associate with upload. Default: git HEAD
  SOURCEGRAPH_DOCKER_NETWORK
                          Docker network for local Sourcegraph. Default: docker-compose_sourcegraph
  SCIP_PROJECT_NAME       SCIP project name. Default: SOURCEGRAPH_REPO
  SCIP_PROJECT_VERSION    SCIP project version. Default: SOURCEGRAPH_COMMIT
  SCIP_UPLOAD_ROOT        Sourcegraph upload root. Default: empty repository root
  SCIP_OUTDIR             Output directory. Default: .sourcegraph/scip
  SCIP_INDEX_FILE         Index file path. Default: .sourcegraph/scip/index.scip
  SCIP_ALLOW_DIRTY        Set to 1 to index a dirty working tree anyway.
  SOURCEGRAPH_PUBLIC_DOCKER_CONFIG
                          Docker client config used for public image pulls.
                          Default: .sourcegraph/docker-public-config

Reads SRC_ACCESS_TOKEN from the environment. If missing, loads only
SRC_ACCESS_TOKEN from .env without printing it. Upload uses Sourcegraph's
internal Docker endpoint: http://sourcegraph-frontend-0:3080.
USAGE
}

trim() {
  local value="$1"
  value="${value#"${value%%[![:space:]]*}"}"
  value="${value%"${value##*[![:space:]]}"}"
  printf '%s' "$value"
}

maybe_unquote() {
  local value="$1"
  if [[ "$value" == \"*\" && "$value" == *\" ]]; then
    value="${value:1:${#value}-2}"
  elif [[ "$value" == \'*\' && "$value" == *\' ]]; then
    value="${value:1:${#value}-2}"
  fi
  printf '%s' "$value"
}

load_dotenv_token() {
  local dotenv="$ROOT/.env"
  local line key value

  [[ -f "$dotenv" ]] || return 0

  while IFS= read -r line || [[ -n "$line" ]]; do
    line="${line%$'\r'}"
    line="$(trim "$line")"
    [[ -z "$line" || "$line" == \#* || "$line" != *=* ]] && continue

    key="$(trim "${line%%=*}")"
    value="$(trim "${line#*=}")"
    key="${key#export }"
    value="$(maybe_unquote "$value")"

    if [[ "$key" == "SRC_ACCESS_TOKEN" && -z "${SRC_ACCESS_TOKEN:-}" ]]; then
      SRC_ACCESS_TOKEN="$value"
      export SRC_ACCESS_TOKEN
    fi
  done < "$dotenv"
}

docker_public() {
  mkdir -p "$PUBLIC_DOCKER_CONFIG"
  if [[ ! -f "$PUBLIC_DOCKER_CONFIG/config.json" ]]; then
    printf '{"auths":{}}\n' > "$PUBLIC_DOCKER_CONFIG/config.json"
  fi
  DOCKER_CONFIG="$PUBLIC_DOCKER_CONFIG" docker "$@"
}

ensure_clean_worktree() {
  if [[ "$ALLOW_DIRTY" == "1" ]]; then
    return 0
  fi

  if [[ -n "$(git -C "$ROOT" status --porcelain --untracked-files=all)" ]]; then
    echo "Refusing to generate/upload SCIP for a dirty working tree." >&2
    echo "Commit or stash changes first, or set SCIP_ALLOW_DIRTY=1 if you intentionally want to index uncommitted files." >&2
    exit 1
  fi
}

generate() {
  ensure_clean_worktree
  mkdir -p "$OUTDIR"

  docker_public run \
    --rm=true \
    --volume "$ROOT:/workspace" \
    --volume "$OUTDIR:/out" \
    --workdir /workspace \
    --env SCIP_PROJECT_NAME="$PROJECT_NAME" \
    --env SCIP_PROJECT_VERSION="$PROJECT_VERSION" \
    sourcegraph/scip-python:autoindex \
    bash -lc 'set -euo pipefail
      python -m pip install -r backend/requirements.txt
      rm -f index.scip
      scip-python index . --project-name "$SCIP_PROJECT_NAME" --project-version "$SCIP_PROJECT_VERSION"
      cp index.scip /out/index.scip
      rm -f index.scip
    '

  echo "Wrote $INDEX_FILE"
}

upload() {
  load_dotenv_token

  if [[ ! -f "$INDEX_FILE" ]]; then
    echo "Missing SCIP index: $INDEX_FILE. Run generate first." >&2
    exit 1
  fi

  if [[ -z "${SRC_ACCESS_TOKEN:-}" ]]; then
    echo "Missing SRC_ACCESS_TOKEN. Export it or add it to .env." >&2
    exit 1
  fi

  if ! docker network inspect "$NETWORK" >/dev/null 2>&1; then
    echo "Missing Docker network '$NETWORK'. Start Sourcegraph with tools/sourcegraph/compose.sh up -d." >&2
    exit 1
  fi

  docker_public run \
    --rm=true \
    --network "$NETWORK" \
    --volume "$ROOT:/workspace:ro" \
    --workdir /workspace \
    --env SRC_ENDPOINT="http://sourcegraph-frontend-0:3080" \
    --env SRC_ACCESS_TOKEN="$SRC_ACCESS_TOKEN" \
    sourcegraph/src-cli:latest \
    code-intel upload \
    -json \
    -repo="$REPO" \
    -commit="$COMMIT" \
    -root="$UPLOAD_ROOT" \
    -file="${INDEX_FILE#$ROOT/}"
}

case "${1:-}" in
  generate)
    generate
    ;;
  upload)
    upload
    ;;
  all)
    generate
    upload
    ;;
  -h|--help|"")
    usage
    ;;
  *)
    usage
    exit 1
    ;;
esac
