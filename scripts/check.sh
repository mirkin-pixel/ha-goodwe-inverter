#!/usr/bin/env sh
# Runs ruff, mypy and the tests, as CI does.
set -e

cd "$(dirname "$0")/.."

echo "== ruff =="
ruff check .
ruff format --check .

echo "== mypy =="
mypy

echo "== pytest =="
pytest --cov --cov-report=term-missing
