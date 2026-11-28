#!/bin/sh
# Sirve el sitio en local (fetch de data.json necesita HTTP, no file://).
set -eu
cd "$(dirname "$0")"
python3 build.py
echo "→ http://127.0.0.1:8099/  (Ctrl-C para parar)"
exec python3 -m http.server 8099 --bind 127.0.0.1 --directory site
