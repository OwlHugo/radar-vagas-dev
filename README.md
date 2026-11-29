# radar-vagas-dev

A weekly radar of **software jobs open to people living in Brazil**. A bot collects postings
from many sources, keeps only tech/dev roles that accept candidates in Brazil (Brazilian jobs,
LATAM, or "worldwide/anywhere" remote roles from abroad), normalizes them, removes duplicates
across sources and publishes a static page with filters and charts.

Classification has two layers. The **rules** come first: technologies from a synonym
dictionary (`Node`, `NodeJS`, `Node.js` → `Node.js`) read only from the title and the
requirements section, level and area from the title, contract and work model from the source
fields or explicit text. On top of them an optional **AI layer** (`radar/ai.py`) reads a short
excerpt of each new or changed posting and fills what the rules left open; a field the source
states in a structured way always keeps the rule's value. When neither is sure, the answer is
`unknown` — nothing is guessed.

How often each layer gets it right is measured against a hand-checked gold set
(`uv run radar eval`, results in [eval/report.md](eval/report.md) and in the "acerto por campo"
block of the page). **The gold set (`eval/gold.jsonl`, ~200 real postings stratified by
source) was labelled by an AI agent reviewing each posting one by one, not by a person.** It
holds only ids, URLs and the expected fields, never the posting text.

## What it does

```
sources ──► RawJob ──► normalize (rules) ──► Job ──► dedupe ──► data/*.json ──► site/
 (17 collectors, one per file, same interface: async fetch() -> list[RawJob])
                         └──► AI layer (optional, cached per job + text hash) ──► eval/
```

- **Collectors** (`radar/sources/`): Recrutei, 123Vagas, ProgramaThor, GeekHunter, inhire,
  Greenhouse, Lever and Ashby company boards (371 boards in `config/companies.yaml`, each checked
  with a real call), Himalayas, Remote OK,
  Remotive, Hacker News "Who is hiring?", GitHub job-issue repos, plus Adzuna and Jooble (off
  until API keys are set) and Gupy/Remotar (implemented but disabled by their terms of use).
  A source that fails is logged and reported; the others keep going.
- **Terms first**: every source's robots.txt and terms of use were read before writing its
  collector; decisions and reasons are in [docs/sources.md](docs/sources.md). LinkedIn,
  Indeed, Glassdoor and Catho are never collected — the page only links to *their* search.
- **Normalization** (`radar/normalize.py`, `radar/classify.py`): stable id, sources, company,
  title, original URL, dates, location, remote/hybrid/on-site, CLT/PJ/contractor, level, area,
  technologies, salary min/max/currency when informed, English required yes/no/unknown,
  Brazilian or foreign company.
- **Dedupe** (`radar/dedupe.py`): the same opening on several sources becomes one job
  (normalized company + normalized title + similarity, guarded by seniority, requisition codes
  and the stack named in the title). Company names go through an alias map
  (`config/company_aliases.yaml`: brands and parent companies such as HostGator → Newfold
  Digital, Gympass → Wellhub), names that only add words ("Stefanini Latam" / "Stefanini") are
  grouped, and the same title with a near-copy description under two company names (agency and
  client) is merged too. The employer's own ATS link wins; all source links are kept. Tests use
  duplicate and look-alike pairs seen in a real run.
- **Output**: `data/jobs-latest.json` (model fields + URLs only, never the posting text),
  `data/history/YYYY-WW.json` (weekly aggregate counts), `data/last-run.json` (run report),
  `data/state.json` (cursor for sequential sources) and `site/`.
- **Page** (`radar/site_template/`, plain HTML + JS, no build): filters by technology (AND),
  model, contract, level, area, date (7/30 days), source, BR/foreign company, English,
  salary range (only jobs that publish it), state/city for hybrid and on-site, title search;
  charts for the filtered slice (top technologies, remote × hybrid × on-site,
  CLT × PJ × contractor, salary bands); "see on LinkedIn / Indeed" buttons that open their
  search with the same filters; source attribution; last update and jobs per source;
  at most 3 jobs per company in the list by default (one click shows the rest, so an agency
  cannot flood it); a chart the filter reduces to one bar is hidden; and the "acerto por
  campo" block with the eval numbers. Filters live in the URL hash, so a filtered view can be
  shared.

## Run it

Requires Python 3.13 and [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run radar collect          # real run against the sources, writes data/ and prints the report
uv run radar build-site       # builds site/ from data/
python -m http.server -d site 8000   # open http://localhost:8000
```

`uv run radar eval` measures rules and AI against `eval/gold.jsonl`, using the raw postings of
the last collect (`.cache/raw-latest.jsonl.gz`, kept out of git), and writes `eval/report.md`
and `data/eval.json`. `--no-ai` measures the rules only; `--raw FILE` uses another dump.

`uv run radar analyze` rewrites the derived files from `data/` (also done at the end of every
collect): `data/trends.json` (week over week per technology, movers by share from the second
week on), `data/currency.json` (BRL x USD jobs, USD converted with the latest PTAX selling rate
of the Central Bank, saved with its date in `data/fx.json`; `RADAR_FX=off` skips the call),
`data/companies.json` (open jobs and weeks in a row with an open job) and the open data in
`data/export/` (CSV + Parquet of the public cut and of the weekly counts; license in
`docs/dados-abertos.md`).

`uv run radar report --month 2026-11` writes `reports/2026-11.md` (numbers, findings, method,
limitations, in Portuguese) and `reports/2026-11.png` (1080x1350, project colors, Inter font
under the SIL OFL in `radar/assets/`). Nothing is posted anywhere.

`uv run radar collect --only himalayas remoteok` runs a subset (handy while developing; it
rewrites `data/jobs-latest.json` with that subset only).

**The weekly collect on GitHub runs with rules only.** GitHub Models stopped answering (HTTP
200 with the text "OK"), and no other provider secret is set, so the published data is
rule-classified. The AI columns in `eval/report.md` come from a local run with Ollama
(`qwen2.5:7b`), replayed from `data/ai-eval-cache.json` without calling a model. The report
shows accuracy and coverage (share answered) per field, all columns over the same jobs; by
default the AI only fills area and company origin when the rules left them unknown.

AI providers (first one available wins; none = rules only, the run never fails because of
the AI):

1. GitHub Models with the Actions `GITHUB_TOKEN` (`permissions: models: read`). **GitHub
   retired GitHub Models on 2026-07-30**; the endpoint now answers `200 OK` in plain text, which
   the client detects and reports ("not an API answer") before falling back.
2. DeepSeek when the `DEEPSEEK_API_KEY` secret exists.
3. Any OpenAI-compatible endpoint: `RADAR_LLM_BASE_URL` + `RADAR_LLM_MODEL`
   (+ `RADAR_LLM_API_KEY`), e.g. a local Ollama
   (`RADAR_LLM_BASE_URL=http://127.0.0.1:11434/v1 RADAR_LLM_MODEL=qwen2.5:7b`).

`RADAR_AI=off` skips the AI; `RADAR_AI_BATCH` (default 15) sets jobs per call. Answers are
cached in `data/ai-cache.json` (fields only) by job id + text hash, so only new or changed
postings are sent.

Optional environment variables: `GITHUB_TOKEN` (higher GitHub API limit),
`ADZUNA_APP_ID` + `ADZUNA_APP_KEY`, `JOOBLE_KEY`, `HIMALAYAS_API_KEY`, `RADAR_BLOCKLIST`
(comma-separated terms to keep out of the published data).

## Quality gates

```bash
uv run ruff check . && uv run ruff format --check .
uv run mypy            # strict
uv run pytest -q       # HTTP mocked with respx, fixtures recorded from real responses (trimmed)
```

## Automation

- `.github/workflows/ci.yml`: ruff, mypy and pytest on every push and pull request.
- `.github/workflows/collect.yml`: every Monday 09:00 UTC (and on demand) runs `collect` and
  `build-site`, updates the alert issues, commits `data/` as a bot and uploads `site/` as an
  artifact. GitHub Pages is off
  while the repository is private.

- The collect is resilient per source: slow hosts get a longer timeout and more retries
  (`radar/net.py`), and a source that fails keeps the jobs it brought earlier in the same
  ISO week instead of erasing them (`carry_over` in `radar/collect.py`).

## Accuracy (latest eval)

Rules over the 152 measured jobs of the gold set: contract 92%, level 86%, area 72%, work
model 95%, English required 82%, Brazilian/foreign company 70%; required technologies F1 87%
(precision 82%, recall 94%). Full table, coverage and the AI columns in
[eval/report.md](eval/report.md). Remember the gold set was labelled by an AI agent.

## "Quanto vale minha stack"

A section of the page (`radar/site_template/stack.js`, browser only, no server): pick the
technologies you know, your level, whether you speak English and the work models you accept.
It shows how many jobs match (you know at least half of a job's technologies), the salary
range (25th–75th percentile and median) of the matching jobs that state it, in R$/month and
US$/year, and **what to learn next**: the technologies that, added to your stack, add the
most matching jobs, with the number and their median salary. Tested with node
(`tests/test_phase4_stack.py`).

## Alerts

`config/alerts.yaml` defines alert profiles. After each weekly collect the workflow keeps one
GitHub issue per profile, `Vagas novas: <name>`, updated with title, company, salary (when
stated) and link; GitHub e-mails the owner on each update. `radar build-site` also writes
`site/feeds/<slug>.xml` (RSS). The initial profile is technical pre-sales / solutions engineer
/ sales engineer / implementation / forward deployed engineer / applied AI engineer, remote.
**When the repository becomes public, these issues and feeds become public too.** Details in
[docs/alerts.md](docs/alerts.md).

## Companies with continuous demand

`uv run radar leads --out FILE.md` lists Brazilian companies with several open dev jobs that
have been open for 2+ weeks (name, number of jobs, technologies, weeks open, links).
Aggregators and staffing agencies (`config/aggregators.yaml`) are excluded here and in the
"who hires the most" ranking. `--hold-state UF --hold-note TEXT` lists the companies of one
state first, flagged. The command refuses to write inside the repository: the generated file
is private by design.

## AWS (study, not deployed)

`infra/aws/` has an AWS SAM template that runs the same weekly collect on Lambda (container
image) triggered by EventBridge Scheduler, stores data in S3 and serves the site from a
private S3 bucket through CloudFront with Origin Access Control. It is validated with
`sam validate --lint` but **not deployed**. How to deploy, a monthly cost estimate (around
US$ 0.10–0.50) and what each piece means for the AWS Associate exams:
[docs/aws.md](docs/aws.md).

## Limits

- Coverage is limited to sources whose terms allow collection; LinkedIn, Indeed, Glassdoor,
  Catho, Gupy and Remotar are not collected, so many Brazilian jobs are missing.
- Only 371 ATS company boards are read; companies outside that list appear only through the
  other sources.
- Classification is by rules (the weekly GitHub run has no AI provider); `unknown` is common
  for contract and English.
- Salary is published by a minority of jobs, so salary numbers describe that minority.
- "Weeks open" needs history: with few weekly files it relies on the posting date.

## Built with AI agents from my specification

I wrote the specification: what to collect, which sources are allowed, the data model, the
rules for "open to people in Brazil", the quality gates and the acceptance checks for each
phase. The code, tests, gold-set labels and most of the docs were written by AI coding
agents working from that specification, in phases. I review their output before the repository is made public. The
agents also ran the real collects and the eval. Some functions were left as exercises for me
to rewrite by hand ([docs/exercicios.md](docs/exercicios.md), in Portuguese).

## Layout

```
radar/
  cli.py            radar collect | build-site | eval | analyze | report | alerts | leads
  collect.py        runs the sources, isolates failures, writes data/
  net.py            httpx client, per-host token-bucket limits, retries with Retry-After
  models.py         RawJob, Job, run report
  classify.py       rules: technologies, level, area, work model, contract, English, region
  normalize.py      RawJob -> Job
  ai.py             optional AI layer: providers, batches, pydantic-validated answers, cache
  evaluation.py     radar eval: accuracy per field against eval/gold.jsonl
  dedupe.py         cross-source duplicate removal
  stats.py          weekly aggregate counts
  site.py           builds site/
  site_template/    index.html, app.js, logic.js (pure helpers, tested with node), style.css
  sources/          one collector per source
  alerts.py         radar alerts: one issue + one RSS feed per profile
  analysis/         trends, currency, companies, export, monthly report, leads
config/             sources.yaml (on/off), companies.yaml (ATS boards), company_aliases.yaml,
                    aggregators.yaml, alerts.yaml
infra/aws/          SAM template, Lambda Dockerfile and handler (not deployed)
eval/               gold.jsonl (gold set: ids, urls, expected fields), report.md
docs/               sources.md (terms decisions), alerts.md, aws.md, dados-abertos.md, exercicios.md
tests/              unit + fixture tests
```

## License

MIT ([LICENSE](LICENSE)); open data under the terms in
[docs/dados-abertos.md](docs/dados-abertos.md). Job postings belong to their publishers; this project stores only metadata and links.
