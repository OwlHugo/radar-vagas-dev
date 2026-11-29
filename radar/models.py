"""Data models shared by collectors, normalization and output."""

from __future__ import annotations

from datetime import date
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, PrivateAttr


class Workplace(StrEnum):
    REMOTE = "remote"
    HYBRID = "hybrid"
    ONSITE = "onsite"
    UNKNOWN = "unknown"


class Contract(StrEnum):
    CLT = "clt"
    PJ = "pj"
    CONTRACTOR = "contractor"
    INTERNSHIP = "internship"
    UNKNOWN = "unknown"


class Level(StrEnum):
    INTERN = "intern"
    JUNIOR = "junior"
    MID = "mid"
    SENIOR = "senior"
    LEAD = "lead"
    UNKNOWN = "unknown"


class Area(StrEnum):
    BACKEND = "backend"
    FRONTEND = "frontend"
    FULLSTACK = "fullstack"
    MOBILE = "mobile"
    DATA = "data"
    AI_ML = "ai-ml"
    DEVOPS = "devops"
    QA = "qa"
    SECURITY = "security"
    GAMES = "games"
    EMBEDDED = "embedded"
    UNKNOWN = "unknown"


class Tri(StrEnum):
    """Yes / no / unknown answer."""

    YES = "yes"
    NO = "no"
    UNKNOWN = "unknown"


class Origin(StrEnum):
    BR = "br"
    FOREIGN = "foreign"
    UNKNOWN = "unknown"


class RawJob(BaseModel):
    """What a collector returns. Loose on purpose: each source fills what it has.

    ``description`` is used only for rule-based classification and is never written to the
    public output.
    """

    model_config = ConfigDict(extra="forbid")

    source: str
    source_id: str
    url: str
    title: str
    company: str = ""
    description: str = ""
    posted_at: date | None = None
    location: str = ""
    city: str = ""
    state: str = ""
    country: str = ""
    workplace_hint: str = ""
    contract_hint: str = ""
    level_hint: str = ""
    tags: list[str] = Field(default_factory=list)
    salary_min: float | None = None
    salary_max: float | None = None
    salary_currency: str | None = None
    salary_period: str | None = None  # "month" | "year" | "hour"
    brazil_eligible: bool | None = None  # True when the source already guarantees it
    origin_hint: Origin = Origin.UNKNOWN


class Job(BaseModel):
    """Normalized job. Only these fields are published (never the full description)."""

    model_config = ConfigDict(extra="forbid")

    id: str
    sources: list[str]
    urls: dict[str, str]
    url: str
    title: str
    company: str
    posted_at: date | None = None
    first_seen: date
    city: str = ""
    state: str = ""
    country: str = ""
    workplace: Workplace = Workplace.UNKNOWN
    contract: Contract = Contract.UNKNOWN
    level: Level = Level.UNKNOWN
    area: Area = Area.UNKNOWN
    techs: list[str] = Field(default_factory=list)
    salary_min: float | None = None
    salary_max: float | None = None
    salary_currency: str | None = None
    salary_period: str | None = None
    english: Tri = Tri.UNKNOWN
    origin: Origin = Origin.UNKNOWN
    #: "rules" or "ai:<model>" (AI filled at least one field the rules could not settle)
    classified_by: str = "rules"

    # In-memory only (never published): requisition codes of the raw title, word shingles of
    # the description for cross-company dedupe, and which fields came from structured source
    # data (those win over the AI).
    _codes: list[str] = PrivateAttr(default_factory=list)
    _shingles: frozenset[int] = PrivateAttr(default_factory=frozenset)
    _structured: frozenset[str] = PrivateAttr(default_factory=frozenset)


class AiStats(BaseModel):
    """What the AI classification did in one run."""

    provider: str | None = None
    model: str | None = None
    status: str = "off"  # off | ok | partial | unavailable
    note: str = ""
    cached: int = 0
    classified: int = 0
    failed: int = 0
    calls: int = 0
    seconds: float = 0.0


class SourceResult(BaseModel):
    """Outcome of one collector in one run."""

    source: str
    ok: bool
    raw: int = 0
    kept: int = 0
    error: str | None = None
    seconds: float = 0.0
    #: jobs kept from an earlier run of the same ISO week because this source failed now
    carried: int = 0
    skipped_reason: str | None = None


class RunReport(BaseModel):
    started_at: str
    finished_at: str
    sources: list[SourceResult]
    total_before_dedupe: int
    total_after_dedupe: int
    ai: AiStats = Field(default_factory=AiStats)
