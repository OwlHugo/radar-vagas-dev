"""Duplicate removal: the same opening seen on several sources becomes one Job.

Two postings are the same opening when
  * they point to the same URL, or
  * the company matches and the titles are very similar (order-insensitive similarity >= 90)
    with no conflicting seniority, no different requisition codes and no different
    technologies named in the title. Companies match when their normalized names are equal or
    nearly equal, when one name only adds words to the other ("Stefanini" / "Stefanini
    Latam"), or when ``config/company_aliases.yaml`` lists them as the same employer
    (brand / parent company: "HostGator" / "Newfold Digital"), or
  * the companies differ but the normalized titles are equal and the descriptions are near
    copies (word 5-gram overlap >= 0.6): an agency or a brand reposting the same text.
The merged job keeps the list of sources and one URL per source.
"""

from __future__ import annotations

import hashlib
from collections import defaultdict
from collections.abc import Iterable
from pathlib import Path

import yaml
from rapidfuzz import fuzz, process

from radar.classify import classify_level, extract_techs
from radar.models import Area, Contract, Job, Level, Origin, Tri, Workplace
from radar.normalize import norm_company, norm_title, title_codes

TITLE_THRESHOLD = 90.0
COMPANY_THRESHOLD = 92.0
TEXT_THRESHOLD = 0.6  # Jaccard of description 5-grams for cross-company duplicates


class Aliases:
    """Company alias groups: compact name -> canonical display name."""

    def __init__(self, groups: dict[str, list[str]] | None = None) -> None:
        self.canonical: dict[str, str] = {}
        for name, others in (groups or {}).items():
            for alias in [name, *(others or [])]:
                self.canonical[_compact(str(alias))] = str(name)

    def key(self, company: str) -> str:
        compact = _compact(company)
        name = self.canonical.get(compact)
        return _compact(name) if name else compact

    def display(self, company: str) -> str:
        return self.canonical.get(_compact(company), company)


def load_aliases(path: Path) -> Aliases:
    if not path.exists():
        return Aliases()
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return Aliases(data.get("aliases") or {})


# Lower number = more authoritative URL (the employer's own ATS first)
SOURCE_PRIORITY: dict[str, int] = {
    "greenhouse": 0,
    "lever": 0,
    "ashby": 0,
    "inhire": 0,
    "geekhunter": 1,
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


def _codes(job: Job) -> set[str]:
    return set(job._codes or title_codes(job.title))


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
    codes_a, codes_b = _codes(a), _codes(b)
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


def _words_prefix(short: str, long: str) -> bool:
    """True when the words of ``short`` start the words of ``long`` ("stefanini" / "stefanini
    latam"); the short name needs 4+ letters so "nu" or "inter" alone do not swallow others."""
    a, b = short.split(), long.split()
    return len("".join(a)) >= 4 and len(a) < len(b) and b[: len(a)] == a


def _company_groups(jobs: list[Job], aliases: Aliases) -> list[list[int]]:
    by_key: dict[str, list[int]] = defaultdict(list)
    spaced: dict[str, str] = {}
    for i, job in enumerate(jobs):
        key = aliases.key(job.company)
        by_key[key].append(i)
        spaced.setdefault(key, norm_company(aliases.display(job.company)))
    keys = [k for k in by_key if k and k != "unknown"]
    uf = _UnionFind(len(keys))
    for i, key in enumerate(keys):
        matches = process.extract(
            key, keys, scorer=fuzz.ratio, score_cutoff=COMPANY_THRESHOLD, limit=None
        )
        for _match, _score, j in matches:
            if j != i:
                uf.union(i, j)
    by_first: dict[str, list[int]] = defaultdict(list)
    for i, key in enumerate(keys):
        words = spaced[key].split()
        if words:
            by_first[words[0]].append(i)
    for idxs in by_first.values():
        for x in idxs:
            for y in idxs:
                if x != y and _words_prefix(spaced[keys[x]], spaced[keys[y]]):
                    uf.union(x, y)
    merged: dict[int, list[int]] = defaultdict(list)
    for idx, key in enumerate(keys):
        merged[uf.find(idx)].extend(by_key[key])
    groups = list(merged.values())
    groups.extend([i] for i in by_key.get("unknown", []) + by_key.get("", []))
    return groups


def text_overlap(a: Job, b: Job) -> float:
    sa, sb = a._shingles, b._shingles
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


def same_text_opening(a: Job, b: Job) -> bool:
    """Cross-company check: equal titles and near-copy descriptions."""
    if norm_title(a.title) != norm_title(b.title):
        return False
    if _levels_conflict(a.level, b.level):
        return False
    codes_a, codes_b = _codes(a), _codes(b)
    if codes_a and codes_b and codes_a != codes_b:
        return False
    return text_overlap(a, b) >= TEXT_THRESHOLD


def _pick[T](values: Iterable[T], unknown: T) -> T:
    for v in values:
        if v != unknown:
            return v
    return unknown


def merge(group: list[Job], aliases: Aliases | None = None) -> Job:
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
    company = (aliases or Aliases()).display(primary.company)
    return primary.model_copy(
        update={
            "company": company,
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


def dedupe(jobs: list[Job], aliases: Aliases | None = None) -> list[Job]:
    if not jobs:
        return []
    aliases = aliases or Aliases()
    uf = _UnionFind(len(jobs))
    by_url: dict[str, int] = {}
    for i, job in enumerate(jobs):
        u = job.url.rstrip("/").lower()
        if u in by_url:
            uf.union(by_url[u], i)
        else:
            by_url[u] = i
    company_of: dict[int, int] = {}
    for g, group in enumerate(_company_groups(jobs, aliases)):
        for i in group:
            company_of[i] = g
        for x in range(len(group)):
            for y in range(x + 1, len(group)):
                a, b = jobs[group[x]], jobs[group[y]]
                if uf.find(group[x]) == uf.find(group[y]):
                    continue
                if same_opening(a, b):
                    uf.union(group[x], group[y])
    # different companies, same title, same text
    by_title: dict[str, list[int]] = defaultdict(list)
    for i, job in enumerate(jobs):
        if job._shingles:
            by_title[norm_title(job.title)].append(i)
    for idxs in by_title.values():
        for x in range(len(idxs)):
            for y in range(x + 1, len(idxs)):
                i, j = idxs[x], idxs[y]
                if company_of.get(i) == company_of.get(j) or uf.find(i) == uf.find(j):
                    continue
                if same_text_opening(jobs[i], jobs[j]):
                    uf.union(i, j)
    clusters: dict[int, list[Job]] = defaultdict(list)
    for i, job in enumerate(jobs):
        clusters[uf.find(i)].append(job)
    result = [merge(c, aliases) for c in clusters.values()]
    # Openings kept apart can share company+title (e.g. same title, different level hint):
    # keep ids unique and deterministic by salting the colliding ones with their URL.
    seen: set[str] = set()
    for job in sorted(result, key=lambda j: (j.id, j.url)):
        if job.id in seen:
            job.id = hashlib.sha1(f"{job.id}|{job.url}".encode()).hexdigest()[:12]
        seen.add(job.id)
    result.sort(key=lambda j: (j.posted_at or j.first_seen, j.id), reverse=True)
    return result
