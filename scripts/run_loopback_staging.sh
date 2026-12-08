#!/usr/bin/env bash
set -euo pipefail

if [ "$(id -u)" -ne 0 ]; then
    echo "Error: loopback staging tests must be run as root (e.g. sudo ./scripts/run_loopback_staging.sh)" >&2
    exit 1
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "${REPO_ROOT}"

.venv/bin/raol doctor
RAOL_RUN_STAGING=1 .venv/bin/pytest -v -s tests/integration/test_loopback_staging.py
