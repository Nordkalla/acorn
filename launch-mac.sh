#!/bin/zsh

ROOT="$(cd "$(dirname "$0")" && pwd)"
LOGDIR="$HOME/Library/Logs/Acorn"

mkdir -p "$LOGDIR"

if [[ ! -x "$ROOT/.venv-mac/bin/python" ]]; then
    echo "Acorn Python environment not found."
    exit 1
fi

cd "$ROOT" || exit 1

nohup "$ROOT/.venv-mac/bin/python"     "$ROOT/acorn.pyw"     >> "$LOGDIR/acorn.log" 2>&1     < /dev/null &

disown

echo "Acorn launched independently."
