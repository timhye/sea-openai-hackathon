#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"

usage() {
  cat >&2 <<'USAGE'
Usage:
  tools/sourcegraph/search.sh '<sourcegraph-search-query>'

Examples:
  tools/sourcegraph/search.sh 'ResearchOutput count:20'
  tools/sourcegraph/search.sh 'repo:hackathons map_results_node count:20'

Reads SRC_ENDPOINT and SRC_ACCESS_TOKEN from the environment. If either is
missing, loads only those two keys from .env without printing their values.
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

load_dotenv_sourcegraph_keys() {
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

    case "$key" in
      SRC_ENDPOINT)
        if [[ -z "${SRC_ENDPOINT:-}" ]]; then
          SRC_ENDPOINT="$value"
          export SRC_ENDPOINT
        fi
        ;;
      SRC_ACCESS_TOKEN)
        if [[ -z "${SRC_ACCESS_TOKEN:-}" ]]; then
          SRC_ACCESS_TOKEN="$value"
          export SRC_ACCESS_TOKEN
        fi
        ;;
    esac
  done < "$dotenv"
}

json_escape() {
  local value="$1"
  value="${value//\\/\\\\}"
  value="${value//\"/\\\"}"
  value="${value//$'\n'/\\n}"
  value="${value//$'\r'/\\r}"
  value="${value//$'\t'/\\t}"
  printf '%s' "$value"
}

if [[ "${1:-}" == "-h" || "${1:-}" == "--help" || "$#" -lt 1 ]]; then
  usage
  exit 0
fi

load_dotenv_sourcegraph_keys

if [[ -z "${SRC_ENDPOINT:-}" || -z "${SRC_ACCESS_TOKEN:-}" ]]; then
  echo "Missing SRC_ENDPOINT or SRC_ACCESS_TOKEN. Export them or add them to .env." >&2
  exit 1
fi

QUERY="$*"
GRAPHQL_QUERY='query Search($query: String!) {
  search(query: $query) {
    results {
      matchCount
      limitHit
      results {
        __typename
        ... on FileMatch {
          repository { name }
          file { path url }
          lineMatches { lineNumber preview }
        }
        ... on Repository {
          name
          url
        }
      }
    }
  }
}'

endpoint="${SRC_ENDPOINT%/}/.api/graphql"
payload='{"query":"'"$(json_escape "$GRAPHQL_QUERY")"'","variables":{"query":"'"$(json_escape "$QUERY")"'"}}'

curl -fsS \
  -H "Authorization: token ${SRC_ACCESS_TOKEN}" \
  -H "Content-Type: application/json" \
  --data "$payload" \
  "$endpoint"
