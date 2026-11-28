#!/bin/sh
# Envoltorio para cron: corre monthly.sh en silencio y entrega solo el resumen.
# Si falla, imprime el final del log para que el aviso sea útil.
set -u
cd "$(dirname "$0")"
if ./monthly.sh > monthly.log 2>&1; then
  echo "Stock Go actualizado:"
  grep -E "site/data.json|publicado:|OK http" monthly.log | tail -3
else
  echo "FALLO el refresco mensual de Stock Go:"
  tail -20 monthly.log
fi
