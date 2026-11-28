#!/usr/bin/env python3
"""Revisa las entradas marcadas `kind: app` y corrige falsos positivos.

La sección de awesome-go no basta: hay librerías en secciones de apps (IA, Database).
Criterio final: si pkg.go.dev reporta `imported by` > 0, es librería importable.

Uso: python3 reclassify_apps.py [--dry-run]
"""
import argparse
import json
import os
import re
import sys
import time

import requests
import yaml

ROOT = os.path.dirname(os.path.abspath(__file__))
SEED = os.path.join(ROOT, "seed.yaml")
CACHE = os.path.join(ROOT, "data", "raw_usage")
UA = "go-stock-classify/0.1"
IMPORTED_RE = re.compile(r"Imported by:\s*(?:</span>)?\s*([\d,]+|\?)\s*modules")


def usage(module):
    key = re.sub(r"[^A-Za-z0-9_.-]+", "__", module) + ".json"
    path = os.path.join(CACHE, key)
    if os.path.exists(path):
        d = json.load(open(path, encoding="utf-8"))
        if d.get("imported_by") is not None or d.get("error") not in (None, "http 429"):
            return d
    val, err = None, None
    for attempt in range(4):
        try:
            r = requests.get(f"https://pkg.go.dev/{module}", headers={"User-Agent": UA}, timeout=25)
        except requests.RequestException as e:
            err = str(e)
            time.sleep(5)
            continue
        if r.status_code == 429:
            time.sleep(20 * (attempt + 1))
            err = "http 429"
            continue
        m = IMPORTED_RE.search(r.text) if r.status_code == 200 else None
        if m and m.group(1) != "?":
            val, err = int(m.group(1).replace(",", "")), None
        else:
            val, err = None, ("not a package" if m else f"http {r.status_code}")
        break
    data = {"imported_by": val, "error": err}
    os.makedirs(CACHE, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f)
    return data


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    seed = yaml.safe_load(open(SEED, encoding="utf-8"))
    apps = [m for m in seed["modules"] if m.get("kind") == "app"]
    print(f"revisando {len(apps)} apps…", flush=True)

    flips = []
    for i, m in enumerate(apps, 1):
        d = usage(m["module"])
        if (d.get("imported_by") or 0) > 0:
            flips.append((m["module"], d["imported_by"]))
        if i % 25 == 0:
            print(f"  {i}/{len(apps)} · librerías detectadas {len(flips)}", flush=True)
        time.sleep(1.1)

    print(f"a corregir a lib: {len(flips)}")
    for mod, n in flips[:20]:
        print(f"  {n:6} {mod}")
    if not flips or args.dry_run:
        return

    lines = open(SEED, encoding="utf-8").read().splitlines()
    mods = {mod for mod, _ in flips}
    changed = 0
    for i, line in enumerate(lines):
        if ", kind: app" not in line:
            continue
        if any(f"module: {mod}," in line for mod in mods):
            lines[i] = line.replace(", kind: app", "", 1)
            changed += 1
    with open(SEED + ".tmp", "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    os.replace(SEED + ".tmp", SEED)
    print(f"seed.yaml: {changed} entradas corregidas")


if __name__ == "__main__":
    main()
