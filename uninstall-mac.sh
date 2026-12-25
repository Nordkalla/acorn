#!/bin/zsh
# Remove Acorn's macOS login services: the Pocket Acorn and menu bar
# controller LaunchAgents. Notes, tasks, queued captures, settings,
# logs and the Python environment are all kept.

set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
PYTHON="$ROOT/.venv-mac/bin/python"
cd "$ROOT"

if [[ -x "$PYTHON" ]]; then
    "$PYTHON" acorn_pocket_service.py uninstall
else
    # No Python environment: remove the agents by hand.
    for label in com.nordkalla.acorn.menubar com.nordkalla.acorn.pocket; do
        launchctl bootout "gui/$(id -u)/$label" 2>/dev/null || true
        rm -f "$HOME/Library/LaunchAgents/$label.plist"
        echo "Removed $label"
    done
fi

echo ""
echo "Acorn's login services are removed. Your Acorn data is untouched."
echo "Reinstall any time with ./install-mac.sh"
