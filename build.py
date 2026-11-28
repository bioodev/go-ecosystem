#!/usr/bin/env python3
"""Publica site/data.json a partir de data/latest.json.

El HTML, CSS y JS del sitio son estáticos: este paso solo regenera el JSON que consumen.
Integra el delta contra el snapshot mensual anterior, si existe.
"""
import glob
import json
import os
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(ROOT, "data", "latest.json")
OUT = os.path.join(ROOT, "site", "data.json")


def load_previous_snapshot():
    """Devuelve (mes, snapshot) del mes anterior más reciente, o (None, None)."""
    files = sorted(glob.glob(os.path.join(ROOT, "data", "history", "*.json")))
    current = datetime.now(timezone.utc).strftime("%Y-%m")
    for path in reversed(files):
        month = os.path.basename(path).replace(".json", "")
        if month < current:
            with open(path, encoding="utf-8") as f:
                return month, json.load(f)
    return None, None


def with_deltas(items):
    month, prev = load_previous_snapshot()
    for item in items:
        m = item["metrics"]
        old = (prev or {}).get(item["module"])
        if not old:
            item["delta"] = None
            continue
        item["delta"] = {
            "month": month,
            "imported_by": (m["imported_by"] - old["imported_by"])
            if m["imported_by"] is not None and old.get("imported_by") is not None else None,
            "stars": (m["stars"] - old["stars"])
            if m["stars"] is not None and old.get("stars") is not None else None,
        }
    return items


def main():
    with open(SRC, encoding="utf-8") as f:
        data = json.load(f)

    items = with_deltas(data["items"])
    payload = {
        "meta": {
            "generated_at": data.get("generated_at") or datetime.now(timezone.utc).isoformat(),
            "count": len(items),
            "weights": data.get("weights", {}),
            "weights_app": data.get("weights_app", {}),
            "thresholds": data.get("thresholds", {}),
            "sources": [
                "GitHub REST API",
                "pkg.go.dev (imported by)",
                "proxy.golang.org",
                "OSV.dev",
            ],
            "notes": [
                "Go no publica descargas por módulo; el uso se mide con imported by.",
                "Un push antiguo con uso alto se marca 'bajo mantenimiento', no 'muerto'.",
                "Un repo archivado puede estar movido de forja; se marca 'movido'.",
            ],
        },
        "items": items,
    }

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    tmp = OUT + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=1)
    os.replace(tmp, OUT)

    tiers = {}
    for item in items:
        tiers[item["tier"]] = tiers.get(item["tier"], 0) + 1
    print(f"site/data.json · {len(items)} módulos · {os.path.getsize(OUT)} bytes · {tiers}")


if __name__ == "__main__":
    main()
