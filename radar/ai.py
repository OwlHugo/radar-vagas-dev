"""AI classification of jobs, on top of the rules, with a per-job cache.

Providers (first one available wins; none available = the rules stay alone):

1. GitHub Models (``GITHUB_TOKEN`` inside GitHub Actions with ``permissions: models: read``).
   GitHub announced the retirement of GitHub Models on 2026-07-30; the first call of a run
   checks whether the endpoint still answers like the API and moves on when it does not.
2. DeepSeek, when ``DEEPSEEK_API_KEY`` is set.
3. Any OpenAI-compatible endpoint: ``RADAR_LLM_BASE_URL`` + ``RADAR_LLM_MODEL`` (+ optional
   ``RADAR_LLM_API_KEY``), e.g. a local Ollama server or Azure AI Foundry.

Set ``RADAR_AI=off`` to skip the AI entirely.

Jobs are sent in batches (``RADAR_AI_BATCH``, default 15) with a short excerpt of the posting
(requirements section and the lines that talk about contract, work model, English, level);
the answer is validated with pydantic. Only new or changed postings are sent: the cache in
``data/ai-cache.json`` keeps the answer per job id plus a hash of the text that was sent.
Merge rule: a field the source states in a structured field keeps the rule's value; otherwise
an AI answer other than "unknown" replaces the rule's value.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx
from aiolimiter import AsyncLimiter
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator
from tenacity import (
    AsyncRetrying,
    RetryCallState,
    retry_if_exception,
    stop_after_attempt,
    wait_exponential,
)

from radar.classify import canonical_tech, fold, requirements_text
from radar.models import AiStats, Area, Contract, Job, Level, Origin, RawJob, Tri, Workplace

log = logging.getLogger("radar.ai")

PROMPT_VERSION = 1
FIELDS = ("contract", "level", "area", "workplace", "english", "origin")
# Fields the AI may fill, chosen with `radar eval` (eval/report.md): on the gold set the AI
# only beat the rules where the rules said "unknown" for area and company origin; for contract,
# level, work model, English and technologies it made things worse. RADAR_AI_FIELDS overrides
# it (comma-separated, "all" = every field plus techs).
DEFAULT_AI_FIELDS = frozenset({"area", "origin"})


def ai_fields(env: dict[str, str]) -> frozenset[str]:
    value = (env.get("RADAR_AI_FIELDS") or "").strip().lower()
    if not value:
        return DEFAULT_AI_FIELDS
    if value == "all":
        return frozenset({*FIELDS, "techs"})
    return frozenset(f.strip() for f in value.split(",") if f.strip())


_ENUMS: dict[str, type[Any]] = {
    "contract": Contract,
    "level": Level,
    "area": Area,
    "workplace": Workplace,
    "english": Tri,
    "origin": Origin,
}
GITHUB_MODELS_URL = "https://models.github.ai/inference/chat/completions"
DEEPSEEK_URL = "https://api.deepseek.com/chat/completions"

GUIDE = """\
Definitions (answer "unknown" whenever the posting does not make the answer clear; never guess):
- contract: "clt" = Brazilian CLT employment; "pj" = Brazilian contractor through the
  candidate's own company (PJ, CNPJ); "contractor" = independent contractor, freelance or B2B
  contract, usually for a foreign company; "internship" = estágio/internship; "unknown" = not
  stated, or several options offered ("CLT ou PJ"). A Brazilian company hiring a full-time
  employee in Brazil without mentioning PJ is "clt". A foreign company's "full-time" alone is
  "unknown".
- level: "intern", "junior", "mid" (pleno), "senior", "lead" (tech lead, staff, principal,
  head, manager, architect) or "unknown". Use the title first; without a level word use the
  years of experience required (0-2 junior, 3-4 mid, 5+ senior).
- area (main area of the role): "backend", "frontend", "fullstack", "mobile", "data" (data
  engineering, analytics, BI, DBA, data science), "ai-ml" (machine learning, LLM, AI
  engineering), "devops" (DevOps, SRE, cloud, platform, infrastructure), "qa", "security",
  "games", "embedded" or "unknown".
- workplace: "remote", "hybrid", "onsite" or "unknown".
- techs: technologies the candidate MUST know (title and requirements). Leave out
  nice-to-have items ("diferencial", "desejável", "plus", "nice to have"), the company's own
  stack described in "about us", and generic skills (Git, Agile, Scrum, REST, APIs, CI/CD,
  testing, OOP). Use the usual names: Python, Java, Node.js, React, AWS, SQL, PostgreSQL...
  Empty list when none is required.
- english: "yes" when English is required (fluent/advanced/intermediate/conversational, or the
  posting itself is written in English); "no" when the posting is in Portuguese and does not
  require English, or says English is optional or a plus; "unknown" when there is no text.
- origin: "br" when the hiring company is Brazilian, "foreign" when it is from abroad,
  "unknown" when you cannot tell. A recruiting agency counts as the hiring company.
"""

SYSTEM_PROMPT = (
    "You classify software job postings for a weekly radar of jobs open to people living in "
    "Brazil. You receive a JSON list of postings (id, title, company, location, fields the job "
    "board states, and an excerpt of the text). Return a JSON object "
    '{"jobs": [{"id": ..., "contract": ..., "level": ..., "area": ..., "workplace": ..., '
    '"techs": [...], "english": ..., "origin": ...}]} with exactly one entry per input posting, '
    "using the same ids.\n\n" + GUIDE
)

_KEY_LINE = re.compile(
    r"contrat|\bclt\b|\bpj\b|cnpj|pessoa juridica|cooperad|freelanc|contractor|full[\s-]?time|"
    r"remot|h[iy]brid|presencial|on[\s-]?site|escritorio|office|ingles|english|"
    r"anos de experiencia|years of experience|\d\+?\s*(?:anos|years)|estagi|intern|"
    r"senior|pleno|junior|\blead\b|staff",
    re.IGNORECASE,
)


def excerpt(description: str, limit: int = 1500) -> str:
    """Short text for the AI: beginning, requirements and lines about contract/model/English."""
    text = description.strip()
    if len(text) <= limit:
        return text
    head = text[:350]
    req = requirements_text(text) or ""
    keys: list[str] = []
    for line in text.splitlines():
        line = line.strip()
        if line and len(line) < 300 and _KEY_LINE.search(fold(line)) and line not in req:
            keys.append(line)
    parts = [head]
    if req:
        parts.append("[requirements] " + req[:800])
    if keys:
        parts.append("[other lines] " + " | ".join(keys)[:500])
    return "\n".join(parts)[:limit]


def text_hash(raw: RawJob) -> str:
    blob = "\n".join(
        [
            str(PROMPT_VERSION),
            raw.title,
            raw.company,
            raw.location,
            raw.contract_hint,
            raw.workplace_hint,
            raw.level_hint,
            raw.description,
        ]
    )
    return hashlib.sha1(blob.encode()).hexdigest()[:16]


def job_payload(job_id: str, raw: RawJob) -> dict[str, Any]:
    fields = {
        k: v
        for k, v in {
            "contract": raw.contract_hint.strip()[:80],
            "workplace": raw.workplace_hint.strip()[:80],
            "level": raw.level_hint.strip()[:40],
        }.items()
        if v
    }
    return {
        "id": job_id,
        "title": raw.title,
        "company": raw.company,
        "location": raw.location[:120],
        "board_fields": fields,
        "text": excerpt(raw.description),
    }


# ------------------------------------------------------------------ structured answer
def _enum_or_unknown(enum: type[Any], value: Any) -> Any:
    try:
        return enum(str(value).strip().lower())
    except ValueError:
        return enum("unknown")


class AiJob(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str
    contract: Contract = Contract.UNKNOWN
    level: Level = Level.UNKNOWN
    area: Area = Area.UNKNOWN
    workplace: Workplace = Workplace.UNKNOWN
    techs: list[str] = Field(default_factory=list)
    english: Tri = Tri.UNKNOWN
    origin: Origin = Origin.UNKNOWN

    @field_validator("id", mode="before")
    @classmethod
    def _id(cls, v: Any) -> str:
        return str(v)

    @field_validator("contract", mode="before")
    @classmethod
    def _contract(cls, v: Any) -> Contract:
        aliases = {"intern": "internship", "estagio": "internship", "freelance": "contractor"}
        return _enum_or_unknown(Contract, aliases.get(str(v).strip().lower(), v))  # type: ignore[no-any-return]

    @field_validator("level", mode="before")
    @classmethod
    def _level(cls, v: Any) -> Level:
        aliases = {"pleno": "mid", "staff": "lead", "principal": "lead", "internship": "intern"}
        return _enum_or_unknown(Level, aliases.get(str(v).strip().lower(), v))  # type: ignore[no-any-return]

    @field_validator("area", mode="before")
    @classmethod
    def _area(cls, v: Any) -> Area:
        aliases = {"ai": "ai-ml", "ml": "ai-ml", "ai/ml": "ai-ml", "sre": "devops"}
        return _enum_or_unknown(Area, aliases.get(str(v).strip().lower(), v))  # type: ignore[no-any-return]

    @field_validator("workplace", mode="before")
    @classmethod
    def _workplace(cls, v: Any) -> Workplace:
        aliases = {"on-site": "onsite", "presencial": "onsite", "remoto": "remote"}
        return _enum_or_unknown(Workplace, aliases.get(str(v).strip().lower(), v))  # type: ignore[no-any-return]

    @field_validator("english", mode="before")
    @classmethod
    def _english(cls, v: Any) -> Tri:
        aliases = {"true": "yes", "false": "no", "sim": "yes", "nao": "no"}
        return _enum_or_unknown(Tri, aliases.get(str(v).strip().lower(), v))  # type: ignore[no-any-return]

    @field_validator("origin", mode="before")
    @classmethod
    def _origin(cls, v: Any) -> Origin:
        aliases = {"brazil": "br", "brasil": "br", "brazilian": "br", "abroad": "foreign"}
        return _enum_or_unknown(Origin, aliases.get(str(v).strip().lower(), v))  # type: ignore[no-any-return]

    @field_validator("techs", mode="before")
    @classmethod
    def _techs(cls, v: Any) -> list[str]:
        if not isinstance(v, list):
            return []
        return [str(t) for t in v if isinstance(t, str | int | float)]

    def canonical_techs(self) -> list[str]:
        found = {c for t in self.techs if (c := canonical_tech(t))}
        return sorted(found, key=str.lower)

    def fields(self) -> dict[str, Any]:
        return {
            "contract": self.contract.value,
            "level": self.level.value,
            "area": self.area.value,
            "workplace": self.workplace.value,
            "english": self.english.value,
            "origin": self.origin.value,
            "techs": self.canonical_techs(),
        }


def parse_answer(content: str, ids: Iterable[str]) -> dict[str, AiJob]:
    """Validate a model answer; entries with unknown ids are dropped."""
    text = content.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    data = json.loads(text)
    items = data.get("jobs") if isinstance(data, dict) else data
    if not isinstance(items, list):
        raise ValueError("answer has no 'jobs' list")
    wanted = set(ids)
    out: dict[str, AiJob] = {}
    for item in items:
        try:
            parsed = AiJob.model_validate(item)
        except ValidationError:
            continue
        if parsed.id in wanted:
            out[parsed.id] = parsed
    return out


# ------------------------------------------------------------------ providers
class ProviderUnavailable(Exception):
    """The provider cannot be used in this run (no access, retired, quota exhausted)."""


class _Retryable(Exception):
    def __init__(self, response: httpx.Response) -> None:
        super().__init__(f"HTTP {response.status_code}")
        self.response = response


def _retry_after(response: httpx.Response) -> float | None:
    for header in ("retry-after", "x-ratelimit-reset-requests", "x-ratelimit-timeremaining"):
        value = response.headers.get(header)
        if value:
            try:
                return max(0.0, float(value))
            except ValueError:
                continue
    return None


def _wait(state: RetryCallState) -> float:
    outcome = state.outcome
    if outcome is not None and outcome.failed:
        exc = outcome.exception()
        if isinstance(exc, _Retryable):
            ra = _retry_after(exc.response)
            if ra is not None:
                return ra
    return float(wait_exponential(multiplier=2, min=2, max=30)(state))


@dataclass
class Provider:
    name: str
    url: str
    model: str
    key: str = ""
    json_schema: bool = True
    rpm: float = 10.0
    timeout: float = 120.0
    extra_headers: dict[str, str] = field(default_factory=dict)

    def label(self) -> str:
        return f"{self.name}:{self.model}"


def providers_from_env(env: dict[str, str]) -> list[Provider]:
    if env.get("RADAR_AI", "").lower() in {"0", "off", "false", "no"}:
        return []
    out: list[Provider] = []
    rpm = float(env.get("RADAR_AI_RPM") or 10)
    if env.get("GITHUB_TOKEN") and env.get("RADAR_AI_GITHUB_MODELS", "1") != "0":
        out.append(
            Provider(
                name="github-models",
                url=GITHUB_MODELS_URL,
                model=env.get("RADAR_AI_GITHUB_MODEL") or "openai/gpt-4.1-mini",
                key=env["GITHUB_TOKEN"],
                rpm=min(rpm, 15.0),
                extra_headers={
                    "Accept": "application/vnd.github+json",
                    "X-GitHub-Api-Version": "2022-11-28",
                },
            )
        )
    if env.get("DEEPSEEK_API_KEY"):
        out.append(
            Provider(
                name="deepseek",
                url=DEEPSEEK_URL,
                model=env.get("RADAR_AI_DEEPSEEK_MODEL") or "deepseek-chat",
                key=env["DEEPSEEK_API_KEY"],
                json_schema=False,  # DeepSeek supports json_object only
                rpm=rpm,
            )
        )
    if env.get("RADAR_LLM_BASE_URL") and env.get("RADAR_LLM_MODEL"):
        base = env["RADAR_LLM_BASE_URL"].rstrip("/")
        out.append(
            Provider(
                name="openai-compatible",
                url=base if base.endswith("/chat/completions") else base + "/chat/completions",
                model=env["RADAR_LLM_MODEL"],
                key=env.get("RADAR_LLM_API_KEY", ""),
                json_schema=env.get("RADAR_LLM_JSON_SCHEMA", "1") != "0",
                rpm=rpm,
                timeout=float(env.get("RADAR_LLM_TIMEOUT") or 600),
            )
        )
    return out


def _schema() -> dict[str, Any]:
    enum = {
        "contract": [c.value for c in Contract],
        "level": [c.value for c in Level],
        "area": [c.value for c in Area],
        "workplace": [c.value for c in Workplace],
        "english": [c.value for c in Tri],
        "origin": [c.value for c in Origin],
    }
    item: dict[str, Any] = {
        "type": "object",
        "properties": {
            "id": {"type": "string"},
            **{k: {"type": "string", "enum": v} for k, v in enum.items()},
            "techs": {"type": "array", "items": {"type": "string"}},
        },
        "required": ["id", *enum, "techs"],
        "additionalProperties": False,
    }
    return {
        "name": "job_classification",
        "strict": True,
        "schema": {
            "type": "object",
            "properties": {"jobs": {"type": "array", "items": item}},
            "required": ["jobs"],
            "additionalProperties": False,
        },
    }


class Classifier:
    """Calls one provider, batch by batch, within a rate limit and a call budget."""

    def __init__(self, provider: Provider, client: httpx.AsyncClient, max_calls: int) -> None:
        self.provider = provider
        self.client = client
        self.max_calls = max_calls
        self.calls = 0
        self.limiter = AsyncLimiter(1, 60.0 / provider.rpm)

    def body(self, payload: list[dict[str, Any]]) -> dict[str, Any]:
        body: dict[str, Any] = {
            "model": self.provider.model,
            "temperature": 0,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": json.dumps({"jobs": payload}, ensure_ascii=False)},
            ],
        }
        if self.provider.json_schema:
            body["response_format"] = {"type": "json_schema", "json_schema": _schema()}
        else:
            body["response_format"] = {"type": "json_object"}
        return body

    async def _post(self, body: dict[str, Any]) -> httpx.Response:
        headers = {"Content-Type": "application/json", **self.provider.extra_headers}
        if self.provider.key:
            headers["Authorization"] = f"Bearer {self.provider.key}"
        async with self.limiter:
            response = await self.client.post(
                self.provider.url, json=body, headers=headers, timeout=self.provider.timeout
            )
        if response.status_code == 429 or response.status_code >= 500:
            ra = _retry_after(response)
            if response.status_code == 429 and ra is not None and ra > 120:
                raise ProviderUnavailable(f"rate limit: retry after {int(ra)}s")
            raise _Retryable(response)
        return response

    async def classify(self, payload: list[dict[str, Any]]) -> dict[str, AiJob]:
        if self.calls >= self.max_calls:
            raise ProviderUnavailable(f"call budget of {self.max_calls} used")
        self.calls += 1
        body = self.body(payload)
        retrying = AsyncRetrying(
            stop=stop_after_attempt(3),
            wait=_wait,
            retry=retry_if_exception(lambda e: isinstance(e, _Retryable | httpx.TransportError)),
            reraise=True,
        )
        response: httpx.Response | None = None
        try:
            async for attempt in retrying:
                with attempt:
                    response = await self._post(body)
        except _Retryable as exc:
            if exc.response.status_code == 429:
                raise ProviderUnavailable("rate limited (429)") from exc
            raise
        assert response is not None
        if response.status_code in {401, 403, 404, 410}:
            raise ProviderUnavailable(f"HTTP {response.status_code}: {response.text[:120]}")
        response.raise_for_status()
        try:
            data = response.json()
        except ValueError as exc:
            # a retired endpoint answering 200 "OK" lands here
            raise ProviderUnavailable(
                f"not an API answer: {response.headers.get('content-type')} {response.text[:40]!r}"
            ) from exc
        try:
            content = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise ProviderUnavailable(f"unexpected answer: {str(data)[:120]}") from exc
        return parse_answer(str(content), [p["id"] for p in payload])


# ------------------------------------------------------------------ cache + merge
def load_cache(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {"version": PROMPT_VERSION, "items": {}}
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("items"), dict):
        return {"version": PROMPT_VERSION, "items": {}}
    return data


def save_cache(path: Path, cache: dict[str, Any], keep: set[str]) -> None:
    items = {k: v for k, v in sorted(cache["items"].items()) if k in keep}
    out = {"version": PROMPT_VERSION, "items": items}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(out, ensure_ascii=False, separators=(",", ":"), indent=0) + "\n",
        encoding="utf-8",
    )


def apply_ai(
    job: Job, fields: dict[str, Any], model: str, allowed: frozenset[str] = DEFAULT_AI_FIELDS
) -> Job:
    """Merge an AI answer into a job. The AI only fills an allowed field the rules left
    "unknown"; a structured source field or a rule answer is never replaced, and an AI
    "unknown" never wins."""
    update: dict[str, Any] = {}
    structured = job._structured
    for name in FIELDS:
        value = fields.get(name)
        if name not in allowed or not value or value == "unknown" or name in structured:
            continue
        if getattr(job, name) != "unknown":
            continue
        update[name] = _enum_or_unknown(_ENUMS[name], value)
    techs = fields.get("techs")
    if "techs" in allowed and isinstance(techs, list) and not job.techs:
        update["techs"] = sorted({str(t) for t in techs}, key=str.lower)
    if update:
        changed = {k for k, v in update.items() if getattr(job, k) != v}
        for k, v in update.items():
            setattr(job, k, v)
        if changed:
            job.classified_by = f"ai:{model}"
    return job


BATCH = 15


async def classify_jobs(
    jobs: list[Job],
    raw_for: Callable[[Job], RawJob | None],
    cache_path: Path,
    env: dict[str, str] | None = None,
    client: httpx.AsyncClient | None = None,
) -> AiStats:
    """Fill the jobs' fields from the cache or the AI. Never raises: AI problems leave the
    rule-based values in place and are reported in the returned stats."""
    env = dict(os.environ) if env is None else env
    started = time.monotonic()
    stats = AiStats()
    allowed = ai_fields(env)
    cache = load_cache(cache_path)
    items: dict[str, Any] = cache["items"]
    todo: list[tuple[Job, RawJob, str]] = []
    for job in jobs:
        raw = raw_for(job)
        if raw is None or not raw.description.strip():
            continue
        h = text_hash(raw)
        hit = items.get(job.id)
        if hit and hit.get("h") == h:
            apply_ai(job, hit.get("f") or {}, str(hit.get("m") or "cache"), allowed)
            stats.cached += 1
        else:
            todo.append((job, raw, h))
    cached_models = sorted({str(v.get("m")) for v in items.values() if v.get("m")})
    if stats.cached and cached_models:
        stats.provider, stats.model = "cache", ", ".join(cached_models)
    providers = providers_from_env(env)
    if not todo or not providers:
        stats.status = "ok" if stats.cached else "off"
        stats.note = "" if providers else "no AI provider configured: rules only"
        save_cache(cache_path, cache, {j.id for j in jobs})
        stats.seconds = round(time.monotonic() - started, 1)
        return stats

    size = int(env.get("RADAR_AI_BATCH") or BATCH)
    max_calls = int(env.get("RADAR_AI_MAX_CALLS") or 140)
    notes: list[str] = []
    own_client = client is None
    http = client or httpx.AsyncClient()
    try:
        pending = todo
        for provider in providers:
            clf = Classifier(provider, http, max_calls)
            left: list[tuple[Job, RawJob, str]] = []
            for start in range(0, len(pending), size):
                batch = pending[start : start + size]
                try:
                    answers = await clf.classify([job_payload(j.id, r) for j, r, _ in batch])
                except ProviderUnavailable as exc:
                    notes.append(f"{provider.label()}: {exc}")
                    left.extend(pending[start:])
                    break
                except (httpx.HTTPError, ValueError) as exc:
                    log.warning("AI batch failed on %s: %r", provider.label(), exc)
                    stats.failed += len(batch)
                    continue
                stats.calls += 1
                stats.provider, stats.model = provider.name, provider.model
                for job, _raw, h in batch:
                    ans = answers.get(job.id)
                    if ans is None:
                        stats.failed += 1
                        continue
                    f = ans.fields()
                    items[job.id] = {"h": h, "m": provider.model, "f": f}
                    apply_ai(job, f, provider.model, allowed)
                    stats.classified += 1
            pending = left
            if not pending:
                break
        stats.failed += len(pending)
    finally:
        if own_client:
            await http.aclose()
    save_cache(cache_path, cache, {j.id for j in jobs})
    if stats.classified and not stats.failed:
        stats.status = "ok"
    elif stats.classified or stats.cached:
        stats.status = "partial"
    else:
        stats.status = "unavailable"
    stats.note = "; ".join(notes)[:400]
    stats.seconds = round(time.monotonic() - started, 1)
    return stats


async def check_providers(env: dict[str, str] | None = None) -> list[str]:
    """One tiny real call per configured provider: does it answer, and with which limits."""
    env = dict(os.environ) if env is None else env
    providers = providers_from_env(env)
    if not providers:
        return ["no AI provider configured (GITHUB_TOKEN / DEEPSEEK_API_KEY / RADAR_LLM_*)"]
    sample = RawJob(
        source="check",
        source_id="1",
        url="https://example.com/1",
        title="Desenvolvedor Python Pleno (remoto, PJ)",
        company="Exemplo",
        description="Requisitos: Python, Django e PostgreSQL. Contratação PJ, 100% remoto.",
    )
    lines: list[str] = []
    async with httpx.AsyncClient() as client:
        for provider in providers:
            clf = Classifier(provider, client, max_calls=1)
            headers = {"Content-Type": "application/json", **provider.extra_headers}
            if provider.key:
                headers["Authorization"] = f"Bearer {provider.key}"
            try:
                resp = await client.post(
                    provider.url,
                    json=clf.body([job_payload("check", sample)]),
                    headers=headers,
                    timeout=provider.timeout,
                )
            except httpx.HTTPError as exc:
                lines.append(f"{provider.label()}: transport error {exc!r}")
                continue
            limits = {k: v for k, v in resp.headers.items() if "ratelimit" in k.lower()}
            verdict = "ok"
            try:
                data = resp.json()
                content = data["choices"][0]["message"]["content"]
                parsed = parse_answer(str(content), ["check"])
                verdict = f"ok: {parsed['check'].fields()}" if "check" in parsed else "bad answer"
            except (ValueError, KeyError, IndexError, TypeError):
                verdict = "not an API answer"
            lines.append(
                f"{provider.label()}: HTTP {resp.status_code} "
                f"{resp.headers.get('content-type', '')} -> {verdict}; "
                f"body starts {resp.text[:60]!r}; limits {limits or 'none sent'}"
            )
    return lines
