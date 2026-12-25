#!/bin/zsh
# Start Pocket Acorn in the background (or reach the running one).
#   ./launch-pocket-mac.sh            start quietly
#   ./launch-pocket-mac.sh --show     open the capture window
#   ./launch-pocket-mac.sh --settings open Pocket's settings
#   ./launch-pocket-mac.sh --quit     stop Pocket Acorn
#
# Once install-mac.sh has run, Pocket Acorn runs under launchd and this
# script starts and stops that same instance; it never adds a second.

ROOT="$(cd "$(dirname "$0")" && pwd)"
PYTHON="$ROOT/.venv-mac/bin/python"

mkdir -p "$HOME/Library/Logs/Acorn"

if [[ ! -x "$PYTHON" ]]; then
    echo "Acorn Python environment not found."
    exit 1
fi

cd "$ROOT" || exit 1

case "${1:-}" in
    --quit|--stop)
        exec "$PYTHON" acorn_pocket_service.py stop
        ;;
    "")
        "$PYTHON" acorn_pocket_service.py start >/dev/null || exit 1
        echo "Pocket Acorn is ready."
        ;;
    *)
        # Start (or reach) the service, then hand it the request.
        "$PYTHON" acorn_pocket_service.py start >/dev/null || exit 1
        exec "$PYTHON" acorn_pocket.py "$@"
        ;;
esac
