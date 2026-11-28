#!/usr/bin/env python3
"""Promueve propuestas clasificadas a seed.yaml (idempotente).

- Lee data/proposals_classified.csv (kind: lib|app, imported_by).
- Mapea la sección de awesome-go a una categoría del sitio.
- No duplica módulos ni repos que ya estén en el seed.
- Inserta el bloque antes de `weights:` conservando comentarios y formato.

Uso: python3 promote.py [--dry-run] [--min-stars 1000] [--kinds lib,app]
"""
import argparse
import csv
import json
import os
import re
import sys

import yaml

ROOT = os.path.dirname(os.path.abspath(__file__))
SEED = os.path.join(ROOT, "seed.yaml")
SRC = os.path.join(ROOT, "data", "proposals_classified.csv")

CATEGORY = {
    "Web Frameworks": "http", "Web APIs": "http", "Routers": "http",
    "Database": "database", "Database Drivers": "database", "ORM": "database",
    "Query Language": "database", "NoSQL": "database",
    "Command Line": "cli", "Configuration": "config", "Logging": "logging",
    "Testing": "testing",
    "Authentication and Authorization": "auth", "Security": "auth", "Zero Trust": "auth",
    "GUI": "desktop", "Windows": "desktop",
    "Template Engines": "template",
    "Utilities": "utils", "Data Structures and Algorithms": "utils",
    "Artificial Intelligence": "ai", "Machine Learning": "ai",
    "Natural Language Processing": "ai",
    "Images": "media", "Audio and Music": "media", "Video": "media",
    "Serialization": "serialization", "JSON": "serialization", "XML": "serialization",
    "Messaging": "cache", "Job Scheduler": "cache",
    "Distributed Systems": "workflow", "Stream Processing": "workflow",
    "Networking": "networking", "File Handling": "files", "Text Processing": "text",
    "Third-party APIs": "api-client", "Embeddable Scripting Languages": "scripting",
    "Performance": "perf", "Build Automation": "tooling", "DevOps Tools": "tooling",
    "Software Packages": "apps", "Server Applications": "apps", "Other Software": "apps",
    "Miscellaneous": "utils", "Blockchain": "other", "Continuous Integration": "tooling",
    "Email": "email", "Game Development": "media", "Generators": "tooling", "Go Tools": "tooling",
    "Actor Model": "workflow", "Code Analysis": "tooling", "Date and Time": "utils",
    "Goroutines": "utils", "Microsoft Office": "files", "Science and Data Analysis": "science",
    "UUID": "utils", "Validation": "utils", "Bot Building": "api-client",
    "Editor Plugins": "tooling", "Financial": "finance", "Functional": "utils",
    "Geographic": "geo", "Go Compilers": "tooling", "Go Generate Tools": "tooling",
    "Hardware": "other", "Package Management": "tooling", "Version Control": "tooling",
    "WebAssembly": "other", "Webhooks Server": "api-client", "Workflow Frameworks": "workflow",
}


def one_line(module, repo, category, kind, notes):
    note = json.dumps(notes[:110], ensure_ascii=False)
    kind_part = f", kind: {kind}" if kind == "app" else ""
    return f"  - {{module: {module}, repo: {repo}, category: {category}{kind_part}, notes: {note}}}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--min-stars", type=int, default=1000)
    ap.add_argument("--kinds", default="lib,app")
    args = ap.parse_args()
    kinds = {k.strip() for k in args.kinds.split(",")}

    with open(SEED, encoding="utf-8") as f:
        seed = yaml.safe_load(f)
    known_mod = {m["module"] for m in seed["modules"]}
    known_repo = {m["repo"].lower() for m in seed["modules"]}

    rows = list(csv.DictReader(open(SRC, encoding="utf-8")))
    new, seen_mod, seen_repo = [], set(), set()
    for r in rows:
        if r["kind"] not in kinds:
            continue
        if int(r["stars"] or 0) < args.min_stars:
            continue
        if r["module"] in known_mod or r["module"] in seen_mod:
            continue
        if r["repo"].lower() in known_repo or r["repo"].lower() in seen_repo:
            continue
        seen_mod.add(r["module"])
        seen_repo.add(r["repo"].lower())
        cat = CATEGORY.get(r["section"], "other")
        new.append(one_line(r["module"], r["repo"], cat, r["kind"],
                            r.get("description", "") or r["section"]))

    if not new:
        print("nada nuevo que promover")
        return

    text = open(SEED, encoding="utf-8").read()
    marker = "\nweights:\n"
    if marker not in text:
        sys.exit("no se encontró el bloque 'weights:' en seed.yaml")
    block = "\n".join(new) + "\n"
    text = text.replace(marker, "\n" + block + marker, 1)

    if args.dry_run:
        print(f"DRY RUN: {len(new)} entradas nuevas")
    else:
        with open(SEED + ".tmp", "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(SEED + ".tmp", SEED)
        print(f"{len(new)} entradas añadidas a seed.yaml")

    by_cat = {}
    for line in new:
        cat = re.search(r"category: (\S+?)[,}]", line).group(1)
        by_cat[cat] = by_cat.get(cat, 0) + 1
    for cat, n in sorted(by_cat.items(), key=lambda x: -x[1]):
        print(f"  {n:3} {cat}")


if __name__ == "__main__":
    main()
