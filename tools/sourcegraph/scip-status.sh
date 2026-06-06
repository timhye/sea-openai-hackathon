#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
REPO="${SOURCEGRAPH_REPO:-hackathons}"

python3 - "$ROOT" "$REPO" <<'PY'
import json
import os
import sys
import urllib.request
from pathlib import Path

root = Path(sys.argv[1])
repo = sys.argv[2]


def load_dotenv_keys() -> None:
    dotenv = root / ".env"
    if not dotenv.exists():
        return

    for raw in dotenv.read_text().splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue

        key, value = line.split("=", 1)
        key = key.strip().removeprefix("export ").strip()
        value = value.strip().strip('"').strip("'")

        if key in {"SRC_ENDPOINT", "SRC_ACCESS_TOKEN"} and not os.environ.get(key):
            os.environ[key] = value


def graphql(query: str, variables: dict) -> dict:
    endpoint = os.environ["SRC_ENDPOINT"].rstrip("/") + "/.api/graphql"
    request = urllib.request.Request(
        endpoint,
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={
            "Content-Type": "application/json",
            "Authorization": "token " + os.environ["SRC_ACCESS_TOKEN"],
        },
    )

    with urllib.request.urlopen(request, timeout=20) as response:
        return json.load(response)


load_dotenv_keys()

missing = [key for key in ("SRC_ENDPOINT", "SRC_ACCESS_TOKEN") if not os.environ.get(key)]
if missing:
    print(f"Missing {', '.join(missing)}. Export them or add them to .env.", file=sys.stderr)
    raise SystemExit(1)

repo_response = graphql(
    "query($name:String!){repository(name:$name){id name url}}",
    {"name": repo},
)

if repo_response.get("errors"):
    print(json.dumps(repo_response, indent=2), file=sys.stderr)
    raise SystemExit(1)

repository = repo_response.get("data", {}).get("repository")
if not repository:
    print(f"Repository not found in Sourcegraph: {repo}", file=sys.stderr)
    raise SystemExit(1)

status_response = graphql(
    """
    query($repo:ID!){
      preciseIndexes(repo:$repo,first:10){
        totalCount
        nodes{
          inputCommit
          inputRoot
          inputIndexer
          state
          uploadedAt
          processingStartedAt
          processingFinishedAt
          failure
          placeInQueue
          shouldReindex
          isLatestForRepo
          indexer{name url}
        }
      }
    }
    """,
    {"repo": repository["id"]},
)

if status_response.get("errors"):
    print(json.dumps(status_response, indent=2), file=sys.stderr)
    raise SystemExit(1)

indexes = status_response["data"]["preciseIndexes"]
print(f"repo={repository['name']} totalCount={indexes['totalCount']}")
for index in indexes["nodes"]:
    print(
        "state={state} latest={latest} commit={commit} root={root} indexer={indexer} "
        "uploadedAt={uploaded} processingFinishedAt={finished} failure={failure}".format(
            state=index["state"],
            latest=index["isLatestForRepo"],
            commit=index["inputCommit"][:12],
            root=index["inputRoot"] or ".",
            indexer=index["inputIndexer"],
            uploaded=index["uploadedAt"],
            finished=index["processingFinishedAt"],
            failure=index["failure"],
        )
    )
PY
