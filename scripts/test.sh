#!/bin/bash
set -euo pipefail
cd -- "$(dirname -- "$0")/.."
sh -n .githooks/pre-push
for script in scripts/*.sh; do
  bash -n "$script"
done
python3 -B -m unittest discover -s scripts/tests
python3 -B -m unittest discover -s optional/issue-queue/tests
