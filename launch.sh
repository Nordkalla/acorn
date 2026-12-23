#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"
exec ./.venv-windows/Scripts/python.exe acorn.pyw
