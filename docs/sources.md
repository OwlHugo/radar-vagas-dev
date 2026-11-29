# Sources: terms of use, robots.txt and the decision for each one

Checked on 2026-11-29, before writing each collector. The bot identifies itself with the
User-Agent `radar-vagas-dev/0.1 (+https://github.com/OwlHugo/radar-vagas-dev; weekly job radar bot)`,
runs once a week, uses per-host rate limits (token bucket) and honors `Retry-After`.
What is published: title, company, location, model/contract/level/area, technologies,
salary when informed, and the link to the original posting. **Never the posting text.**

| Source | How | robots.txt | Terms of use | Decision |
|---|---|---|---|---|
| **Gupy** (portal.gupy.io) | job-search JSON API | `Disallow:` (nothing blocked) | Candidate terms forbid "agregar, copiar ou duplicar partes do Gupy Recrutamento e Seleção, incluindo oportunidades de trabalho expiradas" | **Off.** Collector implemented and tested with a fixture; `enabled: false` in `config/sources.yaml` until Gupy gives written permission. |
| **Remotar** (api.remotar.com.br) | public JSON API | no robots.txt (404) | Forbids reproduction of site content and states that copies made by "Robot/Crawler" technologies are "expressamente proibid[as]" | **Off.** Same as Gupy: implemented + fixture test, disabled. |
| **Recrutei** (jobs.recrutei.com.br) | vacancy pages, `__NEXT_DATA__` JSON, sequential IDs | none (the host answers the app for `/robots.txt`) | Candidate terms forbid copying/duplicating *the platform and its code*; nothing about reading public vacancies | **On.** Scans a window around the last highest ID (state in `data/state.json`), 12 concurrent requests, 12 req/s cap, about three weeks of IDs back. Publishes the recruiting company, never the client's or a person's name. |
| **123Vagas** | `/api/jobs/search` + per-job Markdown (`/vaga/<slug>.md`) | `Allow: /api/jobs/search`, `Allow: /api/agent/`, `/vaga/` allowed; `Content-Signal: search=yes, ai-input=yes, ai-train=no` | `llms.txt` publishes these endpoints "para que agents… possam pesquisar, citar e recomendar vagas" and asks for the canonical `/vaga/<slug>` link and a reasonable rate. Terms forbid abusive/high-volume extraction and use for purposes other than job search | **On**, low volume: 40 searches (50 results each) + at most 400 Markdown pages per week, 2 req/s; we link to the canonical URL. No AI training. Used instead of HTML scraping because the site itself offers it. |
| **inhire** (api.inhire.app) | public career-page API with `X-Tenant` | site robots only content signals | — | **On** for the tenants in `config/companies.yaml` and for inhire links found in other sources (closed postings are dropped). |
| **Greenhouse / Lever / Ashby** | public job-board APIs per company | API hosts | These APIs exist so job boards can be shown on other sites | **On.** 371 company boards in `config/companies.yaml` (127 in stage 1, 244 added in stage 2), each checked with a real call (only boards answering with open jobs were kept; aggregators and generic slugs dropped). Only Brazil/LATAM/worldwide locations are kept. |
| **Himalayas** | `/jobs/api/search?country=BR&q=…` | `/jobs?page=` is disallowed for HTML pages; the API is documented for programmatic use | API docs: free public API; must link with `applicationLink`, show visible Himalayas credit, and **not** pass jobs on to other boards/aggregators/Google Jobs | **On.** Links use `applicationLink`; footer and each job credit Himalayas; the page emits no `JobPosting` structured data. 16 searches × up to 4 pages. |
| **Remote OK** | `https://remoteok.com/api` | `Allow: /`, `Content-Signal: search=yes, ai-train=no` | API terms: link back (followable) to the Remote OK URL and mention Remote OK as the source | **On.** Each job links to its Remote OK URL without `nofollow`, labelled "via Remote OK". One request per run. |
| **Remotive** | `https://remotive.com/api/remote-jobs` | `/api/*` disallowed for crawlers, but the API is documented for developers | API notice: link back to the Remotive URL and mention Remotive; max ~4 requests/day; do not feed Jooble/Google Jobs/LinkedIn | **On**, 4 requests per week (one per category), with link + credit. |
| **Hacker News "Who is hiring?"** | Algolia HN API (search + items) | API | public API | **On.** Only top-level posts saying REMOTE and open to Brazil/LATAM/worldwide; link to the HN comment. |
| **GitHub issues** (backend-br, frontendbr, react-brasil `/vagas`) | GitHub REST API | API | GitHub API terms; community repos made for publishing jobs | **On.** Open issues of the last 60 days. |
| **ProgramaThor** | HTML list + JSON-LD on job pages | `/jobs` allowed (only `/admin/`, `/user/`, `/users/`, `/company/` blocked) | No clause about automated access or reproduction | **On**, 1 request every 3 s (the site answers 429 / "Retry later" when hit fast; a failing list page ends pagination with what was read). |
| **Trampos.co** | (JSON API behind the SPA) | `Disallow:` nothing | Forbids reproduction and copies by "Robot/Crawler" | **Off, not implemented.** Also only 4 IT jobs at check time. |
| **Vagas.com** | HTML | most pages allowed | Forbids reproducing site content, in whole or in part, without express authorization | **Off, not implemented.** |
| **InfoJobs** | HTML | most pages allowed | Forbids "cópias mediante tecnologias de buscador tipo Robot/Crawler" | **Off, not implemented.** |
| **Careerjet** | HTML / partner API | `/search/query.html`, `/job/`, `?p=` disallowed | API requires a publisher key | **Off, not implemented** (possible later with a publisher key, like Adzuna/Jooble). |
| **GeekHunter** (geekhunter.com) | listing `/pt/vagas?page=N` + job pages `/pt/<company>/jobs/<slug>`, both server-rendered with schema.org JSON-LD (`ItemList`, `JobPosting`) | For `User-agent: *` (checked 2026-11-29): `/pt/vagas` and `/pt/*/jobs/*` allowed; `/api/`, `/jobs`, `/vagas-*`, account and company-admin pages disallowed; `Content-Signal: search=yes, ai-input=yes, ai-train=no` | The terms of use forbid scraping/bots to *hiring companies* (Contratante) over the platform's candidate data; nothing forbids reading the public job pages | **On (stage 2).** Plain HTTP is enough (the pages are not rendered by JavaScript), so no browser runs: one request per listing page (25 jobs, about 21 pages) plus one per dev-looking title, 2 req/s. Contract from the page's `employmentType` (FULL_TIME = CLT, CONTRACTOR = PJ, both = "CLT ou PJ"; checked against the texts). No AI training. |
| **Adzuna** | official API | — | needs `ADZUNA_APP_ID`/`ADZUNA_APP_KEY` | Implemented; **off without keys** (reported as skipped). Tested with a fixture shaped after the documented response. |
| **Jooble** | official API | — | needs `JOOBLE_KEY` | Implemented; **off without key**. Tested with a fixture shaped after the documented response. |
| **LinkedIn, Indeed, Glassdoor, Catho** | — | — | — | **Never collected.** The page only has "ver no LinkedIn / ver no Indeed" buttons that open *their* search with the chosen filters. |

## How to turn a source on or off

Edit `config/sources.yaml` (`enabled: true/false`). A disabled source shows up in the run report
as `skipped` with the reason. Turning Gupy or Remotar on should only happen with permission from
them.

## Data handling

- `data/jobs-latest.json`: only the fields of the `Job` model (see `radar/models.py`) and URLs.
- Descriptions are read in memory for the classification rules and dropped.
- Test fixtures in `tests/fixtures/` are real responses trimmed to a few items with long texts cut
  to ~400 characters (Adzuna/Jooble fixtures are synthetic, shaped after their docs).
- Optional `RADAR_BLOCKLIST` (comma-separated terms, set as a repo secret) keeps postings whose
  title/company/URL match out of the published data.
