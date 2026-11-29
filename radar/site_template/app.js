/* Radar de vagas dev — static page. Plain JS, no build step. */
"use strict";

const LABELS = {
  workplace: { remote: "Remoto", hybrid: "Híbrido", onsite: "Presencial", unknown: "Desconhecido" },
  contract: { clt: "CLT", pj: "PJ", contractor: "Contractor", internship: "Estágio", unknown: "Desconhecido" },
  level: { intern: "Estágio", junior: "Júnior", mid: "Pleno", senior: "Sênior", lead: "Lead/Staff", unknown: "Desconhecido" },
  area: {
    backend: "Back-end", frontend: "Front-end", fullstack: "Full stack", mobile: "Mobile", data: "Dados",
    "ai-ml": "IA/ML", devops: "DevOps/SRE", qa: "QA", security: "Segurança", games: "Games",
    embedded: "Embarcados", unknown: "Desconhecido",
  },
  origin: { br: "Brasileira", foreign: "De fora", unknown: "Desconhecido" },
  english: { yes: "Sim", no: "Não", unknown: "Desconhecido" },
};
const FACETS = ["workplace", "contract", "level", "area", "origin", "english"];
const PAGE = 60;
const CAP = 3; // jobs per company in the list while "no máximo 3 por empresa" is on

const state = {
  q: "", techs: new Set(), days: "", sources: new Set(),
  workplace: new Set(), contract: new Set(), level: new Set(), area: new Set(),
  origin: new Set(), english: new Set(),
  salOnly: false, salCur: "BRL", salMin: "", salMax: "", uf: "", city: "", shown: PAGE,
  cap: true, expanded: new Set(),
};

let JOBS = [];
let SOURCES = {};
const $ = (id) => document.getElementById(id);
const el = (tag, attrs = {}, ...children) => {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") n.className = v;
    else if (k === "text") n.textContent = v;
    else if (k.startsWith("on")) n.addEventListener(k.slice(2), v);
    else n.setAttribute(k, v);
  }
  for (const c of children) if (c != null) n.append(c);
  return n;
};
const fold = (s) => (s || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
const fmtDate = (iso) => (iso ? new Date(iso + "T12:00:00").toLocaleDateString("pt-BR") : "—");
const count = (arr, keyFn) => {
  const m = new Map();
  for (const x of arr) for (const k of [].concat(keyFn(x))) m.set(k, (m.get(k) || 0) + 1);
  return [...m.entries()].sort((a, b) => b[1] - a[1]);
};

/* salary normalized: BRL per month, USD per year */
function salaryValue(j, cur) {
  if (j.salary_currency !== cur) return null;
  const vals = [j.salary_min, j.salary_max].filter((v) => v);
  if (!vals.length) return null;
  let mid = vals.reduce((a, b) => a + b, 0) / vals.length;
  const p = j.salary_period || (cur === "BRL" ? "month" : "year");
  if (cur === "BRL") { if (p === "year") mid /= 12; else if (p === "hour") mid *= 168; }
  else { if (p === "month") mid *= 12; else if (p === "hour") mid *= 2000; }
  return mid;
}

function jobDate(j) { return j.posted_at || j.first_seen; }

function matches(j, skip = null) {
  if (state.q) {
    const words = fold(state.q).split(/\s+/).filter(Boolean);
    const t = fold(j.title);
    if (!words.every((w) => t.includes(w))) return false;
  }
  for (const t of state.techs) if (!j.techs.includes(t)) return false;
  if (state.days) {
    const limit = Date.now() - Number(state.days) * 86400000;
    if (new Date(jobDate(j) + "T23:59:59").getTime() < limit) return false;
  }
  if (skip !== "source" && state.sources.size && !j.sources.some((s) => state.sources.has(s))) return false;
  for (const f of FACETS) if (skip !== f && state[f].size && !state[f].has(j[f])) return false;
  if (state.salOnly || state.salMin || state.salMax) {
    const v = salaryValue(j, state.salCur);
    if (v == null) return false;
    if (state.salMin && v < Number(state.salMin)) return false;
    if (state.salMax && v > Number(state.salMax)) return false;
  }
  if (state.uf && j.state !== state.uf) return false;
  if (state.city && j.city !== state.city) return false;
  return true;
}

/* ---------- URL hash <-> state (lets a filtered view be shared) ---------- */
function writeHash() {
  const p = new URLSearchParams();
  if (state.q) p.set("q", state.q);
  if (state.techs.size) p.set("tech", [...state.techs].join(","));
  if (state.days) p.set("days", state.days);
  if (state.sources.size) p.set("source", [...state.sources].join(","));
  for (const f of FACETS) if (state[f].size) p.set(f, [...state[f]].join(","));
  if (state.salOnly) p.set("sal", "1");
  if (state.salCur !== "BRL") p.set("cur", state.salCur);
  if (state.salMin) p.set("min", state.salMin);
  if (state.salMax) p.set("max", state.salMax);
  if (state.uf) p.set("uf", state.uf);
  if (state.city) p.set("city", state.city);
  if (!state.cap) p.set("cap", "0");
  const h = p.toString();
  history.replaceState(null, "", h ? "#" + h : location.pathname);
}
function readHash() {
  const p = new URLSearchParams(location.hash.slice(1));
  const set = (k) => new Set((p.get(k) || "").split(",").filter(Boolean));
  state.q = p.get("q") || "";
  state.techs = set("tech");
  state.days = p.get("days") || "";
  state.sources = set("source");
  for (const f of FACETS) state[f] = set(f);
  state.salOnly = p.get("sal") === "1";
  state.salCur = p.get("cur") || "BRL";
  state.salMin = p.get("min") || "";
  state.salMax = p.get("max") || "";
  state.uf = p.get("uf") || "";
  state.city = p.get("city") || "";
  state.cap = p.get("cap") !== "0";
  state.expanded = new Set();
}

/* ---------- filter widgets ---------- */
function renderFacet(f) {
  const box = $("f-" + f);
  box.replaceChildren();
  const counts = new Map(count(JOBS.filter((j) => matches(j, f)), (j) => j[f]));
  for (const key of Object.keys(LABELS[f])) {
    const n = counts.get(key) || 0;
    if (!n && !state[f].has(key)) continue;
    box.append(el("button", {
      type: "button", class: "pill" + (state[f].has(key) ? " on" : ""),
      onclick: () => { toggle(state[f], key); update(); },
    }, LABELS[f][key], el("span", { class: "n", text: String(n) })));
  }
}
function renderSourcesFacet() {
  const box = $("f-source");
  box.replaceChildren();
  for (const [s, n] of count(JOBS.filter((j) => matches(j, "source")), (j) => j.sources)) {
    box.append(el("button", {
      type: "button", class: "pill" + (state.sources.has(s) ? " on" : ""),
      onclick: () => { toggle(state.sources, s); update(); },
    }, (SOURCES[s] && SOURCES[s].label) || s, el("span", { class: "n", text: String(n) })));
  }
}
function renderTechs() {
  const box = $("techs");
  const needle = fold($("tech-search").value);
  box.replaceChildren();
  const current = JOBS.filter((j) => matches(j));
  const counts = new Map(count(current, (j) => j.techs));
  const all = count(JOBS, (j) => j.techs).map(([t]) => t);
  const list = all
    .filter((t) => !needle || fold(t).includes(needle))
    .sort((a, b) => (state.techs.has(b) - state.techs.has(a)) || ((counts.get(b) || 0) - (counts.get(a) || 0)));
  for (const t of list.slice(0, needle ? 80 : 40)) {
    const n = counts.get(t) || 0;
    box.append(el("button", {
      type: "button", class: "pill" + (state.techs.has(t) ? " on" : ""),
      onclick: () => { toggle(state.techs, t); update(); },
    }, t, el("span", { class: "n", text: String(n) })));
  }
}
function renderPlaces() {
  const ufSel = $("state"), citySel = $("city");
  const local = JOBS.filter((j) => j.workplace !== "remote" && j.state);
  const ufs = count(local, (j) => j.state).map(([u]) => u).sort();
  ufSel.replaceChildren(el("option", { value: "", text: "estado" }), ...ufs.map((u) => el("option", { value: u, text: u })));
  ufSel.value = state.uf;
  const cities = count(local.filter((j) => !state.uf || j.state === state.uf), (j) => j.city || []).map(([c]) => c).sort();
  citySel.replaceChildren(el("option", { value: "", text: "cidade" }), ...cities.map((c) => el("option", { value: c, text: c })));
  citySel.value = state.city;
}
function toggle(set, v) { if (set.has(v)) set.delete(v); else set.add(v); state.shown = PAGE; }

/* ---------- charts ---------- */
function bars(target, rows, { alt = false, labels = null, max = 10 } = {}) {
  const box = $(target);
  box.replaceChildren();
  // "unknown" goes last and muted: it is a real answer ("rules were not sure"), not a category
  const known = rows.filter(([k]) => k !== "unknown");
  const top = known.slice(0, max).concat(rows.filter(([k]) => k === "unknown"));
  if (!top.length) { box.append(el("div", { class: "empty", text: "sem dados no recorte" })); return; }
  const peak = Math.max(...top.map((r) => r[1]));
  for (const [k, v] of top) {
    const fill = el("div", { class: "fill" });
    fill.style.width = ((v / peak) * 100).toFixed(1) + "%";
    box.append(el("div", { class: "bar" + (alt ? " alt" : "") + (k === "unknown" ? " muted" : "") },
      el("span", { class: "name", text: (labels && labels[k]) || k, title: (labels && labels[k]) || k }),
      el("div", { class: "track" }, fill),
      el("span", { class: "v", text: String(v) })));
  }
}
const BANDS = {
  BRL: [[0, 3000], [3000, 6000], [6000, 10000], [10000, 15000], [15000, 20000], [20000, 30000], [30000, Infinity]],
  USD: [[0, 30000], [30000, 60000], [60000, 90000], [90000, 120000], [120000, 160000], [160000, 200000], [200000, Infinity]],
};
function bandLabel(cur, lo, hi) {
  const f = (v) => (v >= 1000 ? Math.round(v / 1000) + "k" : String(v));
  const sym = cur === "BRL" ? "R$" : "US$";
  return hi === Infinity ? `${sym} ${f(lo)}+` : `${sym} ${f(lo)}–${f(hi)}`;
}
function salaryChart(list) {
  const cur = state.salCur;
  const vals = list.map((j) => salaryValue(j, cur)).filter((v) => v != null);
  const other = cur === "BRL" ? "USD" : "BRL";
  const otherN = list.filter((j) => salaryValue(j, other) != null).length;
  const hint = otherN ? ` · ${otherN} em ${other === "USD" ? "US$" : "R$"}: troque a moeda no filtro` : "";
  $("ch-sal-note").textContent = `(${cur === "BRL" ? "R$/mês" : "US$/ano"}: ${vals.length} com salário${hint})`;
  const rows = BANDS[cur].map(([lo, hi]) => [bandLabel(cur, lo, hi), vals.filter((v) => v >= lo && v < hi).length]);
  const box = $("ch-salary");
  if (!vals.length) { box.replaceChildren(el("div", { class: "empty", text: "nenhuma vaga com salário no recorte" })); return; }
  const peak = Math.max(...rows.map((r) => r[1]), 1);
  box.replaceChildren(...rows.map(([k, v]) => {
    const fill = el("div", { class: "fill" });
    fill.style.width = ((v / peak) * 100).toFixed(1) + "%";
    return el("div", { class: "bar alt" }, el("span", { class: "name", text: k }), el("div", { class: "track" }, fill), el("span", { class: "v", text: String(v) }));
  }));
}

/* ---------- list ---------- */
function money(j) {
  const cur = j.salary_currency;
  if (!cur || !(j.salary_min || j.salary_max)) return null;
  const sym = cur === "BRL" ? "R$" : cur === "USD" ? "US$" : cur + " ";
  const n = (v) => Math.round(v).toLocaleString("pt-BR");
  const per = { month: "/mês", year: "/ano", hour: "/h" }[j.salary_period] || "";
  if (j.salary_min && j.salary_max && j.salary_min !== j.salary_max) return `${sym} ${n(j.salary_min)}–${n(j.salary_max)}${per}`;
  return `${sym} ${n(j.salary_min || j.salary_max)}${per}`;
}
function jobItem(j, hiddenSame = 0) {
  const tags = el("div", { class: "tags" });
  const add = (text, cls = "") => tags.append(el("span", { class: "tag " + cls, text }));
  if (j.workplace !== "unknown") add(LABELS.workplace[j.workplace]);
  if (j.contract !== "unknown") add(LABELS.contract[j.contract]);
  if (j.level !== "unknown") add(LABELS.level[j.level]);
  if (j.area !== "unknown") add(LABELS.area[j.area]);
  if (j.english === "yes") add("inglês");
  if (j.workplace !== "remote" && (j.city || j.state)) add([j.city, j.state].filter(Boolean).join(" / "));
  const m = money(j);
  if (m) add(m, "sal");
  // selected technologies first, so a filtered job always shows why it matched
  const techs = [...j.techs].sort((a, b) => state.techs.has(b) - state.techs.has(a));
  for (const t of techs.slice(0, 8)) add(t, state.techs.has(t) ? "t on" : "t");
  if (techs.length > 8) add(`+${techs.length - 8}`, "t");
  for (const s of j.sources) {
    const meta = SOURCES[s] || {};
    // followable link back to the source listing (required by Remote OK / Remotive / Himalayas)
    tags.append(el("span", { class: "tag src" }, el("a", { href: j.urls[s] || j.url, target: "_blank", rel: "noopener", text: "via " + (meta.label || s) })));
  }
  const co = el("div", { class: "co", text: j.company + (j.origin === "foreign" ? " · de fora" : j.origin === "br" ? " · BR" : "") });
  if (hiddenSame) {
    const k = companyKey(j.company);
    co.append(" ", el("button", {
      type: "button", class: "link more-co",
      onclick: () => { state.expanded.add(k); update(); },
    }, `+${hiddenSame} desta empresa`));
  }
  return el("li", { class: "job" },
    el("div", {},
      el("h3", {}, el("a", { href: j.url, target: "_blank", rel: "noopener", text: j.title })),
      co),
    el("div", { class: "date", text: fmtDate(jobDate(j)) }),
    tags);
}

/* ---------- external search links (no scraping, only links) ---------- */
function externalLinks() {
  const kw = [state.q, ...state.techs].filter(Boolean).join(" ") || "desenvolvedor";
  const li = new URL("https://www.linkedin.com/jobs/search/");
  li.searchParams.set("keywords", kw);
  li.searchParams.set("location", state.city ? `${state.city}, Brasil` : "Brasil");
  const wt = { onsite: "1", remote: "2", hybrid: "3" };
  const wts = [...state.workplace].map((w) => wt[w]).filter(Boolean);
  if (wts.length) li.searchParams.set("f_WT", wts.join(","));
  const exp = { intern: "1", junior: "2", mid: "3", senior: "4", lead: "5" };
  const exps = [...state.level].map((l) => exp[l]).filter(Boolean);
  if (exps.length) li.searchParams.set("f_E", exps.join(","));
  if (state.days) li.searchParams.set("f_TPR", "r" + Number(state.days) * 86400);
  $("go-linkedin").href = li.toString();

  const ind = new URL("https://br.indeed.com/jobs");
  const indQ = [kw];
  if (state.contract.has("pj")) indQ.push("PJ");
  if (state.contract.has("clt")) indQ.push("CLT");
  ind.searchParams.set("q", indQ.join(" "));
  ind.searchParams.set("l", state.city || state.uf || (state.workplace.size === 1 && state.workplace.has("remote") ? "Remoto" : "Brasil"));
  if (state.days) ind.searchParams.set("fromage", state.days);
  $("go-indeed").href = ind.toString();
}

/* ---------- main update ---------- */
function update() {
  writeHash();
  const list = JOBS.filter((j) => matches(j));
  $("count").textContent = list.length.toLocaleString("pt-BR");
  FACETS.forEach(renderFacet);
  renderSourcesFacet();
  renderTechs();
  renderPlaces();
  for (const b of $("days").children) b.classList.toggle("on", b.dataset.v === state.days);
  $("q").value = state.q;
  $("sal-only").checked = state.salOnly;
  $("sal-cur").value = state.salCur;
  $("sal-min").value = state.salMin;
  $("sal-max").value = state.salMax;

  bars("ch-tech", count(list, (j) => j.techs), { max: 12 });
  bars("ch-workplace", count(list, (j) => j.workplace), { labels: LABELS.workplace });
  bars("ch-contract", count(list, (j) => j.contract), { labels: LABELS.contract });
  salaryChart(list);
  // a chart the filter reduces to one bar says nothing: hide it
  const redundant = redundantCharts(state, list);
  $("card-workplace").hidden = redundant.has("workplace");
  $("card-contract").hidden = redundant.has("contract");

  const { shown, hidden } = capPerCompany(list, state.cap ? CAP : 0, state.expanded);
  const lastOf = new Map();
  shown.forEach((j, i) => lastOf.set(companyKey(j.company), i));
  const page = shown.slice(0, state.shown);
  const ol = $("jobs");
  ol.replaceChildren(...page.map((j, i) => {
    const k = companyKey(j.company);
    return jobItem(j, lastOf.get(k) === i ? hidden.get(k) || 0 : 0);
  }));
  const nHidden = [...hidden.values()].reduce((a, b) => a + b, 0);
  $("cap").checked = state.cap;
  $("cap-note").textContent = nHidden ? `${nHidden.toLocaleString("pt-BR")} vagas escondidas pelo limite` : "";
  $("more").style.display = shown.length > state.shown ? "block" : "none";
  externalLinks();
}

function header(run) {
  $("updated").textContent = run ? new Date(run.finished_at).toLocaleString("pt-BR") : "—";
  $("total").textContent = JOBS.length.toLocaleString("pt-BR");
  const box = $("sources");
  box.replaceChildren(el("span", { class: "lead", text: "Última rodada, vagas por fonte (antes de tirar repetidas):" }));
  const runSources = ((run && run.sources) || []).slice().sort((a, b) => (!!a.skipped_reason - !!b.skipped_reason) || (b.kept - a.kept));
  for (const s of runSources) {
    const meta = SOURCES[s.source] || {};
    let cls = "src", note = String(s.kept);
    if (s.skipped_reason) { cls += " skip"; note = "desligada"; }
    else if (!s.ok) { cls += " fail"; note = "falhou"; }
    const chip = el("span", { class: cls, title: s.skipped_reason || s.error || `${s.raw} coletadas, ${s.kept} mantidas` },
      meta.label || s.source, el("b", { text: note }));
    box.append(chip);
  }
  const attr = $("attribution");
  attr.replaceChildren("Fontes: ");
  const credited = Object.entries(SOURCES).filter(([, m]) => m.active);
  credited.forEach(([, m], i) => {
    attr.append(el("a", { href: m.homepage, target: "_blank", rel: "noopener", text: m.attribution || m.label }));
    if (i < credited.length - 1) attr.append(" · ");
  });
  attr.append(". Vagas remotas do Remote OK, Remotive e Himalayas aparecem com link para o anúncio original nessas fontes.");
}

/* ---------- "acerto por campo": the eval summary ---------- */
const EVAL_FIELDS = [
  ["contract", "Contrato"], ["level", "Nível"], ["area", "Área"], ["workplace", "Modelo"],
  ["english", "Inglês pedido"], ["origin", "Empresa BR/fora"],
];
function evalBlock(ev) {
  const box = $("eval");
  if (!ev || !ev.rules || !ev.rules.n) { box.hidden = true; return; }
  const pct = (v) => (v == null ? "—" : Math.round(v * 100) + "%");
  const ai = ev.ai, base = ev.rules_same || ev.rules, alone = ev.ai_alone;
  const cell = (sc, k) => (sc ? `${pct(sc.accuracy[k])} · ${pct(sc.coverage ? sc.coverage[k] : null)}` : "—");
  const rows = EVAL_FIELDS.map(([k, label]) =>
    el("tr", {}, el("td", { text: label }), el("td", { text: cell(base, k) }),
      el("td", { text: cell(ai, k) }), el("td", { text: cell(alone, k) })));
  const f1 = (sc) => (sc ? pct(sc.techs.f1) : "—");
  rows.push(el("tr", {}, el("td", { text: "Tecnologias (F1)" }), el("td", { text: f1(base) }),
    el("td", { text: f1(ai) }), el("td", { text: f1(alone) })));
  $("eval-table").replaceChildren(
    el("thead", {}, el("tr", {}, el("th", { text: "campo" }), el("th", { text: "regras" }),
      el("th", { text: "regras + IA" }), el("th", { text: "só IA" }))),
    el("tbody", {}, ...rows));
  $("eval-note").textContent =
    `Cada célula: acerto · cobertura (% respondido, sem "desconhecido"). Todas as colunas sobre as mesmas ${base.n} vagas reais ` +
    `de um gabarito de ${ev.gold_total}, rotulado por um agente de IA vaga a vaga (não por uma pessoa). ` +
    `A coleta semanal no GitHub roda só com regras (o GitHub Models não responde mais); os números de IA vêm de um teste local com qwen2.5:7b. ` +
    `Atualizado em ${new Date(ev.generated_at).toLocaleDateString("pt-BR")}.`;
  box.hidden = false;
}

async function main() {
  const get = (p) => fetch(p, { cache: "no-store" }).then((r) => (r.ok ? r.json() : null)).catch(() => null);
  const [jobs, run, sources, ev] = await Promise.all([get("data/jobs-latest.json"), get("data/last-run.json"), get("data/sources.json"), get("data/eval.json")]);
  JOBS = (jobs && jobs.jobs) || [];
  SOURCES = sources || {};
  readHash();
  header(run);
  evalBlock(ev);
  $("cap").addEventListener("change", (e) => { state.cap = e.target.checked; state.expanded.clear(); update(); });
  $("q").addEventListener("input", (e) => { state.q = e.target.value; state.shown = PAGE; update(); });
  $("tech-search").addEventListener("input", renderTechs);
  $("tech-clear").addEventListener("click", () => { state.techs.clear(); update(); });
  for (const b of $("days").children) b.addEventListener("click", () => { state.days = b.dataset.v; update(); });
  $("sal-only").addEventListener("change", (e) => { state.salOnly = e.target.checked; update(); });
  $("sal-cur").addEventListener("change", (e) => { state.salCur = e.target.value; update(); });
  $("sal-min").addEventListener("change", (e) => { state.salMin = e.target.value; update(); });
  $("sal-max").addEventListener("change", (e) => { state.salMax = e.target.value; update(); });
  $("state").addEventListener("change", (e) => { state.uf = e.target.value; state.city = ""; update(); });
  $("city").addEventListener("change", (e) => { state.city = e.target.value; update(); });
  $("more").addEventListener("click", () => { state.shown += PAGE; update(); });
  $("reset").addEventListener("click", () => { location.hash = ""; readHash(); update(); });
  window.addEventListener("hashchange", () => { readHash(); update(); });
  update();
}
main();
