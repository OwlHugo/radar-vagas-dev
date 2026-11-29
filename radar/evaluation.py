"""``radar eval``: how often the classification agrees with the hand-checked gold set.

The gold set (``eval/gold.jsonl``) holds only ids, urls and the expected fields. The posting
texts come from the raw dump of the last collection (``.cache/raw-latest.jsonl.gz``, never
committed); postings that closed since the gold set was made are counted as "not found".

Measured per field, for the rules alone and for rules + AI (what the page shows):

- contract, level, area, workplace, origin: share of exact matches;
- english: "yes" against "not asked" (the gold set has no "unknown"; a predicted
  "unknown" counts as "not asked");
- techs: precision, recall and F1 over all (job, technology) pairs, plus the share of jobs
  whose list is exactly right.

Writes ``eval/report.md`` and ``data/eval.json`` (the summary shown on the page).
"""

from __future__ import annotations

import asyncio
import gzip
import json
import os
from collections import Counter
from collections.abc import Iterable, Iterator
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from radar.ai import DEFAULT_AI_FIELDS, classify_jobs, providers_from_env, text_hash
from radar.models import AiStats, Job, RawJob

FIELDS = ("contract", "level", "area", "workplace", "english", "origin")
LABELS = {
    "contract": "contrato",
    "level": "nível",
    "area": "área",
    "workplace": "modelo de trabalho",
    "english": "inglês pedido",
    "origin": "empresa BR/fora",
    "techs": "tecnologias exigidas (F1)",
}
RAW_DUMP = Path(".cache") / "raw-latest.jsonl.gz"


def read_jsonl(path: Path) -> Iterator[dict[str, Any]]:
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                yield json.loads(line)


def load_gold(path: Path) -> list[dict[str, Any]]:
    return list(read_jsonl(path))


def match_raws(
    gold: list[dict[str, Any]], raws: Iterable[RawJob], today: date
) -> dict[str, tuple[Job, RawJob]]:
    """Gold id -> (rule-classified job, raw posting), for the gold postings still open."""
    from radar.normalize import job_key, normalize

    wanted = {g["id"] for g in gold}
    found: dict[str, tuple[Job, RawJob]] = {}
    for raw in raws:
        key = job_key(" ".join(raw.company.split()) or "unknown", " ".join(raw.title.split()))
        if key not in wanted or key in found:
            continue
        job = normalize(raw, today)
        if job is not None:
            found[key] = (job, raw)
    return found


def _norm_english(value: str) -> str:
    return "yes" if value == "yes" else "no"


def score(gold: list[dict[str, Any]], predicted: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Accuracy per field over the gold entries that have a prediction."""
    n = 0
    hits: Counter[str] = Counter()
    tp = fp = fn = exact_techs = 0
    unknown: Counter[str] = Counter()
    answered: Counter[str] = Counter()
    for g in gold:
        p = predicted.get(g["id"])
        if p is None or not g.get("dev", True) or not g.get("brazil_eligible", True):
            continue
        n += 1
        for f in FIELDS:
            want, got = str(g[f]), str(p.get(f) or "unknown")
            answered[f] += got != "unknown"
            if f == "english":
                want, got = _norm_english(want), _norm_english(got)
            elif got == "unknown":
                unknown[f] += 1
            hits[f] += want == got
        gt = {t.lower() for t in g.get("techs", [])}
        pt = {t.lower() for t in p.get("techs", [])}
        tp += len(gt & pt)
        fp += len(pt - gt)
        fn += len(gt - pt)
        exact_techs += gt == pt
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    acc = {f: round(hits[f] / n, 3) if n else None for f in FIELDS}
    return {
        "n": n,
        "accuracy": acc,
        "coverage": {f: round(answered[f] / n, 3) if n else None for f in FIELDS},
        "unknown_share": {f: round(unknown[f] / n, 3) if n else None for f in FIELDS},
        "techs": {
            "precision": round(precision, 3),
            "recall": round(recall, 3),
            "f1": round(f1, 3),
            "exact": round(exact_techs / n, 3) if n else None,
        },
    }


def confusion(
    gold: list[dict[str, Any]], predicted: dict[str, dict[str, Any]], field: str
) -> Counter[tuple[str, str]]:
    out: Counter[tuple[str, str]] = Counter()
    for g in gold:
        p = predicted.get(g["id"])
        if p is not None and g.get("dev", True) and g.get("brazil_eligible", True):
            out[(str(g[field]), str(p.get(field, "unknown")))] += 1
    return out


def job_fields(job: Job) -> dict[str, Any]:
    return {f: getattr(job, f).value for f in FIELDS} | {"techs": list(job.techs)}


async def _ai_classify(
    found: dict[str, tuple[Job, RawJob]], cache_path: Path, env: dict[str, str]
) -> tuple[dict[str, Job], AiStats]:
    """Copies of the rule-classified jobs, merged with the AI answers (own cache file)."""
    jobs: dict[str, Job] = {}
    for gid, (job, _raw) in found.items():
        copy = job.model_copy(deep=True)
        copy._structured = job._structured  # private attributes are not copied
        jobs[gid] = copy
    raws = {gid: raw for gid, (_job, raw) in found.items()}
    stats = await classify_jobs(list(jobs.values()), lambda j: raws.get(j.id), cache_path, env=env)
    return jobs, stats


def ai_predictions(
    found: dict[str, tuple[Job, RawJob]], cache_path: Path, env: dict[str, str]
) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]], AiStats]:
    """(rules + AI merged, AI answers alone, stats) for the jobs the AI answered."""
    jobs, stats = asyncio.run(_ai_classify(found, cache_path, env))
    cache = json.loads(cache_path.read_text("utf-8")) if cache_path.exists() else {}
    items = cache.get("items", {})
    # only answers for the text seen now count (a changed posting keeps its old cache entry)
    fresh = {
        gid for gid in jobs if gid in items and items[gid].get("h") == text_hash(found[gid][1])
    }
    alone = {gid: items[gid]["f"] for gid in fresh}
    merged = {gid: job_fields(jobs[gid]) for gid in fresh}
    return merged, alone, stats


def _pct(value: float | None) -> str:
    return "—" if value is None else f"{value * 100:.0f}%"


def _cell(sc: dict[str, Any] | None, kind: str, field: str) -> str:
    return _pct(sc[kind][field]) if sc else "—"


def render_report(summary: dict[str, Any], gold: list[dict[str, Any]], conf: str) -> str:
    rules, ai = summary["rules"], summary.get("ai")
    lines = [
        "# Acerto da classificação",
        "",
        f"Gerado em {summary['generated_at']} por `uv run radar eval`.",
        "",
        f"Gabarito: {summary['gold_total']} vagas reais em `eval/gold.jsonl`, estratificadas por "
        "fonte e rotuladas por um agente de IA lendo vaga a vaga (não por uma pessoa). "
        f"Encontradas na última coleta: {summary['found']}; medidas (vaga de dev aberta no "
        f"Brasil segundo o gabarito): {rules['n']}.",
        "",
        "Todas as colunas medem as mesmas vagas: as que têm resposta da IA no cache "
        f"(`data/ai-eval-cache.json`), {ai['n'] if ai else rules['n']} vagas. Regras + IA usa o "
        f"limite padrão: a IA só preenche {', '.join(LABELS[f] for f in summary['ai_fields'])} "
        'quando as regras deixaram "desconhecido".',
        "",
        'Acerto = respostas certas ÷ todas as vagas medidas (um "desconhecido" conta como '
        'erro; no inglês, como "não pedido"). '
        'Cobertura = vagas com resposta diferente de "desconhecido".',
        "",
        "| campo | regras: acerto | regras: cobertura | regras + IA: acerto "
        "| regras + IA: cobertura | só IA: acerto | só IA: cobertura |",
        "|---|---|---|---|---|---|---|",
    ]
    alone = summary.get("ai_alone")
    base = summary.get("rules_same") or rules
    for f in FIELDS:
        accs = [_cell(sc, "accuracy", f) for sc in (base, ai, alone)]
        covs = [_cell(sc, "coverage", f) for sc in (base, ai, alone)]
        cells = " | ".join(f"{a} | {c}" for a, c in zip(accs, covs, strict=True))
        lines.append(f"| {LABELS[f]} | {cells} |")
    lines += [
        "",
        f"Regras sobre todas as {rules['n']} vagas medidas (inclui as sem resposta da IA): "
        + ", ".join(f"{LABELS[f]} {_pct(rules['accuracy'][f])}" for f in FIELDS)
        + ".",
        "",
        "| campo | regras | regras + IA | só IA |",
        "|---|---|---|---|",
    ]
    rules = base
    t = rules["techs"]
    ta = ai["techs"] if ai else None
    tl = alone["techs"] if alone else None
    lines += [
        f"| {LABELS['techs']} | {_pct(t['f1'])} | {_pct(ta['f1']) if ta else '—'} | "
        f"{_pct(tl['f1']) if tl else '—'} |",
        "",
        "Tecnologias (regras): precisão "
        f"{_pct(t['precision'])}, cobertura {_pct(t['recall'])}, lista exata em "
        f"{_pct(t['exact'])} das vagas.",
    ]
    if ta:
        lines.append(
            f"Tecnologias (regras + IA): precisão {_pct(ta['precision'])}, cobertura "
            f"{_pct(ta['recall'])}, lista exata em {_pct(ta['exact'])} das vagas."
        )
    lines += [
        "",
        'Parcela respondida como "desconhecido" pelas regras: '
        + ", ".join(
            f"{LABELS[f]} {_pct(rules['unknown_share'][f])}" for f in FIELDS if f != "english"
        )
        + ".",
        "",
        f"IA: {summary['ai_status']}.",
        "",
        "Na coleta semanal do GitHub a IA não roda: o GitHub Models respondeu HTTP 200 com "
        'texto "OK" em vez de JSON, então lá a classificação é só por regras. Os números de '
        "IA acima vêm do cache de respostas do qwen2.5:7b (Ollama local), sem chamar modelo.",
        "",
        "## Como ler",
        "",
        '- Inglês: "sim" contra "não pedido"; um "desconhecido" conta como "não pedido".',
        "- Tecnologias: só as exigidas (título e requisitos); diferenciais e a stack da empresa "
        "ficam de fora. F1 junta precisão (não inventar) e cobertura (não esquecer).",
        '- Contrato: o gabarito só marca CLT/PJ/contractor quando a vaga diz; "CLT ou PJ" é '
        "desconhecido.",
        "",
        "## Erros mais comuns das regras",
        "",
        conf,
        "",
    ]
    return "\n".join(lines)


def _confusion_md(gold: list[dict[str, Any]], predicted: dict[str, dict[str, Any]]) -> str:
    out: list[str] = []
    for f in FIELDS:
        if f == "english":
            continue
        errors = [(k, v) for k, v in confusion(gold, predicted, f).most_common() if k[0] != k[1]][
            :4
        ]
        if errors:
            out.append(
                f"- {LABELS[f]}: "
                + "; ".join(f"gabarito {w} → regra {g} ({n}×)" for (w, g), n in errors)
            )
    return "\n".join(out) or "- nenhum"


def run_eval(
    root: Path, raw_path: Path | None = None, today: date | None = None, use_ai: bool = True
) -> dict[str, Any]:
    from radar.collect import write_json

    gold = load_gold(root / "eval" / "gold.jsonl")
    raw_path = raw_path or root / RAW_DUMP
    raws = (RawJob(**r) for r in read_jsonl(raw_path)) if raw_path.exists() else iter(())
    found = match_raws(gold, raws, today or datetime.now(UTC).date())
    rule_pred = {gid: job_fields(job) for gid, (job, _raw) in found.items()}
    summary: dict[str, Any] = {
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "gold_total": len(gold),
        "found": len(found),
        "rules": score(gold, rule_pred),
        "ai": None,
        "ai_alone": None,
        "ai_status": "não rodou (sem provedor de IA configurado)",
        "ai_fields": sorted(DEFAULT_AI_FIELDS),
        "rules_same": None,
    }
    # always the default limit: a RADAR_AI_FIELDS left in the shell changed the old report
    env = {k: v for k, v in os.environ.items() if k != "RADAR_AI_FIELDS"}
    cache_path = root / "data" / "ai-eval-cache.json"
    # answers already in the cache count even without a provider in this run
    if use_ai and found and (providers_from_env(env) or cache_path.exists()):
        merged, alone, stats = ai_predictions(found, cache_path, env)
        who = f"{stats.provider}:{stats.model}" if stats.provider else "nenhum provedor respondeu"
        summary["ai_status"] = (
            f"{stats.status} ({who}; {stats.classified} classificadas agora, {stats.cached} do "
            f"cache, {stats.failed} sem resposta){'; ' + stats.note if stats.note else ''}"
        )
        if merged:
            summary["ai"] = score(gold, merged)
            summary["ai_alone"] = score(gold, alone)
            summary["rules_same"] = score(gold, {g: rule_pred[g] for g in merged})
    elif not use_ai:
        summary["ai_status"] = "não rodou (--no-ai)"
    report = render_report(summary, gold, _confusion_md(gold, rule_pred))
    (root / "eval").mkdir(exist_ok=True)
    (root / "eval" / "report.md").write_text(report, encoding="utf-8")
    write_json(root / "data" / "eval.json", summary)
    return summary


def format_summary(summary: dict[str, Any]) -> str:
    rules, ai = summary["rules"], summary.get("ai")
    lines = [
        f"gold: {summary['gold_total']} | found in last collect: {summary['found']} | "
        f"measured: {rules['n']}"
    ]
    for f in FIELDS:
        a = ai["accuracy"][f] if ai else None
        lines.append(f"  {f:<10} rules {_pct(rules['accuracy'][f]):>5}   rules+AI {_pct(a):>5}")
    lines.append(
        f"  {'techs F1':<10} rules {_pct(rules['techs']['f1']):>5}   "
        f"rules+AI {_pct(ai['techs']['f1'] if ai else None):>5}"
    )
    lines.append(f"AI: {summary['ai_status']}")
    return "\n".join(lines)
