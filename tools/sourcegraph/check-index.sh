#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
REPO="${SOURCEGRAPH_REPO:-hackathons}"

python3 - "$ROOT" "$REPO" <<'PY'
import json
import os
import subprocess
import sys
import urllib.request
from pathlib import Path

root = Path(sys.argv[1])
repo = sys.argv[2]


def run_git(*args: str, git_dir: Path | None = None) -> str | None:
    cmd = ["git"]
    if git_dir is not None:
        cmd.extend([f"--git-dir={git_dir}"])
    cmd.extend(args)

    result = subprocess.run(cmd, cwd=root, text=True, capture_output=True)
    if result.returncode != 0:
        return None
    return result.stdout.strip()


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
    endpoint = os.environ.get("SRC_ENDPOINT", "http://localhost:7080").rstrip("/") + "/.api/graphql"
    token = os.environ.get("SRC_ACCESS_TOKEN")
    if not token:
        raise RuntimeError("Missing SRC_ACCESS_TOKEN. Export it or add it to .env.")

    request = urllib.request.Request(
        endpoint,
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={
            "Content-Type": "application/json",
            "Authorization": "token " + token,
        },
    )

    with urllib.request.urlopen(request, timeout=20) as response:
        return json.load(response)


load_dotenv_keys()

branch = run_git("branch", "--show-current") or "HEAD"
worktree_head = run_git("rev-parse", "HEAD")
dirty = subprocess.run(
    ["git", "diff", "--quiet"],
    cwd=root,
).returncode != 0 or subprocess.run(
    ["git", "diff", "--cached", "--quiet"],
    cwd=root,
).returncode != 0

mirror_dir = root / ".sourcegraph" / "local-repos" / f"{repo}.git"
mirror_branch_head = None
mirror_exists = mirror_dir.exists()
if mirror_exists:
    mirror_branch_head = run_git("rev-parse", f"refs/heads/{branch}", git_dir=mirror_dir)

repo_response = graphql(
    """
    query($name:String!,$rev:String!){
      repository(name:$name){
        id
        name
        commit(rev:$rev){oid abbreviatedOID}
      }
    }
    """,
    {"name": repo, "rev": branch},
)
if repo_response.get("errors"):
    print(json.dumps(repo_response, indent=2), file=sys.stderr)
    raise SystemExit(1)

repository = repo_response.get("data", {}).get("repository")
sourcegraph_commit = None
if repository and repository.get("commit"):
    sourcegraph_commit = repository["commit"]["oid"]

latest_precise = None
if repository:
    status_response = graphql(
        """
        query($repo:ID!){
          preciseIndexes(repo:$repo,first:1){
            totalCount
            nodes{
              inputCommit
              inputRoot
              inputIndexer
              state
              uploadedAt
              processingFinishedAt
              failure
              isLatestForRepo
            }
          }
        }
        """,
        {"repo": repository["id"]},
    )
    if status_response.get("errors"):
        print(json.dumps(status_response, indent=2), file=sys.stderr)
        raise SystemExit(1)
    nodes = status_response["data"]["preciseIndexes"]["nodes"]
    if nodes:
        latest_precise = nodes[0]

mirror_matches = mirror_branch_head == worktree_head
sourcegraph_matches = sourcegraph_commit == worktree_head
precise_matches = (
    latest_precise is not None
    and latest_precise["state"] == "COMPLETED"
    and latest_precise["inputCommit"] == worktree_head
    and latest_precise["failure"] is None
)

print(f"repo={repo}")
print(f"branch={branch}")
print(f"worktree_head={worktree_head[:12] if worktree_head else 'unknown'}")
print(f"worktree_dirty={str(dirty).lower()}")
print(f"mirror_branch_head={mirror_branch_head[:12] if mirror_branch_head else 'missing'}")
print(f"sourcegraph_branch_head={sourcegraph_commit[:12] if sourcegraph_commit else 'missing'}")

if latest_precise:
    print(
        "precise_index state={state} commit={commit} latest={latest} indexer={indexer} "
        "uploadedAt={uploaded} processingFinishedAt={finished} failure={failure}".format(
            state=latest_precise["state"],
            commit=latest_precise["inputCommit"][:12],
            latest=latest_precise["isLatestForRepo"],
            indexer=latest_precise["inputIndexer"],
            uploaded=latest_precise["uploadedAt"],
            finished=latest_precise["processingFinishedAt"],
            failure=latest_precise["failure"],
        )
    )
else:
    print("precise_index=missing")

print(f"mirror_matches_worktree={str(mirror_matches).lower()}")
print(f"sourcegraph_matches_worktree={str(sourcegraph_matches).lower()}")
print(f"precise_matches_worktree={str(precise_matches).lower()}")

if dirty:
    print("note=working tree has uncommitted changes; Sourcegraph only indexes committed refs")

if not (mirror_matches and sourcegraph_matches and precise_matches):
    raise SystemExit(2)
PY
