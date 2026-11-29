"""Rule-based classification (stage 1: no AI). When rules are unsure we answer "unknown"."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable

from radar.models import Area, Contract, Level, Tri, Workplace


def fold(text: str) -> str:
    """Lowercase and strip accents (keeps symbols like + # . for tech matching)."""
    nfkd = unicodedata.normalize("NFKD", text)
    return "".join(c for c in nfkd if not unicodedata.combining(c)).lower()


def _rx(pattern: str) -> re.Pattern[str]:
    return re.compile(pattern, re.IGNORECASE)


# --------------------------------------------------------------------------------------
# Technologies: canonical name -> regex over folded text. Boundaries are explicit because
# names like "Go", "C#" and ".NET" do not play well with \b.
_B = r"(?<![a-z0-9+#.])"  # left boundary
_E = r"(?![a-z0-9+#])"  # right boundary

TECHS: dict[str, str] = {
    "Python": r"python",
    "Django": r"django",
    "Flask": r"flask",
    "FastAPI": r"fast\s?api",
    "JavaScript": r"javascript|js(?=\W*(?:es6|vanilla))|ecmascript",
    "TypeScript": r"typescript|ts(?=\s*/\s*js)",
    "Node.js": r"node(?:\.?js)?(?!\s*red)",
    "NestJS": r"nest\.?js",
    "Express": r"express\.?js",
    "React": r"react(?:\.?js)?(?!\s*native)",
    "React Native": r"react[\s-]native",
    "Next.js": r"next\.?js",
    "Vue.js": r"vue(?:\.?js)?",
    "Angular": r"angular(?:\.?js)?",
    "Svelte": r"svelte",
    "Java": r"java(?!\s*script)",
    "Spring": r"spring(?:\s*boot)?",
    "Kotlin": r"kotlin",
    "Scala": r"scala",
    "C#": r"c#|c\s?sharp",
    ".NET": r"\.net(?:\s*core)?|dotnet|asp\.net",
    "C++": r"c\+\+",
    "Go": r"golang|go(?=\s*(?:lang|/|,|\)|developer|engineer|dev\b))",
    "Rust": r"rust",
    "Ruby": r"ruby",
    "Rails": r"rails|ror",
    "PHP": r"php",
    "Laravel": r"laravel",
    "Symfony": r"symfony",
    "Elixir": r"elixir",
    "Swift": r"swift(?!\s*code)",
    "Flutter": r"flutter",
    "Dart": r"dart",
    "Android": r"android",
    "iOS": r"ios",
    "SQL": r"sql(?!\s*server)",
    "PostgreSQL": r"postgres(?:ql)?",
    "MySQL": r"mysql",
    "SQL Server": r"sql\s*server|mssql",
    "Oracle": r"oracle|pl/?sql",
    "MongoDB": r"mongo(?:db)?",
    "Redis": r"redis",
    "Elasticsearch": r"elastic\s?search",
    "AWS": r"aws|amazon web services",
    "GCP": r"gcp|google cloud",
    "Azure": r"azure",
    "Docker": r"docker",
    "Kubernetes": r"kubernetes|k8s",
    "Terraform": r"terraform",
    "Kafka": r"kafka",
    "RabbitMQ": r"rabbit\s?mq",
    "GraphQL": r"graphql",
    "Spark": r"spark|pyspark",
    "Airflow": r"airflow",
    "dbt": r"dbt",
    "Databricks": r"databricks",
    "Snowflake": r"snowflake",
    "Power BI": r"power\s?bi",
    "Pandas": r"pandas",
    "PyTorch": r"pytorch",
    "TensorFlow": r"tensorflow",
    "LLM": r"llms?|large language models?|genai|generative ai|ia generativa",
    "LangChain": r"langchain|langgraph",
    "Selenium": r"selenium",
    "Cypress": r"cypress",
    "Playwright": r"playwright",
    "Linux": r"linux",
    "Delphi": r"delphi",
    "COBOL": r"cobol",
    "SAP ABAP": r"abap",
    "Salesforce": r"salesforce|apex",
    "Unity": r"unity(?:3d)?",
    "Tailwind": r"tailwind",
}

_TECH_RX: dict[str, re.Pattern[str]] = {
    name: re.compile(_B + "(?:" + pat + ")" + _E) for name, pat in TECHS.items()
}

# Source tags that map straight into the dictionary (lowercased folded tag -> canonical)
TAG_ALIASES: dict[str, str] = {
    "node": "Node.js",
    "nodejs": "Node.js",
    "node.js": "Node.js",
    "js": "JavaScript",
    "ts": "TypeScript",
    "reactjs": "React",
    "vuejs": "Vue.js",
    "golang": "Go",
    "go": "Go",
    "csharp": "C#",
    "dotnet": ".NET",
    "postgres": "PostgreSQL",
    "k8s": "Kubernetes",
    "ruby on rails": "Rails",
}


def extract_techs(*texts: str, tags: Iterable[str] = ()) -> list[str]:
    found: set[str] = set()
    for tag in tags:
        t = fold(tag).strip()
        if t in TAG_ALIASES:
            found.add(TAG_ALIASES[t])
            continue
        for name, rx in _TECH_RX.items():
            if rx.fullmatch(t):
                found.add(name)
    blob = fold(" \n ".join(texts))
    for name, rx in _TECH_RX.items():
        if rx.search(blob):
            found.add(name)
    # React Native implies the React match is not separate unless "react" appears alone too
    return sorted(found, key=str.lower)


# --------------------------------------------------------------------------------------
# Is this a software/dev job at all?
_DEV_TITLE = _rx(
    r"desenvolvedor|desenvolvedora|developer|\bdev\b|programador|programadora|"
    r"engenheir[oa]s? (?:de )?(?:software|dados|machine learning|ml|devops|confiabilidade|"
    r"qa|testes?|plataforma|computacao|sistemas|ia|inteligencia artificial|backend|back-end|"
    r"frontend|front-end|full[\s-]?stack|cloud|seguranca da informacao|aplicacoes|mobile)|"
    r"(?:software|backend|back-end|frontend|front-end|full[\s-]?stack|platform|infrastructure|"
    r"data|ml|machine learning|ai|devops|site reliability|reliability|security|mobile|ios|"
    r"android|qa|test|automation|product|founding|cloud|systems|staff|principal|research|"
    r"applied ai|llm|web|game|graphics|embedded|firmware|analytics|integration|api|"
    r"database|sre|forward deployed|solutions? software)\s+engineer|"
    r"\bsre\b|devops|devsecops|data scientist|cientista de dados|machine learning|"
    r"analista (?:de )?(?:sistemas|qa|testes?|dados|desenvolvimento|bi|business intelligence|"
    r"automacao|devops|cloud)|\bqa\b|quality assurance|tester|\bsdet\b|"
    r"arquitet[oa] (?:de )?(?:software|solucoes|dados|cloud|sistemas)|software architect|"
    r"tech lead|technical lead|lider tecnico|front[\s-]?end|back[\s-]?end|full[\s-]?stack|"
    r"\bmobile\b|\bandroid\b|\bios\b|\bml engineer|\bai engineer|data engineer|"
    r"engenharia de (?:software|dados)|software development|desenvolvimento de software|"
    r"cientista de ia|ai researcher|\bdba\b"
)
_NON_DEV_TITLE = _rx(
    r"\bvendas?\b|\bsales\b|comercial|marketing|recrut|recruit|talent|people partner|"
    r"customer success|\bcs\b|suporte|support|account (?:manager|executive)|"
    r"executiv[oa] de contas|pre[\s-]?vendas|pre[\s-]?sales|solutions? engineer|"
    r"civil|mecanic|eletric|eletricista|producao|quimic|agronom|ambiental|"
    r"seguranca do trabalho|manutencao|obras|florestal|alimentos|automotiv|"
    r"business development|\bsdr\b|\bbdr\b|copywriter|redator|social media|"
    r"motorista|vendedor|atendente|recepcionista|enfermeir|medic[oa]|professor|"
    r"product designer|ux designer|ui designer|designer|"
    r"desenvolvedor(?:a)? de (?:negocios|produtos? (?:de )?(?:moda|textil|alimentos))|"
    r"business developer|developer relations manager|desenvolvimento humano|"
    r"desenvolvimento organizacional|treinamento e desenvolvimento|\bt&d\b|"
    r"product manager|gerente de produto|product owner|scrum master|agile coach|"
    r"project manager|gerente de projetos?|program manager|delivery manager"
)


def is_dev_job(title: str) -> bool:
    t = fold(title)
    return bool(_DEV_TITLE.search(t)) and not _NON_DEV_TITLE.search(t)


# --------------------------------------------------------------------------------------
_LEVEL_RULES: list[tuple[Level, re.Pattern[str]]] = [
    (Level.INTERN, _rx(r"estagi|\bintern\b|internship|\bestagio\b|aprendiz|trainee")),
    (
        Level.LEAD,
        _rx(
            r"\blead\b|\blider\b|lideranca|\bstaff\b|principal|\bhead\b|manager|gerente|"
            r"coordenador|\bdirector\b|diretor|tech lead|arquitet|architect"
        ),
    ),
    (Level.SENIOR, _rx(r"senior|\bsr\b\.?|\biii\b|\biv\b|especialista|specialist")),
    (Level.MID, _rx(r"\bpleno\b|\bpl\b|mid[\s-]?level|\bmid\b|intermediate|\bii\b")),
    (Level.JUNIOR, _rx(r"junior|\bjr\b\.?|entry[\s-]level|\bi\b(?!\s*a\b)|new grad|graduate")),
]

_LEVEL_HINTS: dict[str, Level] = {
    "intern": Level.INTERN,
    "internship": Level.INTERN,
    "estagio": Level.INTERN,
    "entry": Level.JUNIOR,
    "entry-level": Level.JUNIOR,
    "entry level": Level.JUNIOR,
    "junior": Level.JUNIOR,
    "mid": Level.MID,
    "mid-level": Level.MID,
    "pleno": Level.MID,
    "senior": Level.SENIOR,
    "lead": Level.LEAD,
    "staff": Level.LEAD,
    "manager": Level.LEAD,
    "director": Level.LEAD,
    "principal": Level.LEAD,
    "executive": Level.LEAD,
}


def classify_level(title: str, hint: str = "") -> Level:
    t = fold(title)
    for level, rx in _LEVEL_RULES:
        if rx.search(t):
            return level
    h = fold(hint).strip()
    if h:
        for part in re.split(r"[,;/|]", h):
            if part.strip() in _LEVEL_HINTS:
                return _LEVEL_HINTS[part.strip()]
    return Level.UNKNOWN


# --------------------------------------------------------------------------------------
_AREA_RULES: list[tuple[Area, re.Pattern[str]]] = [
    (Area.FULLSTACK, _rx(r"full[\s-]?stack")),
    (Area.BACKEND, _rx(r"back[\s-]?end")),
    (Area.FRONTEND, _rx(r"front[\s-]?end")),
    (Area.MOBILE, _rx(r"\bmobile\b|android|\bios\b|flutter|react[\s-]native|kotlin|swift")),
    (
        Area.AI_ML,
        _rx(
            r"machine learning|\bml\b|\bai\b|\bia\b|inteligencia artificial|\bllm|genai|"
            r"generative|deep learning|nlp|computer vision|visao computacional|applied ai"
        ),
    ),
    (
        Area.DATA,
        _rx(
            r"\bdados\b|\bdata\b|\bbi\b|business intelligence|analytics|\betl\b|"
            r"cientista de dados|data scientist|\bdba\b|database"
        ),
    ),
    (
        Area.DEVOPS,
        _rx(
            r"devops|devsecops|\bsre\b|site reliability|reliability|\bcloud\b|infraestrutura|"
            r"infrastructure|\binfra\b|platform engineer|plataforma"
        ),
    ),
    (
        Area.QA,
        _rx(r"\bqa\b|quality|qualidade|\btestes?\b|\btest\b|tester|\bsdet\b|automacao de testes"),
    ),
    (Area.SECURITY, _rx(r"seguranca|security|appsec|pentest|ciberseguranca|cybersecurity")),
    (Area.GAMES, _rx(r"\bgames?\b|\bjogos?\b|unity|unreal|gameplay")),
    (Area.EMBEDDED, _rx(r"embarcad|embedded|firmware")),
    (Area.FRONTEND, _rx(r"\bui engineer|\bweb developer|react|angular|vue|next\.?js")),
    (
        Area.BACKEND,
        _rx(
            r"back[\s-]?end|\bapi\b|java\b|\.net|c#|php|golang|\bgo\b|ruby|rails|node|python|"
            r"elixir|scala|laravel|django|spring|delphi|cobol|abap"
        ),
    ),
]


def classify_area(title: str) -> Area:
    t = fold(title)
    for area, rx in _AREA_RULES:
        if rx.search(t):
            return area
    return Area.UNKNOWN


# --------------------------------------------------------------------------------------
_REMOTE = _rx(
    r"\bremot[oe]\b|\bremote\b|100% remoto|home[\s-]?office|telecommute|teletrabalho|anywhere"
)
_HYBRID = _rx(r"h[iy]brid[oa]?|\bhybrid\b")
_ONSITE = _rx(r"presencial|on[\s-]?site|in[\s-]office|office[\s-]based|\bonsite\b|in person")
_HYBRID_IN_TEXT = _rx(
    r"(?:modelo|regime|formato|trabalho|atuacao|atuar em modelo|modalidade)\s+h[iy]brid|"
    r"disponibilidade para (?:modelo |trabalho )?h[iy]brid|h[iy]brido \(\d|"
    r"\d\s*(?:x|vezes|dias)\s*(?:por|na)\s*semana\s*(?:no|na|em)\s*(?:escritorio|presencial)"
)


def classify_workplace(hint: str, description: str = "") -> Workplace:
    h = fold(hint)
    result = Workplace.UNKNOWN
    if _HYBRID.search(h):
        result = Workplace.HYBRID
    elif _REMOTE.search(h):
        result = Workplace.REMOTE
    elif _ONSITE.search(h):
        result = Workplace.ONSITE
    # Board labels sometimes lie: a "remote" label with an explicit hybrid clause in the text
    if result == Workplace.REMOTE and description and _HYBRID_IN_TEXT.search(fold(description)):
        return Workplace.HYBRID
    return result


# --------------------------------------------------------------------------------------
_CLT = _rx(r"\bclt\b|efetivo|vacancy_type_effective|\bcarteira assinada\b")
_PJ = _rx(r"\bpj\b|pessoa juridica|legal_entity|\blegal entity\b")
_CONTRACTOR_HINT = _rx(
    r"contractor|\bcontract\b|freelance|freelancer|prestacao de servico|cooperado|temporary"
)
_CONTRACTOR_TEXT = _rx(
    r"independent contractor|as an? contractor|contractor (?:role|position|basis|agreement)|"
    r"\b(?:b2b|freelance) contract|contrato de prestacao de servicos?"
)
_INTERN = _rx(r"estagio|internship|\bintern\b|vacancy_type_internship|aprendiz|trainee")


def classify_contract(hint: str, description: str = "", title: str = "") -> Contract:
    """Contract from the source field first, then the title, then explicit text clauses."""
    h = fold(f"{hint} {title}")
    clt, pj = bool(_CLT.search(h)), bool(_PJ.search(h))
    if clt and pj:
        return Contract.UNKNOWN  # "CLT ou PJ": not a single answer
    if clt:
        return Contract.CLT
    if pj:
        return Contract.PJ
    if _INTERN.search(h):
        return Contract.INTERNSHIP
    if _CONTRACTOR_HINT.search(fold(hint)):
        return Contract.CONTRACTOR
    d = fold(description)
    if d:
        clt, pj = bool(_CLT.search(d)), bool(_PJ.search(d))
        if clt != pj:
            return Contract.CLT if clt else Contract.PJ
        if not clt and _CONTRACTOR_TEXT.search(d):
            return Contract.CONTRACTOR
    return Contract.UNKNOWN


# --------------------------------------------------------------------------------------
_EN_WORDS = {
    "the", "and", "you", "with", "our", "for", "are", "will", "your", "team", "we", "to",
    "of", "in", "experience", "work", "is", "be", "on", "as", "who", "what",
}  # fmt: skip
_PT_WORDS = {
    "de", "e", "que", "para", "com", "voce", "uma", "nossa", "os", "as", "experiencia",
    "time", "na", "no", "em", "vaga", "trabalho", "sera", "nosso", "das", "dos",
}  # fmt: skip
_EN_REQUIRED_PT = _rx(
    r"ingles\s*(?:\w+\s){0,3}?(?:fluente|avancado|intermediario|conversacao|obrigatorio|"
    r"tecnico e conversacao|nivel (?:avancado|intermediario|b2|c1))|"
    r"(?:fluencia|fluente|proficiencia)\s+(?:em|no)\s+ingles|ingles\s*\((?:b2|c1|c2)"
)
_EN_OPTIONAL_PT = _rx(
    r"ingles\s*(?:\w+\s){0,3}?(?:desejavel|diferencial|e um plus|sera um diferencial|basico)|"
    r"(?:nao e|sem) (?:necessario|exigencia de|necessidade de) ingles"
)
_EN_REQUIRED_EN = _rx(
    r"(?:fluent|fluency|proficien\w*|advanced|excellent|strong|professional)\s+"
    r"(?:\w+\s){0,2}english|english\s*\((?:b2|c1|c2)|english (?:is )?required"
)


def text_language(text: str) -> str:
    words = re.findall(r"[a-z]+", fold(text))[:600]
    if len(words) < 25:
        return "unknown"
    en = sum(w in _EN_WORDS for w in words)
    pt = sum(w in _PT_WORDS for w in words)
    if en > pt * 1.5:
        return "en"
    if pt > en * 1.5:
        return "pt"
    return "unknown"


def classify_english(title: str, description: str) -> Tri:
    d = fold(description)
    if _EN_OPTIONAL_PT.search(d):
        return Tri.NO
    if _EN_REQUIRED_PT.search(d) or _EN_REQUIRED_EN.search(d):
        return Tri.YES
    lang = text_language(description)
    if lang == "en":
        return Tri.YES  # the posting itself is in English: day-to-day work in English
    return Tri.UNKNOWN


# --------------------------------------------------------------------------------------
# Brazil eligibility for international boards
_BR_LOC = _rx(
    r"\bbrazil\b|\bbrasil\b|\bbr\b|sao paulo|rio de janeiro|belo horizonte|curitiba|"
    r"florianopolis|porto alegre|recife|campinas|brasilia|salvador|fortaleza|goiania"
)
_LATAM_LOC = _rx(
    r"latam|lat\s?am|latin america|south america|america latina|americas\b|"
    r"\bamerica do sul\b|central and south america|south & central america"
)
_WORLD_LOC = _rx(
    r"worldwide|anywhere|\bglobal\b|any time\s?zone|all countries|remote[\s,-]*global|"
    r"international|\bwork from anywhere\b|everywhere"
)
_OTHER_COUNTRY = _rx(
    r"\b(?:us|usa|u\.s\.|united states|canada|uk|united kingdom|europe|eu|emea|apac|asia|"
    r"india|ukraine|poland|germany|france|spain|portugal|netherlands|ireland|israel|"
    r"australia|japan|singapore|philippines|north america|namer|only)\b"
)


def location_is_brazil_eligible(location: str) -> bool:
    """True if any part of a location string clearly includes people in Brazil."""
    for part in re.split(r"[;|/]|\bor\b|\bou\b", fold(location)):
        if not part.strip():
            continue
        if _BR_LOC.search(part) or _LATAM_LOC.search(part):
            return True
        if _WORLD_LOC.search(part) and not _OTHER_COUNTRY.search(part):
            return True
    return False


def location_mentions_brazil(location: str) -> bool:
    return bool(_BR_LOC.search(fold(location)))
