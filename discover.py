#!/usr/bin/env python3
"""Descubre candidatos para el stock: awesome-go + búsqueda de GitHub (+ deps opcional).

No recolecta métricas: produce data/candidates.csv para revisar y luego mover a seed.yaml.

Uso:
  python3 discover.py
  python3 discover.py --deps rqlite/rqlite --deps nalgeon/redka
"""
import argparse
import csv
import os
import re
import subprocess
import sys
import tempfile

import yaml

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from collect import GitHub, load_token  # noqa: E402

ROOT = os.path.dirname(os.path.abspath(__file__))
AWESOME = "/root/wiki/raw/articles/awesome-go-readme-2026-10-10.md"
OUT = os.path.join(ROOT, "data", "candidates.csv")

LINK_RE = re.compile(r"https://github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)")
SKIP_OWNERS = {"topics", "sponsors", "features", "about", "pricing", "marketplace", "collections"}
SKIP_NAMES = {"awesome-go", "awesome", "go"}


def from_awesome():
    text = open(AWESOME, encoding="utf-8").read()
    seen = {}
    for owner, name in LINK_RE.findall(text):
        name = name.rstrip(").,")
        if owner.lower() in SKIP_OWNERS or name.lower() in SKIP_NAMES:
            continue
        repo = f"{owner}/{name}"
        seen[repo] = seen.get(repo, 0) + 1
    return seen


def search_github(pages=3):
    gh = GitHub(load_token())
    found = {}
    for page in range(1, pages + 1):
        r, code = gh.get("/search/repositories", params={
            "q": "language:go stars:>1500 pushed:>2026-01-01",
            "sort": "stars", "order": "desc", "per_page": 100, "page": page,
        })
        if r is None:
            break
        for item in r.json().get("items", []):
            found[item["full_name"]] = {
                "stars": item["stargazers_count"],
                "pushed_at": (item.get("pushed_at") or "")[:10],
                "description": (item.get("description") or "")[:120],
            }
        if len(found) < page * 100:
            break
    return found


def deps_of(repo, timeout=180):
    """Módulos que importa un proyecto insignia (go list -m all)."""
    with tempfile.TemporaryDirectory(prefix="go-stock-deps-") as tmp:
        try:
            subprocess.run(["git", "clone", "--depth", "1", "-q",
                            f"https://github.com/{repo}", tmp],
                           check=True, timeout=timeout, capture_output=True)
            env = dict(os.environ, GOFLAGS="-mod=mod", GOWORK="off")
            out = subprocess.run(["go", "list", "-m", "all"], cwd=tmp, env=env,
                                 capture_output=True, text=True, timeout=timeout)
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as e:
            print(f"  deps {repo}: falló ({e.__class__.__name__})", file=sys.stderr)
            return set()
    mods = set()
    for line in out.stdout.splitlines():
        parts = line.split()
        if parts and parts[0].startswith("github.com/"):
            mods.add(parts[0])
    return mods


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--deps", action="append", default=[])
    ap.add_argument("--pages", type=int, default=3)
    args = ap.parse_args()

    seed = yaml.safe_load(open(os.path.join(ROOT, "seed.yaml"), encoding="utf-8"))
    known = {m["repo"].lower() for m in seed["modules"]}

    awesome = from_awesome()
    print(f"awesome-go: {len(awesome)} repos únicos")
    gh = search_github(args.pages)
    print(f"GitHub search: {len(gh)} repos")

    dep_mods = {}
    for repo in args.deps:
        print(f"deps de {repo}…")
        for m in deps_of(repo):
            dep_mods.setdefault(m, set()).add(repo)
    print(f"dependencias: {len(dep_mods)} módulos")

    rows = []
    for repo, hits in awesome.items():
        if repo.lower() in known:
            continue
        rows.append({
            "repo": repo, "module_guess": "github.com/" + repo,
            "source": f"awesome-go(x{hits})",
            "stars": (gh.get(repo) or {}).get("stars", ""),
            "pushed_at": (gh.get(repo) or {}).get("pushed_at", ""),
            "description": (gh.get(repo) or {}).get("description", ""),
            "needs_check": "sí",
        })
    for repo, meta in gh.items():
        if repo.lower() in known:
            continue
        if any(r["repo"].lower() == repo.lower() for r in rows):
            continue
        rows.append({
            "repo": repo, "module_guess": "github.com/" + repo,
            "source": "github-search", "stars": meta["stars"],
            "pushed_at": meta["pushed_at"], "description": meta["description"],
            "needs_check": "sí",
        })
    for mod, repos in dep_mods.items():
        repo = "/".join(mod.split("/")[:3])
        if repo.lower() in known or any(r["repo"].lower() == repo.lower() for r in rows):
            continue
        rows.append({
            "repo": repo, "module_guess": mod,
            "source": "deps:" + ",".join(sorted(repos))[:60],
            "stars": "", "pushed_at": "", "description": "", "needs_check": "sí",
        })

    rows.sort(key=lambda r: (-(r["stars"] or 0), r["repo"].lower()))
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()) if rows else ["repo"])
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} candidatos → {OUT}")


if __name__ == "__main__":
    main()
