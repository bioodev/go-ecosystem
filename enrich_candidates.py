#!/usr/bin/env python3
"""Enriquece los candidatos de awesome-go y propone cuáles entran al stock.

Fase 1: GitHub /repos para cada repo (caché 24 h en data/raw_candidates/).
Fase 2: filtros duros (archivado, push >365d, sin licencia, <300 stars) y sección de librerías.
Fase 3: lee el go.mod de los supervivientes para obtener la ruta real del módulo.

Salida: data/proposals.csv + resumen por consola. No toca seed.yaml.
"""
import argparse
import concurrent.futures
import csv
import json
import os
import re
import sys
import threading
import time
from datetime import datetime, timedelta, timezone

import requests
import yaml

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from collect import GitHub, load_token  # noqa: E402

ROOT = os.path.dirname(os.path.abspath(__file__))
AWESOME = "/root/wiki/raw/articles/awesome-go-readme-2026-10-10.md"
CACHE = os.path.join(ROOT, "data", "raw_candidates")
OUT = os.path.join(ROOT, "data", "proposals.csv")
UA = "go-stock-enrich/0.1"

EXCLUDE_SECTIONS = {
    "Contents", "Meetups", "Tutorials", "Books", "Style Guides", "Conferences",
    "Podcasts", "Twitter", "Websites", "Learning", "Other Software", "Awesome Lists",
}

LINK_RE = re.compile(r"\[[^\]]*\]\(https://github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)\)")
GO_MOD_RE = re.compile(r"^module\s+(\S+)", re.M)


def parse_awesome():
    """repo → sección (última vista)."""
    repos, section = {}, None
    for line in open(AWESOME, encoding="utf-8"):
        if line.startswith("## "):
            section = line[3:].strip()
            continue
        if not section or section == "Contents":
            continue  # badges y tabla de contenidos: no son librerías
        for owner, name in LINK_RE.findall(line):
            name = name.rstrip(").,")
            repos.setdefault(f"{owner}/{name}", section)
    return repos


def fresh(path, hours=24):
    try:
        age = datetime.now(timezone.utc) - datetime.fromtimestamp(os.path.getmtime(path), timezone.utc)
        return age < timedelta(hours=hours)
    except OSError:
        return False


def repo_meta(gh, repo):
    path = os.path.join(CACHE, repo.replace("/", "__") + ".json")
    if fresh(path):
        return json.load(open(path, encoding="utf-8"))
    r, code = gh.get(f"/repos/{repo}")
    if r is None or code == 404:
        data = {"error": "404"}
    else:
        d = r.json()
        data = {
            "stars": d.get("stargazers_count"),
            "pushed_at": d.get("pushed_at"),
            "archived": d.get("archived"),
            "license": (d.get("license") or {}).get("spdx_id"),
            "description": (d.get("description") or "")[:160],
            "default_branch": d.get("default_branch") or "main",
        }
    os.makedirs(CACHE, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f)
    return data


def go_module(repo, branch):
    path = os.path.join(CACHE, "mod__" + repo.replace("/", "__") + ".json")
    if fresh(path, hours=24 * 7):
        return json.load(open(path, encoding="utf-8")).get("module")
    module = None
    for ref in (branch, "HEAD", "master", "main"):
        url = f"https://raw.githubusercontent.com/{repo}/{ref}/go.mod"
        try:
            r = requests.get(url, headers={"User-Agent": UA}, timeout=15)
        except requests.RequestException:
            continue
        if r.status_code == 200:
            m = GO_MOD_RE.search(r.text)
            if m:
                module = m.group(1)
                break
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"module": module}, f)
    return module


_tls = threading.local()


def _gh():
    if not hasattr(_tls, "gh"):
        _tls.gh = GitHub(load_token())
    return _tls.gh


def enrich_one(item, min_stars, cutoff):
    repo, section, sleep_s = item
    meta = repo_meta(_gh(), repo)
    if sleep_s:
        time.sleep(sleep_s)
    if "error" in meta or meta.get("archived"):
        return None
    if not meta.get("license"):
        return None
    try:
        pushed = datetime.fromisoformat((meta.get("pushed_at") or "").replace("Z", "+00:00"))
    except ValueError:
        return None
    if pushed < cutoff or (meta.get("stars") or 0) < min_stars:
        return None
    if section in EXCLUDE_SECTIONS:
        return None
    return {"repo": repo, "section": section, **meta}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--min-stars", type=int, default=300)
    ap.add_argument("--sleep", type=float, default=0.0)
    ap.add_argument("--workers", type=int, default=6)
    args = ap.parse_args()

    awesome = parse_awesome()
    seed = yaml.safe_load(open(os.path.join(ROOT, "seed.yaml"), encoding="utf-8"))
    known = {m["repo"].lower() for m in seed["modules"]}
    items = [(r, s, args.sleep) for r, s in awesome.items() if r.lower() not in known]
    if args.limit:
        items = items[: args.limit]
    print(f"repos a enriquecer: {len(items)} · secciones: {len(set(awesome.values()))} · "
          f"workers: {args.workers}", flush=True)

    cutoff = datetime.now(timezone.utc) - timedelta(days=365)
    passed = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {pool.submit(enrich_one, it, args.min_stars, cutoff): it for it in items}
        for i, fut in enumerate(concurrent.futures.as_completed(futures), 1):
            try:
                res = fut.result()
            except Exception as e:  # noqa: BLE001
                print(f"  error {futures[fut][0]}: {e}", file=sys.stderr, flush=True)
                res = None
            if res:
                passed.append(res)
            if i % 200 == 0:
                print(f"  {i}/{len(items)} · pasan {len(passed)}", flush=True)

    print(f"pasan filtros: {len(passed)} de {len(items)}", flush=True)

    def propose(p):
        module = go_module(p["repo"], p.get("default_branch") or "main")
        return {
            "section": p["section"],
            "repo": p["repo"],
            "module": module or ("github.com/" + p["repo"]),
            "module_source": "go.mod" if module else "guess",
            "stars": p.get("stars"),
            "pushed_at": (p.get("pushed_at") or "")[:10],
            "license": p.get("license"),
            "description": p.get("description", ""),
        }

    rows = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
        for i, row in enumerate(pool.map(propose, passed), 1):
            rows.append(row)
            if i % 100 == 0:
                print(f"  go.mod {i}/{len(passed)}", flush=True)

    rows.sort(key=lambda r: (r["section"], -(r["stars"] or 0)))
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()) if rows else ["repo"])
        w.writeheader()
        w.writerows(rows)

    by_section = {}
    for r in rows:
        by_section[r["section"]] = by_section.get(r["section"], 0) + 1
    print(f"\nPROPUESTAS: {len(rows)} → {OUT}", flush=True)
    for sec, n in sorted(by_section.items(), key=lambda x: -x[1])[:15]:
        print(f"  {n:4}  {sec}", flush=True)


if __name__ == "__main__":
    main()
