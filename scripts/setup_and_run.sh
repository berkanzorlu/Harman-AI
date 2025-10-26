#!/usr/bin/env bash
# Author: Harman AI Scaffold Generator
# Purpose: Provide a one-step helper to set up a Python virtual environment, install dependencies,
#          and execute the project's smoke tests.
# TODO: Expand to include building UI and service components once their toolchains are integrated.

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VENV_DIR="${REPO_ROOT}/.venv"
PYTHON_BIN="${PYTHON:-python3}"

function require_command() {
    local cmd=$1
    if ! command -v "$cmd" >/dev/null 2>&1; then
        echo "[ERROR] Required command '$cmd' was not found in PATH." >&2
        exit 1
    fi
}

function ensure_python_version() {
    local version_output
    version_output=$("$PYTHON_BIN" -c 'import sys; print("{}.{}".format(sys.version_info.major, sys.version_info.minor))')
    local major=${version_output%%.*}
    local minor=${version_output##*.}
    if (( major < 3 || (major == 3 && minor < 10) )); then
        echo "[ERROR] Python 3.10 or higher is required. Detected version: ${version_output}." >&2
        exit 1
    fi
}

function create_virtualenv() {
    if [[ ! -d "$VENV_DIR" ]]; then
        echo "[INFO] Creating virtual environment at $VENV_DIR"
        "$PYTHON_BIN" -m venv "$VENV_DIR"
    else
        echo "[INFO] Reusing existing virtual environment at $VENV_DIR"
    fi
}

function activate_virtualenv() {
    # shellcheck source=/dev/null
    source "$VENV_DIR/bin/activate"
}

function install_dependencies() {
    local requirements_file="$REPO_ROOT/requirements.txt"
    if [[ -f "$requirements_file" ]]; then
        echo "[INFO] Installing dependencies from requirements.txt"
        pip install --upgrade pip
        pip install -r "$requirements_file"
    else
        echo "[WARN] No requirements.txt found. Skipping dependency installation."
    fi
}

function run_checks() {
    echo "[INFO] Running smoke tests"
    python -m pytest
}

require_command "$PYTHON_BIN"
ensure_python_version
create_virtualenv
activate_virtualenv
install_dependencies
run_checks

echo "[INFO] Harman AI Supreme scaffold setup complete."
