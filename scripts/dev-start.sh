#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

echo "[galaxy-core] init"
cd "$ROOT"
python -m coretool.cli init

echo "[galaxy-core] start django: http://127.0.0.1:8000"
python -m coretool.cli start
