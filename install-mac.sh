#!/bin/zsh
# Install Acorn's macOS login services and start them now (no reboot,
# no sudo). Safe to run again: it updates and reloads what changed.
#
#   ./install-mac.sh               Pocket Acorn starts at login (default)
#   ./install-mac.sh --no-login    install, but do not start at login
#
# Installs two user LaunchAgents in ~/Library/LaunchAgents:
#   com.nordkalla.acorn.pocket     Pocket Acorn quick capture
#   com.nordkalla.acorn.menubar    the menu bar controller
# Remove them again with ./uninstall-mac.sh (Acorn data is kept).

set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
PYTHON="$ROOT/.venv-mac/bin/python"
cd "$ROOT"

if [[ "$(uname)" != "Darwin" ]]; then
    echo "install-mac.sh is for macOS." >&2
    exit 1
fi

if [[ $EUID -eq 0 ]]; then
    echo "Run this as yourself, not with sudo." >&2
    exit 1
fi

echo "Installing Acorn for macOS..."

if [[ ! -x "$PYTHON" ]]; then
    BASE="$(command -v python3.13 || true)"
    if [[ -z "$BASE" ]]; then
        echo "Python 3.13 is required (brew install python@3.13)." >&2
        exit 1
    fi
    echo "Creating the Python environment (.venv-mac)..."
    "$BASE" -m venv "$ROOT/.venv-mac"
fi

if ! "$PYTHON" -c "import PySide6.QtWidgets, PySide6.QtSvg" 2>/dev/null; then
    echo "Installing dependencies..."
    "$PYTHON" -m pip install --quiet -r requirements-windows.txt
fi

"$PYTHON" -m py_compile \
    acorn.pyw acorn_library.py acorn_tasks.py acorn_draft.py \
    acorn_folders.py acorn_task_drag.py acorn_project_tasks.py \
    acorn_dashboard.py acorn_search.py acorn_embeddings.py \
    acorn_search_related.py acorn_search_ui.py acorn_pocket.py \
    acorn_pocket_queue.py acorn_pocket_platform.py \
    acorn_pocket_service.py acorn_pocket_menubar.py

chmod +x launch-mac.sh launch-pocket-mac.sh uninstall-mac.sh

"$PYTHON" acorn_pocket_service.py install "$@"

echo ""
echo "Acorn is ready. Look for the acorn in the menu bar."
