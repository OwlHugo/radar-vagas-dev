/* "Quanto vale minha stack": what you know -> jobs that match, salary range of those that
   say it, and the next technology that would add the most matching jobs. Runs only in the
   browser; the pure part (stackValue) is exported for the node tests. */
"use strict";

const STACK_LEVELS = ["intern", "junior", "mid", "senior", "lead"];

/* Same normalization as the page: BRL per month, USD per year (hour: 168 h/month). */
function stackSalary(j, cur) {
  if (j.salary_currency !== cur) return null;
  const vals = [j.salary_min, j.salary_max].filter((v) => v);
  if (!vals.length) return null;
  let mid = vals.reduce((a, b) => a + b, 0) / vals.length;
  const p = j.salary_period || (cur === "BRL" ? "month" : "year");
  if (cur === "BRL") { if (p === "year") mid /= 12; else if (p === "hour") mid *= 168; }
  else { if (p === "month") mid *= 12; else if (p === "hour") mid *= 168 * 12; }
  return mid;
}

function median(xs) {
  if (!xs.length) return null;
  const s = xs.slice().sort((a, b) => a - b);
  const m = Math.floor(s.length / 2);
  return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2;
}

function quantile(xs, q) {
  if (!xs.length) return null;
  const s = xs.slice().sort((a, b) => a - b);
  return s[Math.min(s.length - 1, Math.max(0, Math.round(q * (s.length - 1))))];
}

/* A job matches when it lists at least one technology, at least half of its technologies
   are known (minShare), the level is not above the person's (unknown passes), English is
   not required when the person has none, and the work model is one of the chosen ones
   (none chosen = any; unknown passes). */
function stackMatches(j, p, known) {
  const techs = j.techs || [];
  if (!techs.length) return false;
  const hit = techs.filter((t) => known.has(t)).length;
  if (!hit || hit / techs.length < (p.minShare ?? 0.5)) return false;
  if (p.level && j.level && j.level !== "unknown") {
    if (STACK_LEVELS.indexOf(j.level) > STACK_LEVELS.indexOf(p.level)) return false;
  }
  if (p.english === false && j.english === "yes") return false;
  if (p.workplace && p.workplace.length && j.workplace !== "unknown" && !p.workplace.includes(j.workplace)) return false;
  return true;
}

function salaryRange(list, cur) {
  const vals = list.map((j) => stackSalary(j, cur)).filter((v) => v != null);
  return { n: vals.length, p25: quantile(vals, 0.25), median: median(vals), p75: quantile(vals, 0.75) };
}

/* profile: {techs: [...], level, english: bool, workplace: [...]} */
function stackValue(jobs, profile, top = 5) {
  const known = new Set(profile.techs || []);
  const base = jobs.filter((j) => stackMatches(j, profile, known));
  const candidates = new Set();
  for (const j of jobs) for (const t of j.techs || []) if (!known.has(t)) candidates.add(t);
  const next = [];
  if (known.size) {
    for (const t of candidates) {
      const plus = new Set(known); plus.add(t);
      const list = jobs.filter((j) => stackMatches(j, profile, plus));
      const gain = list.length - base.length;
      if (gain > 0) next.push({ tech: t, gain, jobs: list.length, median_brl: salaryRange(list, "BRL").median });
    }
  }
  next.sort((a, b) => b.gain - a.gain || (b.median_brl || 0) - (a.median_brl || 0) || a.tech.localeCompare(b.tech));
  return {
    matches: base.length,
    brl: salaryRange(base, "BRL"),
    usd: salaryRange(base, "USD"),
    next: next.slice(0, top),
  };
}

if (typeof module !== "undefined") module.exports = { stackValue, stackMatches, stackSalary, median };

if (typeof document !== "undefined") {
  (() => {
    const $ = (id) => document.getElementById(id);
    const nf = (v) => (v == null ? "—" : Math.round(v).toLocaleString("pt-BR"));
    const box = $("stack");
    if (!box) return;
    let JOBS = [];
    const picked = new Set();
    function profile() {
      return {
        techs: [...picked],
        level: $("st-level").value || null,
        english: $("st-english").checked,
        workplace: [...document.querySelectorAll("#st-workplace input:checked")].map((i) => i.value),
      };
    }
    function render() {
      const out = $("st-out");
      if (!picked.size) { out.textContent = "Marque as tecnologias que você sabe."; return; }
      const r = stackValue(JOBS, profile());
      const lines = [
        `<p><strong>${r.matches}</strong> de ${JOBS.length.toLocaleString("pt-BR")} vagas casam com o seu perfil.</p>`,
        `<p>Salário das que informam: R$ ${nf(r.brl.p25)}–${nf(r.brl.p75)}/mês (mediana R$ ${nf(r.brl.median)}, ${r.brl.n} vagas)` +
          ` · US$ ${nf(r.usd.p25)}–${nf(r.usd.p75)}/ano (mediana US$ ${nf(r.usd.median)}, ${r.usd.n} vagas)</p>`,
      ];
      if (r.next.length) {
        lines.push("<p>O que aprender a seguir:</p><ol>" + r.next.map((n) =>
          `<li><strong>${n.tech}</strong>: +${n.gain} vagas (${n.jobs} no total; mediana R$ ${nf(n.median_brl)}/mês)</li>`).join("") + "</ol>");
      }
      out.innerHTML = lines.join("");
    }
    fetch("data/jobs-latest.json", { cache: "no-store" }).then((r) => (r.ok ? r.json() : null)).then((d) => {
      if (!d || !d.jobs) return;
      JOBS = d.jobs;
      const counts = new Map();
      for (const j of JOBS) for (const t of j.techs || []) counts.set(t, (counts.get(t) || 0) + 1);
      const chips = $("st-techs");
      for (const [t] of [...counts].sort((a, b) => b[1] - a[1]).slice(0, 60)) {
        const b = document.createElement("button");
        b.type = "button"; b.className = "pill"; b.textContent = t;
        b.addEventListener("click", () => {
          if (picked.has(t)) picked.delete(t); else picked.add(t);
          b.classList.toggle("on", picked.has(t)); render();
        });
        chips.append(b);
      }
      for (const id of ["st-level", "st-english"]) $(id).addEventListener("change", render);
      for (const i of document.querySelectorAll("#st-workplace input")) i.addEventListener("change", render);
      box.hidden = false;
      render();
    }).catch(() => {});
  })();
}
