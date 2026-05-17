#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

python3.12 -m venv "$ROOT_DIR/vendor/xhs-downloader/.venv"
"$ROOT_DIR/vendor/xhs-downloader/.venv/bin/pip" install -r "$ROOT_DIR/vendor/xhs-downloader/requirements.txt"

python3.12 -m venv "$ROOT_DIR/vendor/douk-downloader/.venv"
"$ROOT_DIR/vendor/douk-downloader/.venv/bin/pip" install -r "$ROOT_DIR/vendor/douk-downloader/requirements.txt"

echo "Downloader environments are ready."

