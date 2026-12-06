#!/usr/bin/env bash
# One command for the reviewer: lint, types, tests, schema freshness and the evaluation run.
set -euo pipefail
cd "$(dirname "$0")/.."

python3 -m ruff check .
python3 -m mypy .
python3 -m pytest
python3 scripts/export_schema.py --check
python3 scripts/prompt_contract.py --check
python3 eval/run_eval.py
