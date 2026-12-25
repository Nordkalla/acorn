#!/bin/zsh
# Start Pocket Acorn in the background (or reach the running one).
#   ./launch-pocket-mac.sh            start quietly
#   ./launch-pocket-mac.sh --show     open the capture window
#   ./launch-pocket-mac.sh --quit     stop Pocket Acorn

ROOT="$(cd "$(dirname "$0")" && pwd)"
LOGDIR="$HOME/Library/Logs/Acorn"

mkdir -p "$LOGDIR"

if [[ ! -x "$ROOT/.venv-mac/bin/python" ]]; then
    echo "Acorn Python environment not found."
    exit 1
fi

cd "$ROOT" || exit 1

nohup "$ROOT/.venv-mac/bin/python" "$ROOT/acorn_pocket.py" "$@" \
    >> "$LOGDIR/pocket.log" 2>&1 < /dev/null &

disown

echo "Pocket Acorn is ready."
