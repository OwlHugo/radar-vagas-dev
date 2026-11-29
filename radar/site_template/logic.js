/* Radar de vagas dev — pure helpers, shared by the page (app.js) and the tests (node). */
"use strict";

/* Normalized company name, so "Acme Ltda." and "ACME" count as one company. */
function companyKey(name) {
  return (name || "")
    .normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase()
    .replace(/\b(ltda|s\.?a|inc|llc|ltd|gmbh|eireli|me|corp|co)\b\.?/g, " ")
    .replace(/[^a-z0-9]+/g, " ").trim();
}

/* At most `cap` jobs per company in the list, keeping the order. The other jobs of a
   company are counted in `hidden` (company key -> how many). Companies in `expanded`
   show everything. cap <= 0 turns the limit off. */
function capPerCompany(list, cap, expanded = new Set()) {
  if (!cap || cap <= 0) return { shown: list.slice(), hidden: new Map() };
  const seen = new Map();
  const shown = [];
  const hidden = new Map();
  for (const j of list) {
    const k = companyKey(j.company);
    const n = (seen.get(k) || 0) + 1;
    seen.set(k, n);
    if (n <= cap || expanded.has(k)) shown.push(j);
    else hidden.set(k, (hidden.get(k) || 0) + 1);
  }
  return { shown, hidden };
}

/* A chart is redundant when the active filter (or the list itself) leaves a single value
   for its dimension: with "Remoto" selected the remote/hybrid/on-site chart is one bar. */
function redundantCharts(filters, list) {
  const out = new Set();
  for (const dim of ["workplace", "contract"]) {
    const picked = filters[dim];
    if (picked && picked.size === 1) { out.add(dim); continue; }
    const values = new Set(list.map((j) => j[dim]).filter((v) => v !== "unknown"));
    if (list.length && values.size <= 1 && list.every((j) => j[dim] !== "unknown")) out.add(dim);
  }
  return out;
}

if (typeof module !== "undefined") module.exports = { companyKey, capPerCompany, redundantCharts };
