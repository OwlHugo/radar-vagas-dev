"""Monthly report: a short Markdown summary built from the weeks of one month, plus a
1080x1350 PNG in the project colors (``radar report --month YYYY-MM``). Nothing is posted
anywhere: the files are written to ``reports/`` for a person to review."""

from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from radar.analysis.trends import load_weeks

MONTHS = [
    "janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto",
    "setembro", "outubro", "novembro", "dezembro",
]  # fmt: skip
WORKPLACE = {"remote": "remoto", "hybrid": "híbrido", "onsite": "presencial",
             "unknown": "desconhecido"}  # fmt: skip
CONTRACT = {"clt": "CLT", "pj": "PJ", "contractor": "contractor", "internship": "estágio",
            "temporary": "temporário", "unknown": "desconhecido"}  # fmt: skip
# project colors (radar/site_template/style.css)
BG, PANEL, LINE, TEXT, MUTED, ACCENT, ALERT = (
    "#0E0F14", "#14161D", "#262A36", "#E7E8EE", "#9CA1B5", "#8B7CF6", "#F5B544",
)  # fmt: skip


def weeks_of_month(year: int, month: int) -> list[str]:
    """ISO weeks ("YYYY-WW") whose Thursday falls inside the month."""
    day = date(year, month, 1)
    day += timedelta(days=(3 - day.weekday()) % 7)  # first Thursday
    out = []
    while day.month == month:
        iso = day.isocalendar()
        out.append(f"{iso.year}-{iso.week:02d}")
        day += timedelta(days=7)
    return out


def _month_weeks(weeks: dict[str, dict[str, Any]], year: int, month: int) -> list[str]:
    return [w for w in weeks_of_month(year, month) if w in weeks]


def _mean_techs(weeks: dict[str, dict[str, Any]], names: list[str]) -> dict[str, float]:
    """Average weekly count per technology (the same job stays open for weeks, so a sum
    would count it again every week)."""
    total: dict[str, float] = {}
    for w in names:
        for tech, n in weeks[w]["by_tech"].items():
            total[tech] = total.get(tech, 0) + int(n) / len(names)
    return total


def _share(counts: dict[str, int], labels: dict[str, str]) -> str:
    n = sum(counts.values())
    if not n:
        return "sem dados"
    return ", ".join(
        f"{labels.get(k, k)} {v / n * 100:.0f}%"
        for k, v in sorted(counts.items(), key=lambda kv: (kv[0] == "unknown", -kv[1]))
    )


def _top_row(tech: str, techs: dict[str, float], prev: dict[str, float]) -> dict[str, Any]:
    old = prev.get(tech)
    change = round((techs[tech] - old) / old * 100, 1) if old else None
    return {"tech": tech, "jobs": round(techs[tech]), "change_pct": change}


def month_numbers(history_dir: Path, year: int, month: int) -> dict[str, Any]:
    """The numbers of the month. Raises ``FileNotFoundError`` if no week of it exists."""
    weeks = load_weeks(history_dir)
    names = _month_weeks(weeks, year, month)
    if not names:
        raise FileNotFoundError(f"no history week for {year}-{month:02d} in {history_dir}")
    prev_y, prev_m = (year - 1, 12) if month == 1 else (year, month - 1)
    prev_names = _month_weeks(weeks, prev_y, prev_m)
    techs = _mean_techs(weeks, names)
    prev = _mean_techs(weeks, prev_names) if prev_names else {}
    top = sorted(techs, key=lambda t: (-techs[t], t.lower()))[:10]
    last = weeks[names[-1]]
    return {
        "year": year,
        "month": month,
        "weeks": names,
        "totals": {w: int(weeks[w].get("total") or 0) for w in names},
        "first_date": weeks[next(iter(weeks))].get("generated"),
        "history_weeks": len(weeks),
        "top": [_top_row(t, techs, prev) for t in top],
        "has_previous": bool(prev_names),
        "last": last,
    }


def monthly_report(
    history_dir: Path, year: int, month: int, extras: dict[str, Any] | None = None
) -> str:
    """Markdown with: total jobs per week, top 10 technologies of the month with change vs the
    previous month, remote x hybrid x on-site share, CLT x PJ x contractor share, and how many
    jobs informed a salary. Raises ``FileNotFoundError`` if no week of the month exists.

    ``extras`` (optional) adds the BRL x USD comparison (``currency``), the companies ranking
    (``companies``) and the eval summary (``eval``) from ``data/``."""
    m = month_numbers(history_dir, year, month)
    extras = extras or {}
    last = m["last"]
    total = int(last.get("total") or 0) or 1
    with_salary = int(last.get("with_salary") or 0)
    name = f"{MONTHS[month - 1]}/{year}"
    lines = [f"# Radar de vagas dev — {name}", ""]
    if len(m["weeks"]) == 1:
        lines += [
            f"> **Primeira semana.** O histórico começa em {_br(m['first_date'])}: este relatório "
            "tem uma coleta só, então não há tendência nem comparação com o mês anterior. Os "
            "números são uma fotografia, não um movimento.",
            "",
        ]
    lines += ["## Números", "", "| semana ISO | vagas abertas a quem mora no Brasil |", "|---|---|"]
    lines += [f"| {w} | {n:,} |".replace(",", ".") for w, n in m["totals"].items()]
    lines += ["", "**Top 10 tecnologias** (média de vagas por semana no mês):", ""]
    for i, t in enumerate(m["top"], 1):
        change = (
            f" ({'+' if t['change_pct'] > 0 else ''}{t['change_pct']}% sobre o mês anterior)"
            if t["change_pct"] is not None
            else ""
        )
        lines.append(
            f"{i}. {t['tech']}: {t['jobs']} vagas ({t['jobs'] / total * 100:.0f}%){change}"
        )
    if not m["has_previous"]:
        lines += ["", "Sem mês anterior no histórico: a variação aparece a partir do próximo mês."]
    lines += [
        "",
        f"**Modelo de trabalho** (semana {m['weeks'][-1]}, {total} vagas): "
        + _share(last.get("by_workplace") or {}, WORKPLACE)
        + ".",
        "",
        "**Contrato**: " + _share(last.get("by_contract") or {}, CONTRACT) + ".",
        "",
        f"**Salário informado**: {with_salary} de {total} vagas "
        f"({with_salary / total * 100:.0f}%).",
    ]
    cur = extras.get("currency")
    if cur:
        lines += ["", *_currency_lines(cur)]
    lines += ["", "## Achados", ""]
    lines += [f"{i}. {f}" for i, f in enumerate(findings(m, extras), 1)]
    lines += ["", "## Método", "", *METHOD, "", "## Limitações", "", *limitations(m, extras), ""]
    return "\n".join(lines)


METHOD = [
    "- Coleta semanal automática (GitHub Actions, segunda-feira) em APIs públicas de vagas e "
    "páginas de carreira (Greenhouse, Lever, Ashby, InHire, Recrutei, 123Vagas, GeekHunter, "
    "ProgramaThor, Himalayas, Remote OK, Remotive, GitHub, Hacker News). LinkedIn, Indeed, "
    "Glassdoor, Catho, Gupy e Remotar não são coletados.",
    "- Só entram vagas de tecnologia abertas a quem mora no Brasil; duplicatas entre fontes "
    "e marcas da mesma empresa são juntadas.",
    "- Modelo, contrato, nível, área, tecnologias e inglês saem de regras sobre o texto "
    '(a coleta no GitHub não usa IA). Sem certeza, o campo fica "desconhecido" e é contado.',
    "- Uma vaga fica aberta várias semanas: os números do mês são a média por semana (top "
    "tecnologias) e a última semana do mês (participações), nunca a soma.",
    "- Dados e contagens para baixar em `data/export/` (CSV e Parquet).",
]


def limitations(m: dict[str, Any], extras: dict[str, Any]) -> list[str]:
    out = []
    if m["history_weeks"] < 2:
        out.append(
            f"- Histórico de {m['history_weeks']} semana: sem tendência ainda (começa em "
            f"{_br(m['first_date'])})."
        )
    ev = extras.get("eval")
    if ev and ev.get("rules"):
        acc = ev["rules"]
        out.append(
            "- A classificação erra: acerto das regras num gabarito de "
            f"{ev['rules']['n']} vagas — nível {acc['accuracy']['level'] * 100:.0f}%, área "
            f"{acc['accuracy']['area'] * 100:.0f}%, modelo "
            f"{acc['accuracy']['workplace'] * 100:.0f}% (detalhes em eval/report.md)."
        )
    failed = [
        r["source"]
        for r in (extras.get("run") or {}).get("sources", [])
        if not r.get("ok") and not r.get("skipped_reason")
    ]
    if failed:
        out.append(
            f"- Na última coleta falhou: {', '.join(failed)} (fora do ar ou lenta); as vagas "
            "dessa fonte não entraram nesta semana, então o total está abaixo do normal."
        )
    out += [
        "- Não é o mercado todo: só as fontes coletadas, com peso maior para quem publica em "
        "ATS (empresas médias e grandes) e para vagas remotas internacionais.",
        "- Salário só quando a vaga informa, uma minoria; a amostra vai junto de cada número.",
        "- Contagem por fonte varia: se uma fonte sai do ar numa semana, o total cai.",
    ]
    return out


def _br(iso: str | None) -> str:
    return date.fromisoformat(iso).strftime("%d/%m/%Y") if iso else "—"


def _money(v: float | None, cur: str) -> str:
    if v is None:
        return "—"
    s = f"{v:,.0f}".replace(",", ".")
    return ("R$ " if cur == "BRL" else "US$ ") + s


def _currency_lines(cur: dict[str, Any]) -> list[str]:
    g = {x["currency"]: x for x in cur["groups"]}
    b, u = g.get("BRL", {}), g.get("USD", {})
    fx = cur.get("fx")
    out = [
        f"**Brasil × dólar** (vagas que informam salário; mediana por mês): "
        f"{b.get('jobs', 0)} em R$, mediana {_money(b.get('median_monthly'), 'BRL')}; "
        f"{u.get('jobs', 0)} em US$, mediana {_money(u.get('median_monthly'), 'USD')}"
    ]
    if fx and u.get("median_monthly_brl"):
        out[0] += (
            f" (≈ {_money(u['median_monthly_brl'], 'BRL')} com o dólar a R$ "
            + f"{fx['rate']:.4f}".replace(".", ",")
            + f", PTAX venda do Banco Central de {_br(fx['date'])})"
        )
    out[0] += (
        f". Pedem inglês: {b.get('english_required_pct') or 0:.0f}% das em R$ e "
        f"{u.get('english_required_pct') or 0:.0f}% das em US$."
    )
    return out


def findings(m: dict[str, Any], extras: dict[str, Any]) -> list[str]:
    """3 to 5 plain statements straight from the numbers (no guessing)."""
    last = m["last"]
    total = int(last.get("total") or 0)
    out: list[str] = []
    if m["top"] and total:
        t1 = m["top"][0]
        ahead = (
            f", à frente de {m['top'][1]['tech']} ({m['top'][1]['jobs']})"
            if len(m["top"]) > 1
            else ""
        )
        out.append(
            f"{t1['tech']} é a tecnologia mais pedida: aparece em "
            f"{t1['jobs'] / total * 100:.0f}% das vagas ({t1['jobs']} de {total}){ahead}."
        )
    wp = last.get("by_workplace") or {}
    known = sum(v for k, v in wp.items() if k != "unknown")
    if known:
        out.append(
            f"{wp.get('remote', 0) / known * 100:.0f}% das vagas com modelo conhecido são "
            f"remotas ({wp.get('remote', 0)} de {known})."
        )
    cur = extras.get("currency")
    if cur:
        g = {x["currency"]: x for x in cur["groups"]}
        b, u = g.get("BRL", {}), g.get("USD", {})
        if b.get("median_monthly") and u.get("median_monthly_brl"):
            ratio = u["median_monthly_brl"] / b["median_monthly"]
            out.append(
                f"Vaga paga em dólar paga, na mediana, {ratio:.1f}× a paga em real".replace(
                    ".", ","
                )
                + ", convertido "
                f"pelo câmbio do dia — mas {u.get('english_required_pct') or 0:.0f}% delas "
                f"pedem inglês (contra {b.get('english_required_pct') or 0:.0f}% das em R$). "
                f"Amostra pequena: {b.get('jobs')} e {u.get('jobs')} vagas com salário."
            )
    ct = last.get("by_contract") or {}
    if total and ct:
        out.append(
            f"{ct.get('unknown', 0) / total * 100:.0f}% das vagas não dizem se são CLT ou PJ "
            f"de forma clara; entre as que dizem, CLT {ct.get('clt', 0)}, PJ {ct.get('pj', 0)}, "
            f"contractor {ct.get('contractor', 0)}."
        )
    co = extras.get("companies")
    if co and co.get("by_open"):
        top = co["by_open"][:3]
        out.append(
            "Quem mais tem vagas abertas: "
            + ", ".join(f"{c['company']} ({c['jobs']})" for c in top)
            + f", entre {co['companies_with_jobs']} empresas com vaga."
        )
    return out[:5]


def load_extras(data_dir: Path) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, name in (("currency", "currency.json"), ("companies", "companies.json"),
                      ("eval", "eval.json"), ("run", "last-run.json")):  # fmt: skip
        path = data_dir / name
        if path.exists():
            out[key] = json.loads(path.read_text("utf-8"))
    return out


def render_png(history_dir: Path, year: int, month: int, extras: dict[str, Any], out: Path) -> Path:
    """1080x1350 image for a LinkedIn post (written to disk only, never posted)."""
    from PIL import Image, ImageDraw, ImageFont

    m = month_numbers(history_dir, year, month)
    last = m["last"]
    total = int(last.get("total") or 0)
    img = Image.new("RGB", (1080, 1350), BG)
    d = ImageDraw.Draw(img)

    assets = Path(__file__).resolve().parents[1] / "assets"  # Inter, SIL OFL (assets/OFL.txt)

    def font(size: int, bold: bool = False) -> Any:
        return ImageFont.truetype(str(assets / f"Inter-{600 if bold else 400}.ttf"), size)

    d.rounded_rectangle((72, 72, 120, 120), radius=12, fill=ACCENT)
    d.ellipse((84, 84, 108, 108), outline=BG, width=4)
    d.text((140, 74), "Radar de vagas dev", font=font(34, True), fill=TEXT)
    d.text(
        (140, 114), "vagas de tecnologia abertas a quem mora no Brasil", font=font(22), fill=MUTED
    )
    d.text((72, 190), f"{MONTHS[month - 1].capitalize()} de {year}", font=font(56, True), fill=TEXT)
    d.text((72, 270), f"{total:,}".replace(",", "."), font=font(120, True), fill=ACCENT)
    d.text((72, 410), f"vagas abertas na semana {m['weeks'][-1]}", font=font(28), fill=MUTED)

    d.text((72, 480), "Tecnologias mais pedidas", font=font(30, True), fill=TEXT)
    top = m["top"][:8]
    peak = max(t["jobs"] for t in top) or 1
    y = 535
    for t in top:
        d.text((72, y), t["tech"], font=font(26), fill=TEXT)
        w = int(620 * t["jobs"] / peak)
        d.rounded_rectangle((290, y + 6, 290 + w, y + 28), radius=4, fill=ACCENT)
        d.text((300 + w + 10, y), f"{t['jobs'] / total * 100:.0f}%", font=font(24), fill=MUTED)
        y += 52

    wp = last.get("by_workplace") or {}
    known = sum(v for k, v in wp.items() if k != "unknown") or 1
    cur = {x["currency"]: x for x in (extras.get("currency") or {}).get("groups", [])}
    boxes = [
        (f"{wp.get('remote', 0) / known * 100:.0f}%", "remotas (entre as de\nmodelo conhecido)"),
    ]
    b, u = cur.get("BRL", {}), cur.get("USD", {})
    if b.get("median_monthly"):
        boxes.append(
            (_money(b["median_monthly"], "BRL"), f"mediana/mês em R$\n({b['jobs']} vagas)")
        )
    if u.get("median_monthly_brl"):
        boxes.append(
            (
                _money(u["median_monthly_brl"], "BRL"),
                f"mediana/mês das em\nUS$, em reais ({u['jobs']} vagas)",
            )
        )
    x = 72
    bw = (1080 - 144 - 24 * (len(boxes) - 1)) // len(boxes)
    for big, small in boxes:
        d.rounded_rectangle((x, 975, x + bw, 1150), radius=14, fill=PANEL, outline=LINE, width=2)
        d.text((x + 22, 995), big, font=font(40, True), fill=ALERT)
        d.multiline_text((x + 22, 1060), small, font=font(20), fill=MUTED, spacing=6)
        x += bw + 24

    fx = (extras.get("currency") or {}).get("fx")
    note = (
        f"Primeira semana: o histórico começa em {_br(m['first_date'])}."
        if m["history_weeks"] < 2
        else f"{len(m['weeks'])} semanas no mês."
    )
    if fx:
        note += f" Dólar a R$ {fx['rate']:.2f} (PTAX {_br(fx['date'])}).".replace(".", ",", 1)
    d.text((72, 1185), note, font=font(22), fill=TEXT)
    d.text(
        (72, 1222),
        "Fontes públicas de vagas; classificação por regras (pode errar).",
        font=font(20),
        fill=MUTED,
    )
    d.line((72, 1270, 1008, 1270), fill=LINE, width=2)
    d.text(
        (72, 1286), "Radar de vagas dev · dados abertos em CSV e Parquet", font=font(20), fill=MUTED
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out, "PNG", optimize=True)
    return out


def write_month(root: Path, year: int, month: int) -> tuple[Path, Path]:
    data_dir = root / "data"
    extras = load_extras(data_dir)
    text = monthly_report(data_dir / "history", year, month, extras)
    md = root / "reports" / f"{year}-{month:02d}.md"
    md.parent.mkdir(exist_ok=True)
    md.write_text(text, encoding="utf-8")
    png = render_png(data_dir / "history", year, month, extras, md.with_suffix(".png"))
    return md, png
