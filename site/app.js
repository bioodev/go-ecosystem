"use strict";

const DATA_URL = "./data.json";
const state = { q: "", cat: "", tier: "", kind: "", sort: "score", dir: -1, data: null };

const $ = (sel) => document.querySelector(sel);
const fmt = (n) => (n == null ? "—" : n.toLocaleString("es-CL"));
const esc = (s) =>
  String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

function fmtDate(iso) {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleDateString("es-CL", { year: "numeric", month: "long", day: "numeric" });
}

function tierClass(tier) {
  return "tag t-" + (["core", "estable", "emergente", "riesgo", "descartado"].includes(tier) ? tier : "desc");
}

function kpis(items) {
  const core = items.filter((i) => i.tier === "core").length;
  const libs = items.filter((i) => (i.kind || "lib") === "lib").length;
  const apps = items.length - libs;
  const imports = items.reduce((a, i) => a + (i.metrics.imported_by || 0), 0);
  $("#kpis").innerHTML = `
    <div class="kpi"><b>${items.length}</b><span>entradas</span></div>
    <div class="kpi"><b>${libs}</b><span>librerías</span></div>
    <div class="kpi"><b>${apps}</b><span>apps y servidores</span></div>
    <div class="kpi"><b>${core}</b><span>core</span></div>
    <div class="kpi"><b>${fmt(imports)}</b><span>imports sumados</span></div>`;
}

function bars(items) {
  const top = items
    .filter((i) => i.metrics.imported_by)
    .sort((a, b) => b.metrics.imported_by - a.metrics.imported_by)
    .slice(0, 10);
  const max = top[0]?.metrics.imported_by || 1;
  $("#bars").innerHTML = top
    .map(
      (i) => `<div class="bar-row">
        <div class="bar-name" title="${esc(i.module)}">${esc(i.module.replace("github.com/", ""))}</div>
        <div class="bar-track"><div class="bar-fill" style="width:${Math.max(2, (i.metrics.imported_by / max) * 100)}%"></div></div>
        <div class="bar-val">${fmt(i.metrics.imported_by)}</div>
      </div>`
    )
    .join("");
}

function options(items) {
  const cats = [...new Set(items.map((i) => i.category).filter(Boolean))].sort();
  const sel = $("#cat");
  for (const c of cats) {
    const o = document.createElement("option");
    o.value = c;
    o.textContent = c;
    sel.append(o);
  }
}

function matcher(query) {
  const q = query.trim();
  if (!q) return null;
  const re = new RegExp("\\b" + q.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"), "i");
  return (item) => re.test(item.module + " " + item.repo + " " + (item.notes || ""));
}

function filtered() {
  const match = matcher(state.q);
  const rows = state.data.items.filter((i) => {
    if (state.cat && i.category !== state.cat) return false;
    if (state.tier && i.tier !== state.tier) return false;
    if (state.kind && (i.kind || "lib") !== state.kind) return false;
    return !match || match(i);
  });
  const key = state.sort;
  const val = (i) =>
    key === "score"
      ? i.score ?? -1
      : key === "pushed_at"
      ? i.metrics.pushed_at || ""
      : i.metrics[key] ?? -1;
  rows.sort((a, b) => (val(a) > val(b) ? 1 : val(a) < val(b) ? -1 : 0) * state.dir);
  return rows;
}

function signals(i) {
  const m = i.metrics;
  const out = [];
  if (m.moved_to) out.push(`<span class="flag">movido</span>`);
  if (i.raw_flags?.maintenance_low) out.push(`<span class="flag">bajo mantenimiento</span>`);
  if (m.license_unknown) out.push(`<span class="flag">licencia: otra</span>`);
  if ((m.osv_affecting_latest || 0) > 0)
    out.push(`<span class="warn">${m.osv_affecting_latest} CVE</span>`);
  if (i.reasons?.length) out.push(`<span class="reasons">${esc(i.reasons.join(" · "))}</span>`);
  return out.join(" ");
}

function delta(i) {
  const d = i.delta?.imported_by;
  if (d == null) return `<span class="delta-flat">—</span>`;
  if (d === 0) return `<span class="delta-flat">0</span>`;
  return `<span class="${d > 0 ? "delta-up" : ""}">${d > 0 ? "+" : ""}${fmt(d)}</span>`;
}


const PERMISSIVE = new Set(["MIT", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause", "ISC", "Unlicense", "0BSD"]);
const COPYLEFT = new Set(["GPL-2.0", "GPL-3.0", "AGPL-3.0", "LGPL-2.1", "LGPL-3.0", "MPL-2.0"]);
const TIERS = ["core", "estable", "emergente", "riesgo", "descartado"];

function median(xs) {
  if (!xs.length) return null;
  const s = [...xs].sort((a, b) => a - b);
  const m = Math.floor(s.length / 2);
  return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2;
}

function pct(n, total) {
  return total ? Math.round((n / total) * 100) + "%" : "—";
}

function donut(segs, total) {
  const size = 148, stroke = 17, r = (size - stroke) / 2, c = 2 * Math.PI * r;
  let off = 0;
  const arcs = segs.filter((s) => s.value > 0).map((s) => {
    const len = c * (s.value / total);
    const el = `<circle class="arc s-${s.key}" r="${r}" cx="${size / 2}" cy="${size / 2}"
      fill="none" stroke-width="${stroke}" stroke-dasharray="${len} ${c - len}"
      stroke-dashoffset="${-off}" transform="rotate(-90 ${size / 2} ${size / 2})"></circle>`;
    off += len;
    return el;
  }).join("");
  return `<svg class="donut" viewBox="0 0 ${size} ${size}" role="img" aria-label="${fmt(total)} en total">
    <circle class="arc-bg" r="${r}" cx="${size / 2}" cy="${size / 2}" fill="none" stroke-width="${stroke}"></circle>
    ${arcs}
    <text x="50%" y="50%" text-anchor="middle" dominant-baseline="central" class="donut-total">${fmt(total)}</text>
  </svg>`;
}

function gauge(label, n, total) {
  const p = total ? Math.round((n / total) * 100) : 0;
  return `<div class="gauge">
    <div class="g-head"><span>${label}</span><b>${p}%</b></div>
    <div class="g-track"><i style="width:${p}%"></i></div>
    <em>${n}/${total}</em>
  </div>`;
}

function renderStats(rows) {
  const titles = { app: "Apps y servidores en números", lib: "Librerías en números" };
  $("#stats-title").textContent = titles[state.kind] || "El conjunto en números";
  $("#stats-sub").textContent = rows.length
    ? `${rows.length} entradas con los filtros activos. Los gráficos también filtran: pulsa un segmento o una categoría.`
    : "Sin entradas con esos filtros.";
  if (!rows.length) {
    $("#stats").innerHTML = `<p class="empty">Sin datos para ese filtro.</p>`;
    return;
  }

  const tCount = Object.fromEntries(TIERS.map((t) => [t, rows.filter((i) => i.tier === t).length]));
  const tierSegs = TIERS.map((t) => ({ key: t, label: t, value: tCount[t] }));
  const tiersCard = `<div class="stat">
    <h3>Estado</h3>
    <div class="chart-row">
      ${donut(tierSegs, rows.length)}
      <div class="legend vert">${TIERS.map((t) => `
        <button class="leg" data-filter-tier="${t}">
          <i class="dot s-${t}"></i><span>${t}</span><b>${tCount[t]}</b>
          <em>${pct(tCount[t], rows.length)}</em>
        </button>`).join("")}</div>
    </div>
  </div>`;

  const alive = rows.filter((i) => i.raw_flags?.push_days != null && i.raw_flags.push_days <= 90).length;
  const rel = rows.filter((i) => i.raw_flags?.release_within_year).length;
  const cve = rows.filter((i) => (i.metrics.osv_affecting_latest || 0) > 0).length;
  const healthCard = `<div class="stat">
    <h3>Salud</h3>
    ${gauge("push ≤ 90 días", alive, rows.length)}
    ${gauge("release ≤ 12 meses", rel, rows.length)}
    ${gauge("con CVE vigente", cve, rows.length)}
  </div>`;

  const stars = rows.map((i) => i.metrics.stars).filter((n) => n != null);
  const contribs = rows.map((i) => i.metrics.contributors).filter((n) => n != null);
  const totalStars = stars.reduce((a, b) => a + b, 0);
  const scaleCard = `<div class="stat">
    <h3>Escala</h3>
    <div class="triplet">
      <div><b>${fmt(median(stars))}</b><span>stars (mediana)</span><em>${fmt(totalStars)} en total</em></div>
      <div><b>${fmt(median(contribs))}</b><span>contribuidores (mediana)</span><em>por proyecto</em></div>
      <div><b>${rows.filter((i) => i.metrics.archived).length}</b><span>archivadas</span><em>${rows.filter((i) => i.metrics.moved_to).length} movidas</em></div>
    </div>
  </div>`;

  const lic = { permisivas: 0, copyleft: 0, "sin declarar": 0 };
  for (const i of rows) {
    const l = i.metrics.license;
    if (!l || l === "NOASSERTION") lic["sin declarar"]++;
    else if (COPYLEFT.has(l)) lic.copyleft++;
    else if (PERMISSIVE.has(l)) lic.permisivas++;
    else lic["sin declarar"]++;
  }
  const licSegs = [
    { key: "permisivas", label: "permisivas", value: lic.permisivas },
    { key: "copyleft", label: "copyleft", value: lic.copyleft },
    { key: "sindeclarar", label: "sin declarar", value: lic["sin declarar"] },
  ];
  const licCard = `<div class="stat">
    <h3>Licencias</h3>
    <div class="chart-row">
      ${donut(licSegs, rows.length)}
      <div class="legend vert">
        ${licSegs.map((s) => `<div class="leg static"><i class="dot l-${s.key}"></i><span>${s.label}</span><b>${s.value}</b><em>${pct(s.value, rows.length)}</em></div>`).join("")}
      </div>
    </div>
    <p class="stat-note">Copyleft fuerte (GPL/AGPL) condiciona el uso comercial.</p>
  </div>`;

  const cats = {};
  for (const i of rows) {
    const c = i.category || "—";
    cats[c] = cats[c] || { lib: 0, app: 0 };
    cats[c][i.kind === "app" ? "app" : "lib"]++;
  }
  const topCats = Object.entries(cats)
    .map(([c, v]) => ({ c, ...v, total: v.lib + v.app }))
    .sort((a, b) => b.total - a.total)
    .slice(0, 9);
  const maxCat = topCats[0]?.total || 1;
  const catsCard = `<div class="stat span2">
    <h3>Categorías <span class="h3-hint">librerías vs apps · pulsa para filtrar</span></h3>
    <div class="catbars">${topCats.map(({ c, lib, app, total }) => `
      <button class="catbar" data-filter-cat="${esc(c)}" title="${esc(c)}: ${lib} librerías, ${app} apps">
        <span class="cb-name">${esc(c)}</span>
        <span class="cb-track" style="width:${(total / maxCat) * 100}%">
          ${lib ? `<i class="cb-lib" style="flex:${lib}"></i>` : ""}
          ${app ? `<i class="cb-app" style="flex:${app}"></i>` : ""}
        </span>
        <span class="cb-val">${lib + app}</span>
      </button>`).join("")}
    </div>
  </div>`;

  const topStars = [...rows].filter((i) => i.metrics.stars != null)
    .sort((a, b) => b.metrics.stars - a.metrics.stars).slice(0, 5);
  const topScore = [...rows].filter((i) => i.score != null)
    .sort((a, b) => b.score - a.score).slice(0, 5);
  const list = (arr, val) => `<ol class="mini">${arr.map((i) => `<li>
      <a href="${esc(i.metrics.moved_to || "https://github.com/" + i.repo)}" target="_blank" rel="noopener noreferrer">${esc(i.module.replace("github.com/", ""))}</a>
      <span>${val(i)}</span></li>`).join("")}</ol>`;
  const topCard = `<div class="stat span2">
    <h3>Las que más pesan</h3>
    <div class="twolists">
      <div><h4>Por stars</h4>${list(topStars, (i) => fmt(i.metrics.stars))}</div>
      <div><h4>Por score</h4>${list(topScore, (i) => i.score)}</div>
    </div>
  </div>`;

  $("#stats").innerHTML = tiersCard + healthCard + scaleCard + licCard + catsCard + topCard;

  // Los gráficos también filtran.
  document.querySelectorAll("[data-filter-tier]").forEach((el) => {
    el.addEventListener("click", () => {
      const t = el.dataset.filterTier;
      state.tier = state.tier === t ? "" : t;
      $("#tier").value = state.tier;
      render();
    });
  });
  document.querySelectorAll("[data-filter-cat]").forEach((el) => {
    el.addEventListener("click", () => {
      const c = el.dataset.filterCat;
      state.cat = state.cat === c ? "" : c;
      $("#cat").value = state.cat;
      render();
    });
  });
}

function syncURL() {
  try {
    const p = new URLSearchParams();
    if (state.q) p.set("q", state.q);
    if (state.cat) p.set("cat", state.cat);
    if (state.tier) p.set("tier", state.tier);
    if (state.kind) p.set("kind", state.kind);
    if (state.sort !== "score") p.set("sort", state.sort);
    const qs = p.toString();
    history.replaceState(null, "", qs ? "?" + qs : location.pathname);
  } catch (e) {
    /* file:// o navegador sin history: no es crítico */
  }
}

function renderTabs(items) {
  const libs = items.filter((i) => (i.kind || "lib") === "lib").length;
  const defs = [
    ["", "Todo", items.length],
    ["lib", "Librerías", libs],
    ["app", "Apps y servidores", items.length - libs],
  ];
  $("#tabs").innerHTML = defs.map(([k, label, n]) => `
    <button class="tab${state.kind === k ? " active" : ""}" data-kind="${k}" role="tab" aria-selected="${state.kind === k}">
      ${label} <span>${n}</span>
    </button>`).join("");
  $("#tabs").querySelectorAll("button").forEach((b) => {
    b.addEventListener("click", () => {
      state.kind = b.dataset.kind;
      renderTabs(items);
      render();
    });
  });
}

function render() {
  const rows = filtered();
  $("#count").textContent = `${rows.length} de ${state.data.items.length}`;
  renderStats(rows);
  syncURL();
  if (!rows.length) {
    $("#rows").innerHTML = `<tr><td colspan="10" class="empty">Sin resultados para ese filtro.</td></tr>`;
    return;
  }
  $("#rows").innerHTML = rows
    .map((i) => {
      const m = i.metrics;
      const kind = i.kind || "lib";
      const link = m.moved_to || `https://github.com/${i.repo}`;
      const release = m.latest_release
        ? `<span class="fine"> · ${esc(m.latest_release)}</span>`
        : "";
      return `<tr>
        <td class="cell-mod" data-label="Módulo">
          <div class="mod"><span class="kind k-${kind}" title="${kind === "app" ? "app o servidor: no es un paquete importable" : "librería importable"}">${kind}</span><a href="${esc(link)}" target="_blank" rel="noopener noreferrer">${esc(i.module)}</a>${release}</div>
          <div class="notes">${esc(i.notes || "")}</div>
        </td>
        <td data-label="Categoría"><span class="cat">${esc(i.category || "—")}</span></td>
        <td data-label="Tier"><span class="${tierClass(i.tier)}">${esc(i.tier)}</span></td>
        <td class="num" data-label="Score">${i.score == null ? "—" : i.score}</td>
        <td class="num" data-label="Imported by">${fmt(m.imported_by)}</td>
        <td class="num" data-label="Δ mes">${delta(i)}</td>
        <td class="num" data-label="Stars">${fmt(m.stars)}</td>
        <td class="num" data-label="Contribuidores">${fmt(m.contributors)}</td>
        <td data-label="Último push">${m.pushed_at ? m.pushed_at.slice(0, 10) : "—"}</td>
        <td class="cell-signals" data-label="Señales">${signals(i)}</td>
      </tr>`;
    })
    .join("");
}

function readParams() {
  const p = new URLSearchParams(location.search);
  state.q = p.get("q") || "";
  state.cat = p.get("cat") || "";
  state.tier = p.get("tier") || "";
  state.kind = p.get("kind") || "";
  state.sort = p.get("sort") || "score";
  $("#q").value = state.q;
  $("#sort").value = state.sort;
}

function wire() {
  $("#q").addEventListener("input", (e) => {
    state.q = e.target.value;
    render();
  });
  $("#cat").addEventListener("change", (e) => {
    state.cat = e.target.value;
    render();
  });
  $("#tier").addEventListener("change", (e) => {
    state.tier = e.target.value;
    render();
  });
  $("#sort").addEventListener("change", (e) => {
    state.sort = e.target.value;
    state.dir = -1;
    render();
  });
  document.querySelectorAll("th[data-k]").forEach((th) =>
    th.addEventListener("click", () => {
      const k = th.dataset.k;
      if (state.sort === k) state.dir *= -1;
      else {
        state.sort = k;
        state.dir = k === "module" || k === "category" || k === "tier" || k === "pushed_at" ? 1 : -1;
      }
      render();
    })
  );
}

async function init() {
  try {
    const res = await fetch(DATA_URL, { cache: "no-cache" });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    state.data = await res.json();
  } catch (err) {
    $("#rows").innerHTML = `<tr><td colspan="10" class="empty">
      No se pudo cargar <code>data.json</code> (${esc(err.message)}).<br>
      Si abriste el archivo con <code>file://</code>, usa <code>./preview.sh</code>:
      el navegador bloquea <code>fetch</code> local.
    </td></tr>`;
    $("#count").textContent = "sin datos";
    return;
  }

  readParams();
  kpis(state.data.items);
  bars(state.data.items);
  options(state.data.items);
  renderTabs(state.data.items);
  $("#generated").textContent = fmtDate(state.data.meta?.generated_at);
  $("#total").textContent = state.data.items.length;
  const w = state.data.meta?.weights;
  if (w) {
    $("#weights").textContent =
      "Pesos: " +
      Object.entries(w)
        .map(([k, v]) => `${k} ${v}`)
        .join(" · ") +
      `. Umbrales: core ≥ ${state.data.meta.thresholds.core}, estable ≥ ${state.data.meta.thresholds.stable}, emergente ≥ ${state.data.meta.thresholds.emerging}.`;
  }
  $("#cat").value = state.cat;
  $("#tier").value = state.tier;
  wire();
  render();
}

init();
