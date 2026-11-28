#!/usr/bin/env python3
"""Recolecta métricas de GitHub, pkg.go.dev, proxy.golang.org y OSV.

Uso:
  python3 collect.py                 # todos los módulos del seed
  python3 collect.py --only gin      # filtra por substring del módulo
  python3 collect.py --refresh       # ignora la caché
"""
import argparse
import concurrent.futures
import json
import os
import re
import sys
import threading
import time
from datetime import datetime, timedelta, timezone

import requests
import yaml

ROOT = os.path.dirname(os.path.abspath(__file__))
SEED = os.path.join(ROOT, "seed.yaml")
RAW = os.path.join(ROOT, "data", "raw")
SECRETS = "/root/.hermes/secrets/github-bioodev.env"
UA = "go-stock/0.1 (local research; +https://bioodev.work)"

TTL = {"github": 24, "usage": 24 * 30, "proxy": 24, "osv": 24 * 7}


def now():
    return datetime.now(timezone.utc)


def load_token():
    if os.environ.get("GITHUB_TOKEN"):
        return os.environ["GITHUB_TOKEN"]
    try:
        with open(SECRETS, encoding="utf-8") as f:
            for line in f:
                if line.startswith("GITHUB_TOKEN="):
                    return line.split("=", 1)[1].strip().strip("'\"")
    except FileNotFoundError:
        pass
    return None


def load_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def save_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1, ensure_ascii=False, sort_keys=True)
    os.replace(tmp, path)


def is_fresh(entry, kind, refresh):
    if refresh or not entry.get("fetched_at"):
        return False
    try:
        age = now() - datetime.fromisoformat(entry["fetched_at"])
    except ValueError:
        return False
    return age < timedelta(hours=TTL[kind])


def escape_module(module):
    """Codifica mayúsculas como las exige proxy.golang.org (!lower)."""
    return "".join("!" + c.lower() if c.isupper() else c for c in module)


class GitHub:
    def __init__(self, token):
        self.s = requests.Session()
        self.s.headers.update({"Accept": "application/vnd.github+json", "User-Agent": UA})
        if token:
            self.s.headers["Authorization"] = f"Bearer {token}"
        self.calls = 0

    def get(self, path, params=None, allow_202=False):
        url = path if path.startswith("http") else "https://api.github.com" + path
        for attempt in range(3):
            r = self.s.get(url, params=params, timeout=20)
            self.calls += 1
            if r.status_code == 202 and allow_202 and attempt < 2:
                time.sleep(2 + attempt * 2)
                continue
            if r.status_code in (403, 429) and r.headers.get("X-RateLimit-Remaining") == "0":
                reset = int(r.headers.get("X-RateLimit-Reset", "0"))
                wait = max(1, min(reset - int(time.time()) + 2, 300))
                print(f"  rate limit: esperando {wait}s", file=sys.stderr)
                time.sleep(wait)
                continue
            if r.status_code == 404:
                return None, 404
            r.raise_for_status()
            return r, r.status_code
        raise RuntimeError(f"GitHub falló tras reintentos: {url}")


def count_from_link(resp, fallback):
    link = resp.headers.get("Link", "")
    m = re.search(r'[?&]page=(\d+)>; rel="last"', link)
    if m:
        return int(m.group(1))
    try:
        return len(resp.json())
    except ValueError:
        return fallback


def fetch_github(gh, repo):
    out = {"repo": repo}
    r, code = gh.get(f"/repos/{repo}")
    if code == 404 or r is None:
        return {"error": "repo 404"}
    d = r.json()
    out.update({
        "stars": d.get("stargazers_count"),
        "forks": d.get("forks_count"),
        "open_issues": d.get("open_issues_count"),
        "subscribers": d.get("subscribers_count"),
        "archived": d.get("archived"),
        "disabled": d.get("disabled"),
        "license": (d.get("license") or {}).get("spdx_id"),
        "created_at": d.get("created_at"),
        "pushed_at": d.get("pushed_at"),
        "language": d.get("language"),
        "description": (d.get("description") or "")[:200],
        "topics": d.get("topics") or [],
        "default_branch": d.get("default_branch"),
        "homepage": d.get("homepage"),
    })

    r, code = gh.get(f"/repos/{repo}/contributors", params={"per_page": 1, "anon": 1})
    out["contributors"] = count_from_link(r, 0) if r is not None else None

    r, code = gh.get(f"/repos/{repo}/releases", params={"per_page": 1})
    rels = r.json() if r is not None else []
    if rels:
        out["latest_release"] = rels[0].get("tag_name")
        out["latest_release_at"] = rels[0].get("published_at")
    else:
        out["latest_release"] = None
        out["latest_release_at"] = None

    r, code = gh.get(f"/repos/{repo}/stats/participation", allow_202=True)
    if r is not None and isinstance(r.json(), dict):
        weeks = r.json().get("all") or []
        out["commits_52w"] = sum(weeks[-52:])
        out["weeks_with_commits"] = sum(1 for w in weeks[-52:] if w > 0)
    else:
        out["commits_52w"] = None
        out["weeks_with_commits"] = None
    return out


IMPORTED_RE = re.compile(r"Imported by:\s*(?:</span>)?\s*([\d,]+|\?)\s*modules")


def fetch_usage(module, pkg_path=None):
    path = pkg_path or module
    url = f"https://pkg.go.dev/{path}"
    r = requests.get(url, headers={"User-Agent": UA}, timeout=25)
    if r.status_code != 200:
        return {"imported_by": None, "usage_error": f"http {r.status_code}", "usage_path": path}
    m = IMPORTED_RE.search(r.text)
    if not m:
        return {"imported_by": None, "usage_error": "no match", "usage_path": path}
    if m.group(1) == "?":
        return {"imported_by": None, "usage_error": "not a package", "usage_path": path}
    return {"imported_by": int(m.group(1).replace(",", "")), "usage_url": url, "usage_path": path}


def cached_classification(module):
    """Reutiliza el imported_by que ya obtuvo classify_proposals.py."""
    key = re.sub(r"[^A-Za-z0-9_.-]+", "__", module) + ".json"
    path = os.path.join(ROOT, "data", "raw_usage", key)
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return None
    if d.get("imported_by") is None:
        return None
    return {"imported_by": d["imported_by"], "usage_path": module,
            "usage_url": f"https://pkg.go.dev/{module}",
            "fetched_at": now().isoformat(), "from_cache": "classify"}


def fetch_proxy(module):
    url = f"https://proxy.golang.org/{escape_module(module)}/@latest"
    r = requests.get(url, headers={"User-Agent": UA}, timeout=20)
    if r.status_code != 200:
        return {"proxy_error": f"http {r.status_code}"}
    d = r.json()
    return {"latest_version": d.get("Version"), "latest_version_at": d.get("Time")}


def fetch_osv(module, version=None):
    payload = {"package": {"name": module, "ecosystem": "Go"}}
    if version:
        payload["version"] = version
    r = requests.post("https://api.osv.dev/v1/query", json=payload,
                      headers={"User-Agent": UA}, timeout=25)
    if r.status_code != 200:
        return {"osv_error": f"http {r.status_code}"}
    vulns = r.json().get("vulns") or []
    return {"osv_count": len(vulns), "osv_ids": [v.get("id") for v in vulns][:10]}


_tls = threading.local()


def gh_client():
    if not hasattr(_tls, "gh"):
        _tls.gh = GitHub(load_token())
    return _tls.gh


def process(item, refresh):
    module, repo = item["module"], item["repo"]
    slug = repo.replace("/", "__")
    path = os.path.join(RAW, slug + ".json")
    entry = load_json(path)
    entry.setdefault("module", module)
    entry.setdefault("repo", repo)
    entry.setdefault("category", item.get("category"))
    entry.setdefault("notes", item.get("notes", ""))
    entry.setdefault("kind", item.get("kind", "lib"))

    gh = gh_client()
    if not is_fresh(entry.get("github", {}), "github", refresh):
        try:
            entry["github"] = fetch_github(gh, repo)
            entry["github"]["fetched_at"] = now().isoformat()
        except Exception as e:  # noqa: BLE001
            entry["github"] = {"error": str(e), "fetched_at": now().isoformat()}
    if entry.get("kind") == "app":
        # Una app no es un paquete importable: no se pide imported_by.
        if not entry.get("usage") or entry["usage"].get("usage_error") != "app":
            entry["usage"] = {"imported_by": None, "usage_error": "app",
                              "usage_path": module, "fetched_at": now().isoformat()}
    elif cached_classification(module) and not refresh:
        entry["usage"] = cached_classification(module)
    elif not is_fresh(entry.get("usage", {}), "usage", refresh):
        try:
            entry["usage"] = fetch_usage(module, item.get("pkg_path"))
            entry["usage"]["fetched_at"] = now().isoformat()
        except Exception as e:  # noqa: BLE001
            entry["usage"] = {"imported_by": None, "usage_error": str(e), "fetched_at": now().isoformat()}
        time.sleep(1)  # cortesía con pkg.go.dev
    if not is_fresh(entry.get("proxy", {}), "proxy", refresh):
        try:
            entry["proxy"] = fetch_proxy(module)
            entry["proxy"]["fetched_at"] = now().isoformat()
        except Exception as e:  # noqa: BLE001
            entry["proxy"] = {"proxy_error": str(e), "fetched_at": now().isoformat()}
    refresh_osv = refresh or False
    if not is_fresh(entry.get("osv", {}), "osv", refresh_osv):
        try:
            entry["osv"] = fetch_osv(module, entry.get("proxy", {}).get("latest_version"))
            entry["osv"]["fetched_at"] = now().isoformat()
        except Exception as e:  # noqa: BLE001
            entry["osv"] = {"osv_error": str(e), "fetched_at": now().isoformat()}

    save_json(path, entry)
    st = entry.get("github", {})
    return module, st.get("stars"), entry.get("usage", {}).get("imported_by")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only")
    ap.add_argument("--refresh", action="store_true")
    ap.add_argument("--refresh-kind", choices=["github", "usage", "proxy", "osv"])
    ap.add_argument("--workers", type=int, default=3)
    args = ap.parse_args()

    with open(SEED, encoding="utf-8") as f:
        seed = yaml.safe_load(f)
    modules = seed["modules"]
    if args.only:
        modules = [m for m in modules if args.only.lower() in m["module"].lower()]

    print(f"{len(modules)} módulos · token: {'sí' if load_token() else 'no'} · workers: {args.workers}")
    os.makedirs(RAW, exist_ok=True)

    if args.refresh_kind:
        # compatibilidad: refresca solo ese tipo
        for item in modules:
            slug = item["repo"].replace("/", "__")
            path = os.path.join(RAW, slug + ".json")
            entry = load_json(path)
            if entry:
                entry.pop(args.refresh_kind, None)
                save_json(path, entry)

    done = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {pool.submit(process, it, args.refresh): it for it in modules}
        for fut in concurrent.futures.as_completed(futures):
            done += 1
            try:
                module, stars, imp = fut.result()
            except Exception as e:  # noqa: BLE001
                module, stars, imp = futures[fut]["module"], None, None
                print(f"[{done}/{len(modules)}] ERROR {module}: {e}")
                continue
            print(f"[{done}/{len(modules)}] {module} · ★{stars} · imp {imp}")


if __name__ == "__main__":
    main()
