#!/bin/sh
# Publica site/ en Netlify (público) y verifica la URL servida.
# Requiere: netlify-cli. Token: NETLIFY_AUTH_TOKEN en el entorno o en .env.netlify.
set -eu
cd "$(dirname "$0")"

SITE_ID="${NETLIFY_SITE_ID:-ce8cb4e7-b2dc-4bfa-ad92-b6a9ee4a45e2}"
URL="https://go-ecosystem.netlify.app/"
EXPECTED_TITLE="Ecosistema Go"

if [ -z "${NETLIFY_AUTH_TOKEN:-}" ] && [ -f .env.netlify ]; then
	. ./.env.netlify
	export NETLIFY_AUTH_TOKEN
fi
[ -n "${NETLIFY_AUTH_TOKEN:-}" ] || { echo "falta NETLIFY_AUTH_TOKEN" >&2; exit 1; }

netlify deploy --dir=site --prod --site "$SITE_ID" --message "refresco $(date -u +%Y-%m-%d)"

# Verificación contra el sitio servido, no contra la salida del deploy.
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

code=$(curl -sS -o "$tmp/index.html" -w '%{http_code}' "$URL")
[ "$code" = "200" ] || { echo "FALLA: $URL → HTTP $code" >&2; exit 1; }
grep -q "$EXPECTED_TITLE" "$tmp/index.html" || { echo "FALLA: la página no trae el título esperado" >&2; exit 1; }

code=$(curl -sS -o "$tmp/data.json" -w '%{http_code}' "${URL}data.json")
[ "$code" = "200" ] || { echo "FALLA: data.json → HTTP $code" >&2; exit 1; }

python3 - "$URL" "$tmp/data.json" <<'PY'
import json, sys
url, path = sys.argv[1], sys.argv[2]
items = json.load(open(path, encoding="utf-8")).get("items", [])
if not items:
    sys.exit("FALLA: data.json sin módulos")
print(f"OK {url} · data.json con {len(items)} módulos")
PY
