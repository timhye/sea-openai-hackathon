#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"

"$ROOT/tools/sourcegraph/mirror-current-repo.sh"
"$ROOT/tools/sourcegraph/scip-python.sh" all
"$ROOT/tools/sourcegraph/check-index.sh"
