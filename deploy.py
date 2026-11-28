#!/usr/bin/env python3
"""Despliega el sitio en el Deployer (deployer.bioodev.work/<slug>/).

- Crea el sitio si no existe (source_type=upload).
- Empaqueta site/ con index.html en la raíz del zip.
- Sube por POST /api/v1/sites/<slug>/upload.
- Verifica que el sitio publicado responde y que data.json trae filas.

Uso: python3 deploy.py [--slug go-stock] [--api https://deployer.bioodev.work]
"""
import argparse
import io
import json
import os
import sys
import zipfile

import requests

ROOT = os.path.dirname(os.path.abspath(__file__))
SITE = os.path.join(ROOT, "site")
TOKEN_FILE = os.path.expanduser("~/.hermes/secrets/deployer.token")
SKIP = {".git", ".DS_Store", "preview.png", "__pycache__"}


def token():
    if os.environ.get("DEPLOYER_API_TOKEN"):
        return os.environ["DEPLOYER_API_TOKEN"]
    with open(TOKEN_FILE, encoding="utf-8") as f:
        return f.read().strip()


def _hash(path):
    import hashlib
    with open(os.path.join(SITE, path), "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()[:8]


def build_zip():
    """Empaqueta site/ con index.html en la raíz y cache-busting por hash.

    El Deployer sirve con max-age=14400 y Cloudflare cachea: sin `?v=<hash>`, un
    cambio de CSS/JS no llega al visitante hasta 4 h después del deploy.
    """
    versions = {"styles.css": _hash("styles.css"), "app.js": _hash("app.js")}
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for base, dirs, files in os.walk(SITE):
            dirs[:] = [d for d in dirs if d not in SKIP]
            for name in files:
                if name in SKIP or name.endswith(".zip"):
                    continue
                full = os.path.join(base, name)
                rel = os.path.relpath(full, SITE)
                if rel == "index.html":
                    html = open(full, encoding="utf-8").read()
                    for asset, ver in versions.items():
                        html = html.replace(f"./{asset}", f"./{asset}?v={ver}")
                    z.writestr("index.html", html)
                else:
                    z.write(full, rel)
    return buf.getvalue()


def ensure_site(api, slug, headers):
    r = requests.get(f"{api}/api/v1/sites/{slug}", headers=headers, timeout=20)
    if r.status_code == 200:
        return
    if r.status_code != 404:
        raise SystemExit(f"no se pudo consultar el sitio: {r.status_code} {r.text[:200]}")
    body = {"slug": slug, "source_type": "upload", "subdir": "."}
    r = requests.post(f"{api}/api/v1/sites", headers=headers, json=body, timeout=20)
    if r.status_code not in (200, 201):
        raise SystemExit(f"no se pudo crear el sitio: {r.status_code} {r.text[:300]}")
    print(f"sitio creado: {slug}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--slug", default="go-stock")
    ap.add_argument("--api", default="https://deployer.bioodev.work")
    args = ap.parse_args()

    if not os.path.exists(os.path.join(SITE, "index.html")):
        raise SystemExit("falta site/index.html")
    if not os.path.exists(os.path.join(SITE, "data.json")):
        raise SystemExit("falta site/data.json: corre build.py antes")

    headers = {"Authorization": f"Bearer {token()}"}
    ensure_site(args.api, args.slug, headers)

    payload = build_zip()
    print(f"subiendo {len(payload)} bytes…")
    r = requests.post(f"{args.api}/api/v1/sites/{args.slug}/upload",
                      headers=headers,
                      files={"file": ("site.zip", payload, "application/zip")},
                      timeout=120)
    if r.status_code not in (200, 201):
        raise SystemExit(f"upload falló: {r.status_code} {r.text[:400]}")
    res = r.json()
    print(f"publicado: versión {res.get('version')} · deployment {res.get('deployment_id')} "
          f"· {res.get('file_count')} archivos")

    # Verificación real contra el sitio servido, no contra la respuesta de la API.
    url = f"{args.api}/{args.slug}/"
    page = requests.get(url, timeout=20)
    data = requests.get(url + "data.json", timeout=20)
    if page.status_code != 200:
        raise SystemExit(f"verificación falló: {url} → HTTP {page.status_code}")
    if "Ecosistema Go" not in page.text:
        raise SystemExit("verificación falló: la página no contiene el título esperado")
    if data.status_code != 200:
        raise SystemExit(f"verificación falló: data.json → HTTP {data.status_code}")
    count = len(data.json().get("items", []))
    if count == 0:
        raise SystemExit("verificación falló: data.json sin módulos")
    print(f"OK {url} · data.json con {count} módulos")


if __name__ == "__main__":
    main()
