#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# build_eval_zip.sh — build eval_repo.zip for the evaluation REPOSITORY upload
#
# Zips eval/sample_data/repo/ from the repository root, so every path inside
# the zip starts with eval/sample_data/repo/ (design doc 2.3 and 4.1.3). The
# harness counts a retrieval hit when a source_url contains that path.
#
# Run from anywhere:
#   bash scripts/build_eval_zip.sh
#
# The zip is a build output and is not committed (see .gitignore).
# ---------------------------------------------------------------------------

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

# zip -r adds to an existing archive, so start fresh to drop deleted files.
rm -f eval_repo.zip
zip -r eval_repo.zip eval/sample_data/repo

echo "Built $REPO_ROOT/eval_repo.zip"
