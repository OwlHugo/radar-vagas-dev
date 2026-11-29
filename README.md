# radar-vagas-dev

A weekly radar of **software jobs open to people living in Brazil**. A bot collects postings
from many sources, keeps only tech/dev roles that accept candidates in Brazil (Brazilian jobs,
LATAM, or "worldwide/anywhere" remote roles from abroad), normalizes them, removes duplicates
across sources and publishes a static page with filters and charts.

Stage 1 is deliberately rule-based (no AI): technologies come from a synonym dictionary
(`Node`, `NodeJS`, `Node.js` → `Node.js`), level and area from the title, contract and work
model from the source fields or explicit text. When a rule is not sure, the answer is
`unknown` — it never guesses.

## What it does

```
sources ──► RawJob ──► normalize (rules) ──► Job ──► dedupe ──► data/*.json ──► site/
 (16 collectors, one per file, same interface: async fetch() -> list[RawJob])
```

- **Collectors** (`radar/sources/`): Recrutei, 123Vagas, ProgramaThor, inhire, Greenhouse,
  Lever and Ashby company boards (127 boards in `config/companies.yaml`), Himalayas, Remote OK,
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
  and the stack named in the title). The employer's own ATS link wins; all source links are
  kept. Tests use duplicate and look-alike pairs seen in a real run.
- **Output**: `data/jobs-latest.json` (model fields + URLs only, never the posting text),
  `data/history/YYYY-WW.json` (weekly aggregate counts), `data/last-run.json` (run report),
  `data/state.json` (cursor for sequential sources) and `site/`.
- **Page** (`radar/site_template/`, plain HTML + JS, no build): filters by technology (AND),
  model, contract, level, area, date (7/30 days), source, BR/foreign company, English,
  salary range (only jobs that publish it), state/city for hybrid and on-site, title search;
  charts for the filtered slice (top technologies, remote × hybrid × on-site,
  CLT × PJ × contractor, salary bands); "see on LinkedIn / Indeed" buttons that open their
  search with the same filters; source attribution; last update and jobs per source.
  Filters live in the URL hash, so a filtered view can be shared.

## Run it

Requires Python 3.13 and [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run radar collect          # real run against the sources, writes data/ and prints the report
uv run radar build-site       # builds site/ from data/
python -m http.server -d site 8000   # open http://localhost:8000
```

`uv run radar collect --only himalayas remoteok` runs a subset (handy while developing; it
rewrites `data/jobs-latest.json` with that subset only).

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
  `build-site`, commits `data/` as a bot and uploads `site/` as an artifact. GitHub Pages is off
  while the repository is private.

## Analysis (next step)

`radar/analysis/` holds skeletons for week-over-week trends per technology, Brazil vs
dollar-paid jobs and a monthly report, with `xfail` tests describing the expected results
(see [docs/exercicios.md](docs/exercicios.md), in Portuguese).

## Layout

```
radar/
  cli.py            radar collect | radar build-site
  collect.py        runs the sources, isolates failures, writes data/
  net.py            httpx client, per-host token-bucket limits, retries with Retry-After
  models.py         RawJob, Job, run report
  classify.py       rules: technologies, level, area, work model, contract, English, region
  normalize.py      RawJob -> Job
  dedupe.py         cross-source duplicate removal
  stats.py          weekly aggregate counts
  site.py           builds site/
  site_template/    index.html, app.js, style.css
  sources/          one collector per source
  analysis/         exercises (skeletons)
config/             sources.yaml (on/off), companies.yaml (ATS boards)
docs/               sources.md (terms decisions), exercicios.md
tests/              unit + fixture tests
```

## License

MIT. Job postings belong to their publishers; this project stores only metadata and links.
