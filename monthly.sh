#!/bin/sh
# Refresco mensual completo: datos → score → JSON del sitio → deploy.
set -eu
cd "$(dirname "$0")"
python3 collect.py
python3 score.py
python3 build.py
python3 deploy.py
./deploy_netlify.sh
