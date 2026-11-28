#!/usr/bin/env python3
"""Puntúa y clasifica los módulos recolectados.

Entrada:  data/raw/*.json
Salida:   data/latest.json  {generated_at, thresholds, items: [...]}

Filtros duros descartan (tier "descartado") con razones explícitas.
El score 0-100 solo ordena; las métricas crudas siempre quedan visibles.
"""
import glob
import json
import math
import os
from datetime import datetime, timezone

import yaml

ROOT = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(ROOT, "data", "raw")
OUT = os.path.join(ROOT, "data", "latest.json")


def parse_dt(value):
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (ValueError, AttributeError):
        return None


def days_since(dt, ref):
    return (ref - dt).days if dt else None


def hard_reasons(item, thresholds, ref):
    gh = item.get("github") or {}
    reasons = []
    if gh.get("error"):
        return [f"GitHub: {gh['error']}"]
    if gh.get("archived") and not item.get("moved_to"):
        reasons.append("archivado")
    pushed = parse_dt(gh.get("pushed_at"))
    push_days = days_since(pushed, ref) if pushed else None
    imported = item.get("usage", {}).get("imported_by") or 0
    if push_days is not None and push_days > thresholds["stale_push_days"] and imported < 1000:
        reasons.append(f"sin push hace {push_days} días")
    if not gh.get("latest_release"):
        if pushed and days_since(pushed, ref) > thresholds["dead_no_release_days"]:
            reasons.append("sin release y sin commits recientes")
    if not gh.get("license"):
        reasons.append("sin licencia")
    return reasons


def build_record(item, ref):
    gh = item.get("github") or {}
    usage = item.get("usage") or {}
    proxy = item.get("proxy") or {}
    osv = item.get("osv") or {}
    created = parse_dt(gh.get("created_at"))
    pushed = parse_dt(gh.get("pushed_at"))
    rel_at = parse_dt(gh.get("latest_release_at"))
    age_days = days_since(created, ref)
    kind = item.get("kind", "lib")
    if kind == "lib" and (item.get("usage") or {}).get("imported_by") is None:
        # Sin paquete importable en la raíz no hay métrica de uso: se puntúa como app.
        kind = "app"
    return {
        "module": item.get("module"),
        "kind": kind,
        "repo": item.get("repo"),
        "category": item.get("category"),
        "notes": item.get("notes", ""),
        "metrics": {
            "stars": gh.get("stars"),
            "forks": gh.get("forks"),
            "open_issues": gh.get("open_issues"),
            "contributors": gh.get("contributors"),
            "commits_52w": gh.get("commits_52w"),
            "weeks_with_commits": gh.get("weeks_with_commits"),
            "imported_by": usage.get("imported_by"),
            "imported_by_path": usage.get("usage_path"),
            "latest_release": gh.get("latest_release") or proxy.get("latest_version"),
            "latest_release_at": gh.get("latest_release_at") or proxy.get("latest_version_at"),
            "pushed_at": gh.get("pushed_at"),
            "license": gh.get("license"),
            "license_unknown": gh.get("license") == "NOASSERTION",
            "moved_to": item.get("moved_to"),
            "archived": bool(gh.get("archived")),
            "osv_affecting_latest": osv.get("osv_count"),
            "age_days": age_days,
            "stars_per_year": round(gh["stars"] / (age_days / 365.25), 1) if gh.get("stars") and age_days else None,
        },
        "raw_flags": {
            "usage_error": usage.get("usage_error"),
            "github_error": gh.get("error"),
            "release_within_year": bool(rel_at and (ref - rel_at).days <= 365),
            "push_days": days_since(pushed, ref),
            "maintenance_low": bool(pushed and days_since(pushed, ref) > 365),
        },
    }


def normalize(records, weights, weights_app=None):
    vals = [r for r in records if r["tier"] != "descartado"]
    if not vals:
        return
    libs = [r for r in vals if r["kind"] == "lib"]
    max_imp = max(((r["metrics"]["imported_by"] or 0) for r in libs), default=0) or 1
    max_stars = max((r["metrics"]["stars"] or 0) for r in vals) or 1

    for r in vals:
        m = r["metrics"]
        w = weights if r["kind"] == "lib" else (weights_app or weights)
        imp = (math.log1p(m["imported_by"] or 0) / math.log1p(max_imp)) if r["kind"] == "lib" else 0.0
        stars = math.log1p(m["stars"] or 0) / math.log1p(max_stars)
        contrib = min(1.0, (m["contributors"] or 0) / 200)
        activity = min(1.0, (m["commits_52w"] or 0) / 260)
        releases = 1.0 if r["raw_flags"]["release_within_year"] else 0.0
        pressure = (m["open_issues"] or 0) / max(50, (m["contributors"] or 1) * 3)
        issues = max(0.0, 1 - min(1.0, pressure))
        vulns = 1.0 if (m["osv_affecting_latest"] or 0) == 0 else max(0.0, 1 - m["osv_affecting_latest"] / 5)

        r["score_parts"] = {
            "imported_by": round(w["imported_by"] * imp, 1),
            "stars": round(w["stars"] * stars, 1),
            "contributors": round(w["contributors"] * contrib, 1),
            "activity": round(w["activity"] * activity, 1),
            "releases": round(w["releases"] * releases, 1),
            "issues": round(w["issues"] * issues, 1),
            "vulnerabilities": round(w["vulnerabilities"] * vulns, 1),
        }
        r["score"] = round(sum(r["score_parts"].values()), 1)


def tier_for(score, thresholds):
    if score is None:
        return "descartado"
    if score >= thresholds["core"]:
        return "core"
    if score >= thresholds["stable"]:
        return "estable"
    if score >= thresholds["emerging"]:
        return "emergente"
    return "riesgo"


def score_all(items, thresholds, weights, ref=None, weights_app=None):
    ref = ref or datetime.now(timezone.utc)
    records = []
    for item in items:
        rec = build_record(item, ref)
        reasons = hard_reasons(item, thresholds, ref)
        rec["reasons"] = reasons
        rec["tier"] = "descartado" if reasons else None
        rec["score"] = None
        records.append(rec)

    normalize(records, weights, weights_app)
    for r in records:
        if r["tier"] != "descartado":
            r["tier"] = tier_for(r["score"], thresholds)
            if r["metrics"].get("moved_to") and r["tier"] == "core":
                r["tier"] = "estable"
                r["reasons"].append("repo movido: " + r["metrics"]["moved_to"])
    records.sort(key=lambda r: (r["score"] is None, -(r["score"] or 0)))
    return records


def main():
    with open(os.path.join(ROOT, "seed.yaml"), encoding="utf-8") as f:
        seed = yaml.safe_load(f)
    items = [json.load(open(p, encoding="utf-8")) for p in sorted(glob.glob(os.path.join(RAW, "*.json")))]
    moved = {m["module"]: m["moved_to"] for m in seed["modules"] if m.get("moved_to")}
    for it in items:
        if it["module"] in moved:
            it["moved_to"] = moved[it["module"]]
    records = score_all(items, seed["thresholds"], seed["weights"], weights_app=seed.get("weights_app"))
    out = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source": "collect.py → GitHub API, pkg.go.dev, proxy.golang.org, OSV",
        "weights": seed["weights"],
        "weights_app": seed.get("weights_app", {}),
        "thresholds": seed["thresholds"],
        "count": len(records),
        "items": records,
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=1, ensure_ascii=False)

    # snapshot mensual para medir crecimiento en meses siguientes
    hist_dir = os.path.join(ROOT, "data", "history")
    os.makedirs(hist_dir, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y-%m")
    snap = {r["module"]: {"stars": r["metrics"]["stars"],
                          "imported_by": r["metrics"]["imported_by"],
                          "contributors": r["metrics"]["contributors"]}
            for r in records}
    with open(os.path.join(hist_dir, stamp + ".json"), "w", encoding="utf-8") as f:
        json.dump(snap, f, indent=1, ensure_ascii=False, sort_keys=True)
    tiers = {}
    for r in records:
        tiers[r["tier"]] = tiers.get(r["tier"], 0) + 1
    print(f"{len(records)} módulos · {tiers}")
    print(f"→ {OUT}")


if __name__ == "__main__":
    main()
