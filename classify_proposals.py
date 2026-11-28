#!/usr/bin/env python3
"""Clasifica las propuestas en librería (lib) o aplicación/servidor (app).

Criterio: `imported by` > 0 en pkg.go.dev → librería importable. Sin imports (o "? modules")
→ app/servidor/herramienta. Se guarda la métrica para no volver a pedirla en collect.py.

Entrada:  data/proposals.csv
Salida:   data/proposals_classified.csv (con columnas kind, imported_by)
"""
import concurrent.futures
import csv
import json
import os
import re
import sys
import threading
import time

import requests

ROOT = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(ROOT, "data", "proposals.csv")
OUT = os.path.join(ROOT, "data", "proposals_classified.csv")
CACHE = os.path.join(ROOT, "data", "raw_usage")
UA = "go-stock-classify/0.1"
IMPORTED_RE = re.compile(r"Imported by:\s*(?:</span>)?\s*([\d,]+|\?)\s*modules")

_tls = threading.local()


def session():
    if not hasattr(_tls, "s"):
        _tls.s = requests.Session()
        _tls.s.headers["User-Agent"] = UA
    return _tls.s


def usage(module):
    path = os.path.join(CACHE, re.sub(r"[^A-Za-z0-9_.-]+", "__", module) + ".json")
    if os.path.exists(path):
        return json.load(open(path, encoding="utf-8"))
    val, err = None, None
    for attempt in range(5):
        try:
            r = session().get(f"https://pkg.go.dev/{module}", timeout=25)
        except requests.RequestException as e:
            val, err = None, str(e)
            time.sleep(5 * (attempt + 1))
            continue
        if r.status_code == 429:
            wait = 20 * (attempt + 1)
            print(f"  429 en {module}; espero {wait}s", flush=True)
            time.sleep(wait)
            continue
        m = IMPORTED_RE.search(r.text) if r.status_code == 200 else None
        if m and m.group(1) != "?":
            val, err = int(m.group(1).replace(",", "")), None
        else:
            val, err = None, ("not a package" if m else f"http {r.status_code}")
        break
    if err and err.startswith("http 429"):
        return {"imported_by": None, "error": err}  # no cachear: reintentar en la próxima corrida
    data = {"imported_by": val, "error": err}
    os.makedirs(CACHE, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f)
    return data


def main():
    with open(SRC, encoding="utf-8") as f:
        rows = [r for r in csv.DictReader(f) if r["module_source"] == "go.mod"]
    rows = [r for r in rows if int(r["stars"] or 0) >= 1000]
    print(f"clasificando {len(rows)} propuestas (secuencial, con backoff)…", flush=True)
    delay = float(os.environ.get("CLASSIFY_DELAY", "1.2"))

    def work(row):
        res = usage(row["module"])
        time.sleep(delay)
        return row, res

    out, done = [], 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        futures = [pool.submit(work, r) for r in rows]
        for fut in concurrent.futures.as_completed(futures):
            row, u = fut.result()
            row["imported_by"] = u["imported_by"]
            row["kind"] = "lib" if (u["imported_by"] or 0) > 0 else "app"
            out.append(row)
            done += 1
            if done % 100 == 0:
                libs = sum(1 for r in out if r["kind"] == "lib")
                print(f"  {done}/{len(rows)} · libs {libs} · apps {done - libs}", flush=True)

    out.sort(key=lambda r: (r["kind"] != "lib", -(int(r["stars"] or 0))))
    with open(OUT, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0].keys()))
        w.writeheader()
        w.writerows(out)
    libs = sum(1 for r in out if r["kind"] == "lib")
    print(f"\n{len(out)} clasificadas: {libs} libs · {len(out) - libs} apps → {OUT}")


if __name__ == "__main__":
    main()
