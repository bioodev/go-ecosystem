#!/bin/sh
# Refresco on-demand: recolecta (con caché), puntúa y regenera el HTML.
set -eu
cd "$(dirname "$0")"
python3 collect.py "$@"
python3 score.py
python3 build.py
echo "listo: dist/index.html"
