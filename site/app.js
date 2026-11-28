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

function render() {
  const rows = filtered();
  $("#count").textContent = `${rows.length} de ${state.data.items.length}`;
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
  $("#kind").addEventListener("change", (e) => {
    state.kind = e.target.value;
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
  $("#kind").value = state.kind;
  wire();
  render();
}

init();
