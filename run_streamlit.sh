#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

if ! python3 -c 'import streamlit' >/dev/null 2>&1; then
  echo "Streamlit não está instalado. Execute: python3 -m pip install -r requirements-streamlit.txt"
  exit 1
fi

exec python3 -m streamlit run app.py
