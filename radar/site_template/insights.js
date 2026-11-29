/* Phase 3 sections: trend, BRL x USD, who hires the most, open data. Each one hides itself
   when its data file is missing, so the page never shows an empty box. */
(() => {
  const $ = (id) => document.getElementById(id);
  const el = (tag, attrs = {}, ...children) => {
    const n = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) {
      if (k === "text") n.textContent = v; else if (v !== null && v !== undefined) n.setAttribute(k, v);
    }
    for (const c of children) n.append(c);
    return n;
  };
  const svg = (tag, attrs = {}) => {
    const n = document.createElementNS("http://www.w3.org/2000/svg", tag);
    for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v);
    return n;
  };
  const nf = (v, d = 0) => (v == null ? "—" : Number(v).toLocaleString("pt-BR", { maximumFractionDigits: d }));
  const isoDate = (s) => (s ? new Date(s + "T12:00:00").toLocaleDateString("pt-BR") : "—");
  const get = (p) => fetch(p, { cache: "no-store" }).then((r) => (r.ok ? r.json() : null)).catch(() => null);

  /* ---------- trend ---------- */
  function line(box, weeks, counts) {
    const W = 520, H = 150, P = 26;
    const peak = Math.max(1, ...counts);
    const x = (i) => (weeks.length === 1 ? W / 2 : P + (i * (W - 2 * P)) / (weeks.length - 1));
    const y = (v) => H - P - (v / peak) * (H - 2 * P);
    const s = svg("svg", { viewBox: `0 0 ${W} ${H}`, class: "spark", role: "img", "aria-label": "vagas por semana" });
    s.append(svg("line", { x1: P, x2: W - P, y1: H - P, y2: H - P, class: "axis" }));
    if (counts.length > 1) {
      s.append(svg("polyline", { points: counts.map((v, i) => `${x(i)},${y(v)}`).join(" "), class: "ln" }));
    }
    counts.forEach((v, i) => {
      s.append(svg("circle", { cx: x(i), cy: y(v), r: 3.5, class: "pt" }));
      const t = svg("text", { x: x(i), y: y(v) - 8, class: "lbl" }); t.textContent = v; s.append(t);
      const w = svg("text", { x: x(i), y: H - 8, class: "wk" }); w.textContent = weeks[i]; s.append(w);
    });
    box.replaceChildren(s);
  }
  function trend(t) {
    if (!t || !t.weeks || !t.weeks.length) return;
    const sel = $("trend-tech");
    const names = Object.keys(t.series);
    sel.replaceChildren(...names.map((n) => el("option", { value: n, text: n })));
    const draw = () => {
      const counts = t.series[sel.value] || [];
      if (t.weeks.length < 2) {
        $("trend-chart").replaceChildren(el("div", { class: "big" }, el("b", { text: nf(counts[0]) }),
          ` vagas pedem ${sel.value} na semana ${t.weeks[0]} (${nf((counts[0] / t.totals[0]) * 100, 0)}% do total)`));
      } else line($("trend-chart"), t.weeks, counts);
    };
    sel.addEventListener("change", draw);
    draw();
    const mv = $("trend-movers");
    if (!t.movers) {
      mv.replaceChildren(el("p", { class: "notice", text: `O histórico começa em ${isoDate(t.first_date)}: com uma semana só ainda não dá para dizer o que subiu ou caiu. A comparação aparece a partir da segunda coleta semanal.` }));
    } else {
      const row = (r) => el("li", {}, el("b", { text: r.tech }), ` ${r.share_pp > 0 ? "+" : ""}${nf(r.share_pp, 1)} p.p. (${r.prev} → ${r.last} vagas)`);
      mv.replaceChildren(
        el("div", {}, el("h3", { text: "mais subiu" }), el("ol", {}, ...t.movers.up.map(row))),
        el("div", {}, el("h3", { text: "mais caiu" }), el("ol", {}, ...t.movers.down.map(row))),
        el("p", { class: "hint", text: `Semana ${t.movers.from} → ${t.movers.to}, pela participação no total da semana (p.p. = pontos percentuais), só tecnologias com 20+ vagas.` }));
    }
    $("trend-note").textContent = `Semanas: ${t.weeks.join(", ")} · vagas por semana: ${t.totals.map((v) => nf(v)).join(", ")}.`;
    $("trend").hidden = false;
  }

  /* ---------- BRL x USD ---------- */
  function currency(c) {
    if (!c || !c.groups) return;
    const g = Object.fromEntries(c.groups.map((x) => [x.currency, x]));
    const B = g.BRL || {}, U = g.USD || {};
    const money = (v, cur) => (v == null ? "—" : (cur === "BRL" ? "R$\u00a0" : "US$\u00a0") + nf(v));
    const techs = (x) => (x.top_techs || []).slice(0, 3).map(([t, n]) => `${t} (${n})`).join(", ") || "—";
    const lv = (x) => Object.entries(x.levels || {}).filter(([k]) => k !== "unknown").slice(0, 3).map(([k, n]) => `${k} ${n}`).join(", ") || "—";
    const rows = [
      ["vagas com salário", nf(B.jobs), nf(U.jobs)],
      ["mediana por mês", money(B.median_monthly, "BRL"), money(U.median_monthly, "USD")],
      ["faixa do meio (25%–75%)", `${money(B.p25_monthly, "BRL")} a ${money(B.p75_monthly, "BRL")}`, `${money(U.p25_monthly, "USD")} a ${money(U.p75_monthly, "USD")}`],
      ["mediana convertida em R$", "—", money(U.median_monthly_brl, "BRL")],
      ["pedem inglês", B.english_required_pct == null ? "—" : nf(B.english_required_pct, 0) + "%", U.english_required_pct == null ? "—" : nf(U.english_required_pct, 0) + "%"],
      ["níveis mais comuns", lv(B), lv(U)],
      ["tecnologias mais pedidas", techs(B), techs(U)],
    ];
    $("fx-table").replaceChildren(
      el("thead", {}, el("tr", {}, el("th", { text: "" }), el("th", { text: "pagas em R$" }), el("th", { text: "pagas em US$" }))),
      el("tbody", {}, ...rows.map((r) => el("tr", {}, ...r.map((v, i) => el(i ? "td" : "th", { text: v }))))));
    const fx = c.fx;
    $("fx-note").textContent = (fx
      ? `Câmbio usado: US$ 1 = R$ ${nf(fx.rate, 4)} (PTAX venda do Banco Central, ${isoDate(fx.date)}). `
      : "Sem câmbio do Banco Central nesta rodada: a linha em R$ das vagas em dólar fica vazia. ") +
      `Só ${nf(c.with_salary)} das ${nf(c.total_jobs)} vagas informam salário (${nf(c.with_salary - (B.jobs || 0) - (U.jobs || 0))} em outra moeda); o ponto médio de mínimo e máximo, por mês (ano ÷ 12, hora × 168).`;
    $("fx").hidden = false;
  }

  /* ---------- who hires the most ---------- */
  function companies(c) {
    if (!c || !c.by_open || !c.by_open.length) return;
    const li = (name, extra) => el("li", {}, el("span", { class: "co-name", text: name }), el("span", { class: "co-v", text: extra }));
    $("co-open").replaceChildren(...c.by_open.slice(0, 10).map((r) => li(r.company, `${r.jobs} vagas`)));
    if (c.weeks_known < 2) {
      $("co-streak").replaceChildren(el("li", { class: "notice", text: `Precisa de duas semanas ou mais: o histórico tem ${c.weeks_known}.` }));
    } else {
      $("co-streak").replaceChildren(...c.by_streak.slice(0, 10).map((r) => li(r.company, `${r.weeks} sem. · ${r.jobs_now} agora`)));
    }
    $("co-note").textContent = `Vagas abertas na última coleta (${c.week}), depois de juntar duplicatas. Semanas seguidas: quantas coletas semanais, até a última, tiveram pelo menos uma vaga da empresa — o histórico tem ${c.weeks_known} semana(s), então hoje o máximo é ${c.weeks_known}.`;
    $("companies").hidden = false;
  }

  /* ---------- open data ---------- */
  function downloads(m) {
    if (!m || !m.files) return;
    $("dl-list").replaceChildren(...m.files.map((f) =>
      el("li", {}, el("a", { href: "data/export/" + f.name, download: f.name, text: f.name }), ` — ${f.what} (${nf(f.rows)} linhas, ${nf(f.bytes / 1024, 0)} KB)`)));
    $("dl-note").textContent = `Gerado em ${isoDate(m.generated)}. Metadados e contagens; nunca o texto das vagas. Os dados de cada vaga continuam das fontes originais (veja a licença em docs/dados-abertos.md).`;
    $("download").hidden = false;
  }

  Promise.all([get("data/trends.json"), get("data/currency.json"), get("data/companies.json"), get("data/export/manifest.json")])
    .then(([t, c, co, m]) => { trend(t); currency(c); companies(co); downloads(m); });
})();
