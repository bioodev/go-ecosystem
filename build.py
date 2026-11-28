#!/usr/bin/env python3
"""Genera dist/index.html (datos embebidos, abre con file://) y dist/data.json."""
import glob
import json
import os
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(ROOT, "data", "latest.json")
DIST = os.path.join(ROOT, "dist")

TIER_LABEL = {"core": "core", "estable": "estable", "emergente": "emergente",
              "riesgo": "riesgo", "descartado": "descartado"}

TEMPLATE = r"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Stock de tecnología Go</title>
<style>
  :root {
    --bg:#fbfcfe; --panel:#fff; --ink:#1b1b1b; --muted:#5a6270; --line:#e3e8ef;
    --core:#1b7f3b; --estable:#2d6cdf; --emergente:#b8860b; --riesgo:#b03030; --desc:#6b7280;
  }
  * { box-sizing:border-box; }
  body { margin:0; background:var(--bg); color:var(--ink);
         font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,"DejaVu Sans",sans-serif; font-size:14px; }
  header { padding:26px 28px 18px; border-bottom:1px solid var(--line); background:var(--panel); }
  h1 { margin:0 0 6px; font-size:22px; letter-spacing:-.2px; }
  .sub { color:var(--muted); font-size:13px; }
  .kpis { display:flex; gap:22px; margin-top:14px; flex-wrap:wrap; }
  .kpi b { font-size:19px; display:block; }
  .kpi span { color:var(--muted); font-size:12px; }
  .controls { display:flex; gap:10px; flex-wrap:wrap; align-items:center; padding:14px 28px;
              position:sticky; top:0; background:rgba(251,252,254,.96); backdrop-filter:blur(6px);
              border-bottom:1px solid var(--line); z-index:5; }
  input, select { padding:8px 10px; border:1px solid var(--line); border-radius:8px; background:#fff;
                  color:var(--ink); font-size:13px; }
  input[type=search] { min-width:260px; }
  .count { margin-left:auto; color:var(--muted); font-size:12px; }
  main { padding:0 28px 40px; }
  table { width:100%; border-collapse:collapse; background:var(--panel); margin-top:14px;
          border:1px solid var(--line); border-radius:12px; overflow:hidden; }
  th, td { padding:9px 10px; text-align:left; border-bottom:1px solid var(--line); vertical-align:top; }
  th { font-size:12px; color:var(--muted); font-weight:600; cursor:pointer; user-select:none;
       background:#f7f9fc; white-space:nowrap; position:sticky; top:57px; }
  th:hover { color:var(--ink); }
  tbody tr:hover { background:#f9fbff; }
  td.num { text-align:right; font-variant-numeric:tabular-nums; white-space:nowrap; }
  .mod { font-weight:600; font-family:"DejaVu Sans Mono",monospace; font-size:12.5px; }
  .notes { color:var(--muted); font-size:12px; margin-top:2px; }
  .tag { display:inline-block; padding:2px 7px; border-radius:999px; font-size:11px; font-weight:700; color:#fff; }
  .t-core{background:var(--core)} .t-estable{background:var(--estable)} .t-emergente{background:var(--emergente)}
  .t-riesgo{background:var(--riesgo)} .t-descartado{background:var(--desc)}
  .cat { color:var(--muted); font-size:12px; }
  .flag { color:var(--emergente); font-size:11px; font-weight:600; }
  .warn { color:var(--riesgo); font-size:11px; }
  .reasons { color:var(--riesgo); font-size:11.5px; }
  a { color:var(--estable); text-decoration:none; } a:hover { text-decoration:underline; }
  footer { padding:18px 28px 34px; color:var(--muted); font-size:12px; border-top:1px solid var(--line); }
  @media (max-width:900px){ th:nth-child(6), td:nth-child(6), th:nth-child(7), td:nth-child(7){display:none} input[type=search]{min-width:160px} }
</style>
</head>
<body>
<header>
  <h1>Stock de tecnología Go</h1>
  <div class="sub">Librerías y frameworks con uso real, actividad y señales de riesgo. Datos del __DATE__.</div>
  <div class="kpis" id="kpis"></div>
</header>
<div class="controls">
  <input id="q" type="search" placeholder="Buscar módulo, repo o nota…">
  <select id="cat"><option value="">Todas las categorías</option></select>
  <select id="tier">
    <option value="">Todos los tiers</option>
    <option value="core">core</option><option value="estable">estable</option>
    <option value="emergente">emergente</option><option value="riesgo">riesgo</option>
    <option value="descartado">descartado</option>
  </select>
  <select id="sort">
    <option value="score">Ordenar por score</option>
    <option value="imported_by">Imported by</option>
    <option value="stars">Stars</option>
    <option value="pushed_at">Último push</option>
    <option value="contributors">Contribuidores</option>
  </select>
  <span class="count" id="count"></span>
</div>
<main>
  <table>
    <thead><tr>
      <th data-k="module">Módulo</th>
      <th data-k="category">Categoría</th>
      <th data-k="tier">Tier</th>
      <th data-k="score" class="num">Score</th>
      <th data-k="imported_by" class="num">Imported by</th>
      <th class="num">Δ mes</th>
      <th data-k="stars" class="num">Stars</th>
      <th data-k="contributors" class="num">Contrib.</th>
      <th data-k="pushed_at">Push</th>
      <th>Señales</th>
    </tr></thead>
    <tbody id="rows"></tbody>
  </table>
</main>
<footer>
  <b>Qué mide:</b> imported by (pkg.go.dev, módulos) · stars, contribuidores, commits 52w (GitHub) ·
  CVEs que afectan la última versión (OSV). <b>Qué no:</b> Go no publica descargas por módulo.
  Un push antiguo con uso alto es «bajo mantenimiento», no «muerto». Los descartados se muestran para
  poder explicar por qué.
</footer>
<script>
const DATA = __DATA__;
const fmt = n => n == null ? "—" : n.toLocaleString("es-CL");
const esc = s => (s ?? "").replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
let state = {q:"", cat:"", tier:"", sort:"score", dir:-1};

function kpis() {
  const items = DATA.items;
  const core = items.filter(i => i.tier === "core").length;
  const desc = items.filter(i => i.tier === "descartado").length;
  const imp = items.reduce((a,i) => a + (i.metrics.imported_by || 0), 0);
  document.getElementById("kpis").innerHTML = `
    <div class="kpi"><b>${items.length}</b><span>módulos</span></div>
    <div class="kpi"><b>${core}</b><span>core</span></div>
    <div class="kpi"><b>${desc}</b><span>descartados</span></div>
    <div class="kpi"><b>${fmt(imp)}</b><span>imports sumados</span></div>`;
}

function options() {
  const cats = [...new Set(DATA.items.map(i => i.category).filter(Boolean))].sort();
  const sel = document.getElementById("cat");
  for (const c of cats) { const o = document.createElement("option"); o.value = c; o.textContent = c; sel.append(o); }
}

function filtered() {
  const q = state.q.trim();
  const re = q ? new RegExp("\\b" + q.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"), "i") : null;
  let rows = DATA.items.filter(i => {
    if (state.cat && i.category !== state.cat) return false;
    if (state.tier && i.tier !== state.tier) return false;
    if (!re) return true;
    return re.test(i.module + " " + i.repo + " " + (i.notes || ""));
  });
  const key = state.sort;
  rows.sort((a,b) => {
    const av = key === "score" ? (a.score ?? -1) : key === "pushed_at" ? (a.metrics.pushed_at || "") : (a.metrics[key] ?? -1);
    const bv = key === "score" ? (b.score ?? -1) : key === "pushed_at" ? (b.metrics.pushed_at || "") : (b.metrics[key] ?? -1);
    return (av > bv ? 1 : av < bv ? -1 : 0) * state.dir;
  });
  return rows;
}

function render() {
  const rows = filtered();
  document.getElementById("count").textContent = `${rows.length} de ${DATA.items.length}`;
  document.getElementById("rows").innerHTML = rows.map(i => {
    const m = i.metrics;
    const signals = [];
    if (m.moved_to) signals.push(`<span class="flag">movido</span>`);
    if (i.raw_flags.maintenance_low) signals.push(`<span class="flag">bajo mantenimiento</span>`);
    if (m.license_unknown) signals.push(`<span class="flag">licencia: otra</span>`);
    if ((m.osv_affecting_latest || 0) > 0) signals.push(`<span class="warn">${m.osv_affecting_latest} CVE</span>`);
    if (i.reasons && i.reasons.length) signals.push(`<span class="reasons">${esc(i.reasons.join(" · "))}</span>`);
    const link = m.moved_to || `https://github.com/${i.repo}`;
    return `<tr>
      <td><div class="mod"><a href="${link}" target="_blank" rel="noopener">${esc(i.module)}</a></div>
          <div class="notes">${esc(i.notes)}</div></td>
      <td><span class="cat">${esc(i.category)}</span></td>
      <td><span class="tag t-${i.tier}">${i.tier}</span></td>
      <td class="num">${i.score == null ? "—" : i.score}</td>
      <td class="num">${fmt(m.imported_by)}</td>
      <td class="num">${i.delta && i.delta.imported_by != null ? (i.delta.imported_by > 0 ? "+" : "") + fmt(i.delta.imported_by) : "—"}</td>
      <td class="num">${fmt(m.stars)}</td>
      <td class="num">${fmt(m.contributors)}</td>
      <td>${m.pushed_at ? m.pushed_at.slice(0,10) : "—"}</td>
      <td>${signals.join(" ")}</td>
    </tr>`;
  }).join("");
}

document.getElementById("q").addEventListener("input", e => { state.q = e.target.value; render(); });
document.getElementById("cat").addEventListener("change", e => { state.cat = e.target.value; render(); });
document.getElementById("tier").addEventListener("change", e => { state.tier = e.target.value; render(); });
document.getElementById("sort").addEventListener("change", e => { state.sort = e.target.value; render(); });
document.querySelectorAll("th[data-k]").forEach(th => th.addEventListener("click", () => {
  const k = th.dataset.k;
  if (state.sort === k) state.dir *= -1; else { state.sort = k; state.dir = -1; }
  render();
}));
const params = new URLSearchParams(location.search);
if (params.get("q")) state.q = params.get("q");
if (params.get("cat")) state.cat = params.get("cat");
if (params.get("tier")) state.tier = params.get("tier");
if (params.get("sort")) state.sort = params.get("sort");
kpis(); options();
document.getElementById("q").value = state.q;
document.getElementById("cat").value = state.cat;
document.getElementById("tier").value = state.tier;
document.getElementById("sort").value = state.sort;
render();
</script>
</body>
</html>
"""


def load_history():
    """Devuelve (mes_actual, snapshot_anterior) si existe."""
    files = sorted(glob.glob(os.path.join(ROOT, "data", "history", "*.json")))
    current = datetime.now(timezone.utc).strftime("%Y-%m")
    prev = None
    for path in reversed(files):
        month = os.path.basename(path).replace(".json", "")
        if month < current:
            with open(path, encoding="utf-8") as f:
                prev = (month, json.load(f))
            break
    return current, prev


def main():
    with open(SRC, encoding="utf-8") as f:
        data = json.load(f)
    _, prev = load_history()
    for item in data["items"]:
        m = item["metrics"]
        if prev and item["module"] in prev[1]:
            old = prev[1][item["module"]]
            item["delta"] = {
                "month": prev[0],
                "imported_by": (m["imported_by"] - old["imported_by"])
                if m["imported_by"] is not None and old.get("imported_by") is not None else None,
                "stars": (m["stars"] - old["stars"])
                if m["stars"] is not None and old.get("stars") is not None else None,
            }
        else:
            item["delta"] = None
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    payload = json.dumps({"items": data["items"]}, ensure_ascii=False).replace("</", "<\\/")
    html = TEMPLATE.replace("__DATE__", stamp).replace("__DATA__", payload)
    os.makedirs(DIST, exist_ok=True)
    with open(os.path.join(DIST, "index.html"), "w", encoding="utf-8") as f:
        f.write(html)
    with open(os.path.join(DIST, "data.json"), "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1, ensure_ascii=False)
    print(f"index.html {os.path.getsize(os.path.join(DIST,'index.html'))} bytes · "
          f"{len(data['items'])} filas → {DIST}")


if __name__ == "__main__":
    main()
