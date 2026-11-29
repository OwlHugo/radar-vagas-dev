# Exercícios de análise (para o Hugo escrever)

A etapa 1 deixa a coleta, a normalização, as duplicatas e a página prontas. A análise fica para
você escrever, em `radar/analysis/`. Cada função já tem o nome, os tipos e a docstring, e levanta
`NotImplementedError`. Na fase 3 as três foram implementadas; os testes (antes `xfail` em
`tests/test_analysis.py`) estão copiados abaixo, em cada exercício, e rodam de verdade em
`tests/test_phase3.py`. Para treinar: apague o corpo da função numa branch sua, reescreva e
rode `uv run pytest tests/test_phase3.py -v`.

Os dados de entrada:

- `data/history/AAAA-WW.json`: uma por semana (semana ISO), com contagens prontas:
  `total`, `by_tech`, `by_workplace`, `by_contract`, `by_level`, `by_area`, `by_source`,
  `by_salary_band`, `with_salary`.
- `data/jobs-latest.json`: as vagas da última rodada (modelo `Job` em `radar/models.py`).
- `data/radar.db` (SQLite local, fora do git): todas as rodadas que você rodou na sua máquina,
  tabela `job_snapshot (run_at, id, sources, title, company, data)`.

## 1. Tendência semana a semana por tecnologia (`radar/analysis/trends.py`)

> **Já implementado na fase 3.** Reescreva do zero sem olhar a implementação e compare com
> `radar/analysis/trends.py`. Os testes que você deve fazer passar (eram `xfail`):
>
> ```python
> def test_load_history(tmp_path: Path) -> None:
>     write_week(tmp_path, "2026-47", {"Python": 10})
>     write_week(tmp_path, "2026-48", {"Python": 12, "Go": 3})
>     assert load_history(tmp_path) == {"2026-47": {"Python": 10}, "2026-48": {"Python": 12, "Go": 3}}
>
> def test_weekly_trend_by_tech(tmp_path: Path) -> None:
>     write_week(tmp_path, "2026-47", {"Python": 10, "Go": 4})
>     write_week(tmp_path, "2026-48", {"Python": 12, "Go": 2, "Rust": 1})
>     trend = weekly_trend_by_tech(tmp_path, top=2)
>     assert [t["tech"] for t in trend] == ["Python", "Go"]
>     assert trend[0]["counts"] == [10, 12]
>     assert trend[0]["change_pct"] == 20.0
>     assert trend[1]["change_pct"] == -50.0
> ```
>
> Eles continuam (sem `xfail`) em `tests/test_phase3.py`.

- `load_history(history_dir)` → `{semana: {tecnologia: contagem}}`.
- `weekly_trend_by_tech(history_dir, top=15)` → as `top` tecnologias da semana mais recente, com
  a série de contagens por semana e a variação da última semana sobre a anterior, em %.
- Pense: o que fazer com uma semana que falta? E com uma fonte que caiu numa semana (o total
  cai e parece que a tecnologia caiu)? Uma ideia é olhar a **participação** (contagem / total da
  semana) além da contagem.

## 2. Brasil × vaga em dólar (`radar/analysis/currency.py`)

> **Já implementado na fase 3** (com câmbio PTAX do Banco Central). Reescreva do zero sem
> olhar a implementação e compare com `radar/analysis/currency.py`. Os testes que eram `xfail`:
>
> ```python
> def test_monthly_midpoint() -> None:
>     assert monthly_midpoint(_job(1, "USD", 120000, "year", [], Tri.YES)) == 10000
>     assert monthly_midpoint(_job(2, "BRL", 50, "hour", [], Tri.NO)) == 8400
>
> def test_compare_brl_usd() -> None:
>     jobs = [
>         _job(1, "BRL", 8000, "month", ["Java"], Tri.NO),
>         _job(2, "BRL", 12000, "month", ["Java", "AWS"], Tri.UNKNOWN),
>         _job(3, "USD", 96000, "year", ["Python"], Tri.YES),
>     ]
>     brl, usd = compare_brl_usd(jobs)
>     assert (brl["currency"], brl["jobs"], brl["median_monthly"]) == ("BRL", 2, 10000)
>     assert brl["top_techs"][0] == ("Java", 2)
>     assert usd["english_required_pct"] == 100.0
> ```
>
> Eles continuam (sem `xfail`) em `tests/test_phase3.py`.

- `monthly_midpoint(job)` → ponto médio do salário por mês (ano ÷ 12, hora × 168).
- `compare_brl_usd(jobs)` → para BRL e para USD: quantas vagas informam salário, mediana mensal,
  top 10 tecnologias e % que pede inglês.
- Sem converter moeda aqui. Se quiser converter depois, use uma cotação com data e diga qual.
- Cuidado: só uma parte das vagas informa salário; diga quantas são em cada resultado.

## 3. Relatório do mês (`radar/analysis/monthly.py`)

> **Já implementado na fase 3** (`uv run radar report --month 2026-11` gera
> `reports/2026-11.md` e a imagem `reports/2026-11.png`). Reescreva do zero sem olhar a
> implementação e compare com `radar/analysis/monthly.py`. Os testes que eram `xfail`:
>
> ```python
> def test_weeks_of_month() -> None:
>     assert weeks_of_month(2026, 11) == ["2026-45", "2026-46", "2026-47", "2026-48"]
>
> def test_monthly_report(tmp_path: Path) -> None:
>     write_week(tmp_path, "2026-47", {"Python": 10}, total=40)
>     write_week(tmp_path, "2026-48", {"Python": 12}, total=42)
>     text = monthly_report(tmp_path, 2026, 11)
>     assert text.startswith("# ")
>     assert "Python" in text
>     with pytest.raises(FileNotFoundError):
>         monthly_report(tmp_path, 2025, 1)
> ```
>
> Eles continuam (sem `xfail`) em `tests/test_phase3.py`. Com isso não sobra nenhum `xfail`
> de análise: `tests/test_analysis.py` saiu e os exercícios ficam só aqui.

- `weeks_of_month(ano, mês)` → semanas ISO cuja quinta-feira cai no mês.
- `monthly_report(history_dir, ano, mês)` → texto em Markdown com: total por semana, top 10
  tecnologias do mês e a variação sobre o mês anterior, remoto × híbrido × presencial,
  CLT × PJ × contractor, e quantas vagas informaram salário.
- Ideia de uso: um comando `uv run radar report 2026-11` que imprime esse Markdown (e, depois,
  vira post no LinkedIn com os números da semana).

## Regras que valem para os três

- Na dúvida, "desconhecido": não esconda as vagas com campo `unknown`, mostre quantas são.
- Diga sempre o tamanho da amostra junto da porcentagem.
- Nada de texto de vaga na saída: só contagens e campos do modelo.
