"""Normalization: RawJob (one per source) -> Job (published model).

The ``Job`` model lives in :mod:`radar.models`; it is re-exported here because this module is
where a raw posting becomes a job.
"""

from __future__ import annotations

import hashlib
import re
from datetime import date

from radar.classify import (
    classify_area,
    classify_contract,
    classify_english,
    classify_level,
    classify_workplace,
    clean_text,
    clean_title,
    extract_required_techs,
    fold,
    is_dev_job,
    location_is_brazil_eligible,
    location_mentions_brazil,
)
from radar.models import Job, Origin, RawJob, Workplace

__all__ = [
    "Job",
    "job_key",
    "norm_company",
    "norm_title",
    "normalize",
    "shingles",
    "structured_fields",
]

#: sources that are the employer's own applicant tracking system
EMPLOYER_ATS = frozenset({"greenhouse", "lever", "ashby", "inhire"})

_COMPANY_SUFFIXES = re.compile(
    r"\b(?:ltda|ltd|s a|s\.?a\.?|s/a|inc|llc|corp|corporation|co|me|eireli|epp|gmbh|plc|"
    r"tecnologia|technologies|technology|tech|software|sistemas|solucoes|solutions|digital|"
    r"group|grupo|do brasil|brasil|brazil|labs|hq|ai)\b\.?"
)
_TITLE_NOISE = re.compile(
    r"\(a\)|\(o\)|\(e\)|\(as\)|\(os\)|/a\b|\bpessoa\b|\[[^\]]*\]|100%|"
    r"\b(?:remoto|remote|hibrido|hybrid|presencial|vaga|urgente|home office|banco de talentos|"
    r"pj|clt|brazil|brasil|latam)\b"
)


def norm_company(name: str) -> str:
    t = fold(name)
    t = " ".join(re.sub(r"[^\w\s]", " ", t).split())
    stripped = " ".join(_COMPANY_SUFFIXES.sub(" ", t).split())
    return stripped or t


def norm_title(title: str) -> str:
    t = fold(title)
    t = re.sub(r"\bdesenvolvedora\b", "desenvolvedor", t)
    t = re.sub(r"\bengenheira\b", "engenheiro", t)
    t = re.sub(r"\bprogramadora\b", "programador", t)
    t = re.sub(r"\bdesenvolvedor(?:es)?\b", "desenvolvedor", t)
    t = _TITLE_NOISE.sub(" ", t)
    t = re.sub(r"\b(?:sr|sênior)\b", "senior", t)
    t = re.sub(r"\bjr\b", "junior", t)
    t = re.sub(r"\bpl\b", "pleno", t)
    t = re.sub(r"[^\w\s+#]", " ", t)
    return " ".join(t.split())


_CODE = re.compile(r"\b\w*\d\w*\b")


def title_codes(title: str) -> list[str]:
    """Tokens with digits (requisition codes like "32719" or "PCS932"), kept apart from noise."""
    return sorted(set(_CODE.findall(fold(title))))


def job_key(company: str, title: str) -> str:
    codes = ",".join(title_codes(title))
    raw = f"{norm_company(company)}|{norm_title(title)}|{codes}"
    return hashlib.sha1(raw.encode()).hexdigest()[:12]


_CITY_STATE = re.compile(r"^\s*([^,\-/]+?)\s*[,/-]\s*([A-Z]{2})\b")


def _split_location(raw: RawJob) -> tuple[str, str, str]:
    city, state, country = raw.city.strip(), raw.state.strip().upper(), raw.country.strip()
    if not city and raw.location:
        m = _CITY_STATE.match(raw.location)
        if m:
            city, state = m.group(1).strip(), m.group(2)
    if not country and (state or raw.brazil_eligible):
        country = "BR" if state else country
    if country.lower() in {"brasil", "brazil", "br"}:
        country = "BR"
    return city, state[:2] if len(state) <= 3 else "", country


def shingles(text: str, size: int = 5, limit: int = 4000) -> frozenset[int]:
    """Hashes of overlapping word n-grams of a text (for near-copy detection)."""
    words = re.findall(r"\w+", fold(text[:limit]))
    if len(words) < size:
        return frozenset()
    return frozenset(hash(" ".join(words[i : i + size])) for i in range(len(words) - size + 1))


def employer_in_brazil(raw: RawJob) -> bool:
    """A Brazilian company's own ATS posting for a job located in Brazil."""
    return (
        raw.source in EMPLOYER_ATS
        and raw.origin_hint == Origin.BR
        and (raw.country.upper() == "BR" or location_mentions_brazil(raw.location))
    )


def structured_fields(raw: RawJob) -> frozenset[str]:
    """Fields the source states in a structured field (they win over the AI)."""
    out: set[str] = set()
    if classify_contract(raw.contract_hint, employer_br=employer_in_brazil(raw)) != "unknown":
        out.add("contract")
    if classify_workplace(raw.workplace_hint) != Workplace.UNKNOWN:
        out.add("workplace")
    if raw.level_hint and classify_level("", raw.level_hint) != "unknown":
        out.add("level")
    if raw.origin_hint != Origin.UNKNOWN:
        out.add("origin")
    return frozenset(out)


def normalize(raw: RawJob, today: date, first_seen: date | None = None) -> Job | None:
    """Return a Job, or None if this posting is not a dev job open to people in Brazil."""
    raw_title = " ".join(raw.title.split())
    if not raw_title or not is_dev_job(raw_title):
        return None
    eligible = raw.brazil_eligible
    if eligible is None:
        eligible = location_is_brazil_eligible(raw.location)
    if not eligible:
        return None

    raw_company = " ".join(raw.company.split()) or "unknown"
    title = clean_title(raw_title) or raw_title
    company = clean_text(raw_company) or raw_company
    desc = raw.description
    techs = extract_required_techs(title, desc, tags=raw.tags)
    workplace = classify_workplace(raw.workplace_hint, desc)
    city, state, country = _split_location(raw)
    if workplace == Workplace.REMOTE:
        # city is irrelevant for remote roles and often just the company HQ
        city, state = "", ""

    smin, smax = raw.salary_min, raw.salary_max
    if smin is not None and smin <= 0:
        smin = None
    if smax is not None and smax <= 0:
        smax = None
    if smin is not None and smax is not None and smin > smax:
        smin, smax = smax, smin
    has_salary = smin is not None or smax is not None

    job = Job(
        # the id keeps using the raw title and company, so ids stay stable across runs
        id=job_key(raw_company, raw_title),
        sources=[raw.source],
        urls={raw.source: raw.url},
        url=raw.url,
        title=title,
        company=company,
        posted_at=raw.posted_at,
        first_seen=first_seen or today,
        city=city,
        state=state,
        country=country,
        workplace=workplace,
        contract=classify_contract(
            raw.contract_hint, desc, raw_title, employer_br=employer_in_brazil(raw)
        ),
        level=classify_level(title, raw.level_hint),
        area=classify_area(title),
        techs=techs,
        salary_min=smin,
        salary_max=smax,
        salary_currency=(raw.salary_currency or None) if has_salary else None,
        salary_period=(raw.salary_period or None) if has_salary else None,
        english=classify_english(title, desc),
        origin=raw.origin_hint if raw.origin_hint else Origin.UNKNOWN,
    )
    job._codes = title_codes(raw_title)
    job._shingles = shingles(desc)
    job._structured = structured_fields(raw)
    return job
