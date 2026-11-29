"""Duplicate removal: the same opening seen on several sources becomes one Job.

Two postings are the same opening when
  * they point to the same URL, or
  * the company matches (normalized; small spelling differences allowed) and the titles are
    very similar (order-insensitive similarity >= 90) with no conflicting seniority, no
    different requisition codes and no different technologies named in the title.
The merged job keeps the list of sources and one URL per source.
"""

from __future__ import annotations

import hashlib
from collections import defaultdict
from collections.abc import Iterable

from rapidfuzz import fuzz, process

from radar.classify import classify_level, extract_techs
from radar.models import Area, Contract, Job, Level, Origin, Tri, Workplace
from radar.normalize import norm_company, norm_title, title_codes

TITLE_THRESHOLD = 90.0
COMPANY_THRESHOLD = 92.0

# Lower number = more authoritative URL (the employer's own ATS first)
SOURCE_PRIORITY: dict[str, int] = {
    "greenhouse": 0,
    "lever": 0,
    "ashby": 0,
    "inhire": 0,
    "gupy": 1,
    "recrutei": 1,
    "programathor": 2,
    "vagas123": 2,
    "remotar": 2,
    "github": 3,
    "hackernews": 3,
    "himalayas": 4,
    "remoteok": 4,
    "remotive": 4,
    "adzuna": 5,
    "jooble": 5,
}


def _priority(job: Job) -> tuple[int, str]:
    return (min(SOURCE_PRIORITY.get(s, 9) for s in job.sources), job.id)


def _compact(company: str) -> str:
    return norm_company(company).replace(" ", "")


class _UnionFind:
    def __init__(self, n: int) -> None:
        self.parent = list(range(n))

    def find(self, i: int) -> int:
        while self.parent[i] != i:
            self.parent[i] = self.parent[self.parent[i]]
            i = self.parent[i]
        return i

    def union(self, a: int, b: int) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[max(ra, rb)] = min(ra, rb)


def _levels_conflict(a: Level, b: Level) -> bool:
    return a != Level.UNKNOWN and b != Level.UNKNOWN and a != b


def same_opening(a: Job, b: Job) -> bool:
    """Title-level check used inside a company group (exposed for tests)."""
    if _levels_conflict(a.level, b.level):
        return False
    # a level word in one title and none (or another) in the other: different openings
    if classify_level(a.title) != classify_level(b.title):
        return False
    # requisition codes such as "PCS932" vs "PCS847" mean different openings
    codes_a, codes_b = set(title_codes(a.title)), set(title_codes(b.title))
    if codes_a and codes_b and codes_a != codes_b:
        return False
    ta, tb = norm_title(a.title), norm_title(b.title)
    if ta == tb:
        return True
    # "Desenvolvedor React" vs "Desenvolvedor Java": different stacks in the title
    techs_a, techs_b = set(extract_techs(a.title)), set(extract_techs(b.title))
    if techs_a and techs_b and techs_a != techs_b:
        return False
    return fuzz.token_sort_ratio(ta, tb) >= TITLE_THRESHOLD


def _company_groups(jobs: list[Job]) -> list[list[int]]:
    by_key: dict[str, list[int]] = defaultdict(list)
    for i, job in enumerate(jobs):
        by_key[_compact(job.company)].append(i)
    keys = [k for k in by_key if k and k != "unknown"]
    uf = _UnionFind(len(keys))
    for i, key in enumerate(keys):
        matches = process.extract(
            key, keys, scorer=fuzz.ratio, score_cutoff=COMPANY_THRESHOLD, limit=None
        )
        for _match, _score, j in matches:
            if j != i:
                uf.union(i, j)
    merged: dict[int, list[int]] = defaultdict(list)
    for idx, key in enumerate(keys):
        merged[uf.find(idx)].extend(by_key[key])
    groups = list(merged.values())
    groups.extend([i] for i in by_key.get("unknown", []) + by_key.get("", []))
    return groups


def _pick[T](values: Iterable[T], unknown: T) -> T:
    for v in values:
        if v != unknown:
            return v
    return unknown


def merge(group: list[Job]) -> Job:
    ordered = sorted(group, key=_priority)
    primary = ordered[0]
    sources: list[str] = []
    urls: dict[str, str] = {}
    for job in ordered:
        for s in job.sources:
            if s not in urls:
                sources.append(s)
                urls[s] = job.urls.get(s, job.url)
    posted = [j.posted_at for j in ordered if j.posted_at]
    techs = sorted({t for j in ordered for t in j.techs}, key=str.lower)
    salary_src = next((j for j in ordered if j.salary_min or j.salary_max), primary)
    location_src = next((j for j in ordered if j.city or j.state), primary)
    return primary.model_copy(
        update={
            "sources": sources,
            "urls": urls,
            "posted_at": min(posted) if posted else None,
            "first_seen": min(j.first_seen for j in ordered),
            "techs": techs,
            "city": location_src.city,
            "state": location_src.state,
            "country": _pick((j.country for j in ordered), ""),
            "workplace": _pick((j.workplace for j in ordered), Workplace.UNKNOWN),
            "contract": _pick((j.contract for j in ordered), Contract.UNKNOWN),
            "level": _pick((j.level for j in ordered), Level.UNKNOWN),
            "area": _pick((j.area for j in ordered), Area.UNKNOWN),
            "english": _pick((j.english for j in ordered), Tri.UNKNOWN),
            "origin": _pick((j.origin for j in ordered), Origin.UNKNOWN),
            "salary_min": salary_src.salary_min,
            "salary_max": salary_src.salary_max,
            "salary_currency": salary_src.salary_currency,
            "salary_period": salary_src.salary_period,
        }
    )


def dedupe(jobs: list[Job]) -> list[Job]:
    if not jobs:
        return []
    uf = _UnionFind(len(jobs))
    by_url: dict[str, int] = {}
    for i, job in enumerate(jobs):
        u = job.url.rstrip("/").lower()
        if u in by_url:
            uf.union(by_url[u], i)
        else:
            by_url[u] = i
    for group in _company_groups(jobs):
        for x in range(len(group)):
            for y in range(x + 1, len(group)):
                a, b = jobs[group[x]], jobs[group[y]]
                if uf.find(group[x]) == uf.find(group[y]):
                    continue
                if same_opening(a, b):
                    uf.union(group[x], group[y])
    clusters: dict[int, list[Job]] = defaultdict(list)
    for i, job in enumerate(jobs):
        clusters[uf.find(i)].append(job)
    result = [merge(c) for c in clusters.values()]
    # Openings kept apart can share company+title (e.g. same title, different level hint):
    # keep ids unique and deterministic by salting the colliding ones with their URL.
    seen: set[str] = set()
    for job in sorted(result, key=lambda j: (j.id, j.url)):
        if job.id in seen:
            job.id = hashlib.sha1(f"{job.id}|{job.url}".encode()).hexdigest()[:12]
        seen.add(job.id)
    result.sort(key=lambda j: (j.posted_at or j.first_seen, j.id), reverse=True)
    return result
