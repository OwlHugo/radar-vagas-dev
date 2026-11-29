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
    # "Go" alone is an English verb: count it after "em/com/in/with ..." or before "/ , )".
    "Go": r"golang|go(?=\s*(?:lang|/|,|\)|developer|engineer|dev\b))|"
    r"(?:(?<=\bem )|(?<=\bcom )|(?<=\bin )|(?<=\bwith )|(?<=\bde ))go\b(?![-'])",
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


def canonical_tech(name: str) -> str | None:
    """Map a free-form technology name (a source tag, an AI answer) to the dictionary name."""
    t = fold(name).strip()
    if t in TAG_ALIASES:
        return TAG_ALIASES[t]
    for canon, rx in _TECH_RX.items():
        if rx.fullmatch(t) or t == fold(canon):
            return canon
    return None


def extract_techs(*texts: str, tags: Iterable[str] = ()) -> list[str]:
    found: set[str] = set()
    for tag in tags:
        canon = canonical_tech(tag)
        if canon:
            found.add(canon)
    blob = fold(" \n ".join(texts))
    for name, rx in _TECH_RX.items():
        if rx.search(blob):
            found.add(name)
    return sorted(found, key=str.lower)


# --------------------------------------------------------------------------------------
# Sections of a posting. Technologies are read from the title and the requirements, not from
# "about us", benefits or nice-to-have sections (where the company's whole stack shows up).
_REQ_HEADER = _rx(
    r"requisitos?(?: (?:obrigatorios|tecnicos|minimos|necessarios|e qualificacoes))?|"
    r"pre[\s-]?requisitos|qualificac(?:ao|oes)(?: (?:necessarias|tecnicas|obrigatorias))?|"
    r"o que (?:voce|vc) (?:precisa|deve|vai precisar|traz|tem|ja (?:tem|sabe))\b[\w ]*|"
    r"o que (?:esperamos|buscamos|procuramos|precisamos|e necessario|e preciso)[\w ]*|"
    r"(?:voce|vc) (?:precisa|deve|vai precisar)\b[\w ]*|e importante que voce[\w ]*|"
    r"para (?:essa|esta) vaga[\w ]*|sobre voce|seu perfil|perfil(?: (?:desejado|tecnico|"
    r"profissional|da vaga|ideal))?|conhecimentos?(?: (?:necessarios|obrigatorios|tecnicos|"
    r"exigidos|requeridos))?|"
    r"habilidades(?: (?:necessarias|tecnicas|e competencias|mandatorias|obrigatorias))?|"
    r"conhecimentos? (?:tecnicos? )?(?:minimos?|essenciais|obrigatorios)|obrigatorios|"
    r"quem (?:buscamos|procuramos|voce e)|perfil (?:buscado|que buscamos|que procuramos)|"
    r"competencias(?: tecnicas)?|experiencias?(?: (?:necessarias?|exigidas?|obrigatorias?))?|"
    r"stack (?:obrigatoria|necessaria|exigida)|tecnologias (?:obrigatorias|necessarias)|"
    r"requirements?|requisites|(?:minimum|basic|required|key) qualifications|qualifications|"
    r"what (?:you(?:'ll| will)? (?:need|bring|have)|we(?:'re| are)? (?:looking for|expect|need))"
    r"[\w ]*|who you are|about you|you (?:have|bring|are|should have)[\w ]*|"
    r"must[\s-]?haves?|(?:required |technical |key )?skills(?: (?:and|&) experience)?|"
    r"your (?:profile|skills|experience|background)|experience|ideal candidate|"
    r"(?:you(?:'re| are)|you(?:'ll| will| might| may)? be) a (?:good|great|strong) fit[\w ]*|"
    r"you may be a fit[\w ]*"
)
_NICE_HEADER = _rx(
    r"[\w ]*\b(?:diferencia(?:l|is)|desejave(?:l|is)|nice[\s-]to[\s-]haves?)\b[\w ]*|"
    r"seria (?:legal|bom|otimo|um diferencial)[\w ]*|(?:e )?um plus|plus|bonus(?: points)?|"
    r"nice[\s-]to[\s-]haves?[\w ]*|preferred(?: qualifications| skills| experience)?|"
    r"extra points|good to have|it'?s a plus|pontos extras|"
    r"requisitos desejaveis|conhecimentos desejaveis|"
    r"(?:you(?:'ll| will)? be )?(?:an? )?(?:exceptional|extra|even better) fit[\w ]*|"
    r"you(?:'ll| will)? stand out[\w ]*|(?:voce )?se destaca(?:ra)?[\w ]*|"
    r"(?:it would be )?(?:great|nice) if you[\w ]*|advantageous|differentials|"
    r"(?:vai|vao|iria|seria|sera) ser (?:incrivel|otimo|legal|bom|um diferencial)[\w ]*|"
    r"(?:sera|seria) (?:incrivel|otimo|legal) se[\w ]*|contam? pontos[\w ]*|"
    r"bonus points?[\w ]*"
)
_ABOUT_HEADER = _rx(
    r"beneficios?[\w ]*|benefits?[\w ]*|perks[\w ]*|o que oferecemos[\w ]*|"
    r"what we offer[\w ]*|why (?:join|work)[\w ]*|"
    r"sobre (?!voce)[\w ]*|about (?!you)[\w ]*|quem somos|"
    r"nossa (?:stack|empresa|cultura|historia)[\w ]*|our (?:stack|company|culture|story)[\w ]*|"
    r"(?:tech|technology) stack|stack (?:tecnologica|do time|da empresa)|"
    r"equal opportunity[\w ]*|diversidade[\w ]*"
)
_OTHER_HEADER = _rx(
    r"responsabilidades[\w ]*|responsibilities|atividades[\w ]*|atribuic(?:ao|oes)[\w ]*|"
    r"what you(?:'ll| will) do|your (?:role|day|mission)[\w ]*|o que voce (?:vai|ira) fazer|"
    r"no seu dia a dia|missao[\w ]*|the role|the job|local[\w ]*|salario|remuneracao|"
    r"compensation[\w ]*|contratacao|modelo de (?:trabalho|contratacao)|processo seletivo|"
    r"etapas[\w ]*|hiring process|how to apply|como se candidatar|informacoes adicionais|"
    r"additional information|descricao(?: da vaga)?|job description|"
    r"(?:sobre|about) (?:a|o|the) (?:vaga|role|position|oportunidade|opportunity)"
)
_HEADER_LINE = re.compile(r"^[^\w]*(?P<h>[\w'’ /&,()-]{3,70}?)\s*[:?!.]?\s*[^\w]*$")
_INLINE_HEADER = re.compile(r"^[^\w]*(?P<h>[\w'’ /&()-]{3,40}?)\s*:\s*(?P<rest>\S.*)$")


def _kind(head: str) -> str | None:
    head = " ".join(head.replace("’", "'").split())
    if len(head.split()) > 12:
        return None
    if _OTHER_HEADER.fullmatch(head):
        return "other"
    if _NICE_HEADER.fullmatch(head):
        return "nice"
    if _ABOUT_HEADER.fullmatch(head):
        return "about"
    if _REQ_HEADER.fullmatch(head):
        return "req"
    return None


# "... arquitetura distribuída. São diferenciais para essa vaga: IA no SDLC, Spring": a
# nice-to-have list that starts in the middle of a line becomes its own line.
_NICE_SPLIT = re.compile(
    r"(?:\b(?:s[ãa]o|ser[áa]|como|com os|seria|e|é)\s+(?:um\s+|uma\s+)?)?"
    r"\b(?:diferenciais|diferencial|desej[áa]vel|desej[áa]veis|nice[\s-]to[\s-]haves?|"
    r"bonus points|it'?s a plus)\b[^:\n.]{0,40}:",
    re.IGNORECASE,
)


def _sections(description: str) -> list[tuple[str | None, str]]:
    """(section kind, line) for every non-empty line; kind None before the first header."""
    out: list[tuple[str | None, str]] = []
    mode: str | None = None
    description = _NICE_SPLIT.sub(lambda m: "\n" + m.group(0), description)
    for raw_line in description.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        folded = fold(line)
        m = _HEADER_LINE.match(folded) if len(line) <= 90 else None
        kind = _kind(m.group("h")) if m else None
        if kind is not None:
            mode = kind
            continue
        inline = _INLINE_HEADER.match(folded)
        ikind = _kind(inline.group("h")) if inline else None
        if inline and ikind is not None:
            mode = ikind
            out.append((mode, line[len(line) - len(inline.group("rest")) :]))
            continue
        out.append((mode, line))
    return out


# A single requirement line that says it is optional: "AWS e GCP (diferencial)",
# "Terraform será considerado diferencial", "Kafka is a plus".
_NICE_LINE = _rx(
    r".*(?:\(\s*(?:diferencial|desejavel|plus|nice to have|optional|opcional)\s*\)|"
    r"(?:sera|e|eh|sao|seria|sera considerado|considerado|como) (?:um )?diferencia(?:l|is)|"
    r"desejavel|(?:is|are|as|be) a (?:big |strong |huge )?(?:plus|bonus)|nice[\s-]to[\s-]have|"
    r"(?:is|are) (?:a )?(?:nice|good) to have|preferred but not required|is preferred).*"
)


_SENTENCE_END = re.compile(r"(?<=[.;!?])\s+(?=[A-ZÀ-Ý])")


def _required_lines(sections: list[tuple[str | None, str]], kinds: set[str | None]) -> str:
    out: list[str] = []
    for kind, line in sections:
        if kind not in kinds:
            continue
        kept = [s for s in _SENTENCE_END.split(line) if not _NICE_LINE.fullmatch(fold(s))]
        if kept:
            out.append(" ".join(kept))
    return "\n".join(out)


def requirements_text(description: str) -> str | None:
    """Text of the requirements sections, or None when the posting has no such header.

    Lines that call themselves optional ("... (diferencial)", "... is a plus") are left out.
    """
    sections = _sections(description)
    if not any(kind == "req" for kind, _ in sections):
        return None
    return _required_lines(sections, {"req"})


def without_stop_sections(description: str) -> str:
    """The description minus about-us / benefits / nice-to-have sections."""
    return _required_lines(_sections(description), {None, "req", "other"})


def extract_required_techs(title: str, description: str, tags: Iterable[str] = ()) -> list[str]:
    """Technologies asked for: title + requirements section (+ source tags).

    Without a requirements header, the description minus the about-us, benefits and
    nice-to-have sections is used.
    """
    req = requirements_text(description)
    body = req if req is not None else without_stop_sections(description)
    return extract_techs(title, body, tags=tags)


# --------------------------------------------------------------------------------------
# Titles as the sources send them: leading requisition codes, emojis, ALL CAPS.
_EMOJI = re.compile(
    "[\U0001f000-\U0001faff\U00002600-\U000027bf\U0001f900-\U0001f9ff\U00002b00-\U00002bff"
    "\U0000fe00-\U0000fe0f\U0000200d\U000020e3\U0001f1e6-\U0001f1ff\u2022\u25aa-\u25fe\u2b50]+"
)
_LEAD_CODE = re.compile(
    r"^\s*(?:[\[(]\s*)?(?:(?:vaga|job|ref|req|cod|codigo|código|id)\.?\s*[-#:nº°]*\s*|"
    r"[a-z]{1,4}-(?=\d{4,}))?"
    r"#?\d{3,}[\w-]*\s*(?:[\])]\s*)?(?:[-–—:|/.]+\s*|\s+(?=[A-Za-zÀ-ÿ]))",
    re.IGNORECASE,
)
_TRAIL_CODE = re.compile(
    r"\s*(?:[-–—|]\s*#?|#|\((?:ref\.?\s*|req\.?\s*|#)?)(?!(?:19|20)\d{2}\b)\d{4,}\)?\s*$", re.I
)  # a trailing year ("- 2026") is not a code
_KEEP_UPPER = {
    "QA", "SRE", "PHP", "AWS", "GCP", "API", "APIs", "TI", "BI", "CLT", "PJ", "IA", "AI", "ML",
    "UX", "UI", "SAP", "ABAP", "SQL", "BR", "SR", "JR", "PL", "II", "III", "IV", "ERP", "CRM",
    "RPA", "ETL", "LLM", "NLP", "IOT", "IoT", "DBA", "SDET", "CI/CD", "HTML", "CSS", "JS", "TS",
    "N1", "N2", "N3", "B2B", "SAAS", "SaaS", "PCD", "PcD", "AEM", "BPM", "ECM", "LATAM", "C#",
    ".NET", "VTEX", "SAS", "SSIS", "GO", "IOS", "iOS", "DEVOPS", "DevOps", "OCR", "MLOPS",
}  # fmt: skip
_SMALL = {
    "de", "da", "do", "das", "dos", "e", "em", "para", "com", "a", "o", "of", "and", "the",
    "for", "in", "with", "to", "or", "ou",
}  # fmt: skip
_SPECIAL_CASE = {
    "IOS": "iOS", "DEVOPS": "DevOps", "MLOPS": "MLOps", "SAAS": "SaaS", "IOT": "IoT",
    "PCD": "PcD", "GO": "Go", "JAVASCRIPT": "JavaScript", "TYPESCRIPT": "TypeScript",
    "NODE.JS": "Node.js", "NODEJS": "Node.js", "REACTJS": "ReactJS",
    "FULLSTACK": "Fullstack", "BACKEND": "Backend", "FRONTEND": "Frontend",
}  # fmt: skip


def _cap(word: str) -> str:
    """Capitalize the first letter (skipping punctuation such as "(")."""
    for i, c in enumerate(word):
        if c.isalpha():
            return word[:i] + c.upper() + word[i + 1 :].lower()
    return word


def _smart_case(title: str) -> str:
    words = title.split(" ")
    out: list[str] = []
    for i, w in enumerate(words):
        bare = w.strip("()[],;:-/")
        if bare in _SPECIAL_CASE:
            out.append(w.replace(bare, _SPECIAL_CASE[bare]))
        elif i > 0 and bare.lower() in _SMALL:
            out.append(w.lower())
        elif bare in _KEEP_UPPER or (bare.isupper() and len(bare) <= 2 and bare.isalpha()):
            out.append(w)
        else:
            out.append("-".join(_cap(p) for p in w.split("-")))
    return " ".join(out)


def clean_text(text: str) -> str:
    """Drop emojis and decoration, collapse spaces."""
    t = _EMOJI.sub(" ", text)
    return " ".join(t.split()).strip(" -–—|•*·_")


def clean_title(title: str) -> str:
    """Readable title: no leading requisition code, no emojis, no ALL CAPS shouting."""
    t = clean_text(title)
    for _ in range(2):  # "12952884 - [REMOTO] ..." style chains
        new = _LEAD_CODE.sub("", t, count=1).strip(" -–—|•*·_")
        if new == t or not new:
            break
        t = new
    t = _TRAIL_CODE.sub("", t).strip(" -–—|•*·_") or t
    letters = [c for c in t if c.isalpha()]
    if len(letters) >= 8 and sum(c.isupper() for c in letters) / len(letters) > 0.8:
        t = _smart_case(t)
    return t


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
# Explicit work-model statements in the text, used only when the board gives no label.
_WP_LEAD = (
    r"(?:modelo|regime|formato|atuacao|modalidade|escala|local)"
    r"(?: de (?:trabalho|atuacao))?\s*:?\s*"
)
_HYBRID_STATED = _rx(
    _WP_LEAD + r"h[iy]brid|h[iy]brido \(\d|\bvaga h[iy]brida\b|\bhybrid (?:role|position|work)"
)
_ONSITE_STATED = _rx(
    _WP_LEAD + r"presencial|100% presencial|\bvaga (?:e |sera )?presencial|trabalho presencial|"
    r"\b(?:this is an? |fully )(?:on[\s-]?site|in[\s-]office) (?:role|position)"
)
_REMOTE_STATED = _rx(
    _WP_LEAD + r"(?:100% )?remot|100% remot|\bvaga (?:e |100% )?remota|trabalho remoto|"
    r"\bfully remote\b|\bremote[\s-]first\b|\bthis (?:is a |role is )(?:fully )?remote\b"
)


_PERK_BEFORE = _rx(r"(?:weeks?|days?|semanas?|dias?) (?:per|a|each|por|ao|no) (?:year|ano)")


def _stated(rx: re.Pattern[str], text: str) -> bool:
    """A work-model statement, not a perk ("four weeks per year of fully remote work")."""
    return any(
        not _PERK_BEFORE.search(text[max(0, m.start() - 40) : m.start()]) for m in rx.finditer(text)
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
    if result == Workplace.UNKNOWN and description:
        d = fold(description)
        if _stated(_HYBRID_STATED, d) or _stated(_HYBRID_IN_TEXT, d):
            return Workplace.HYBRID
        if _stated(_ONSITE_STATED, d):
            return Workplace.ONSITE
        if _stated(_REMOTE_STATED, d):
            return Workplace.REMOTE
        return result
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
    r"independent contractor|as an? (?:independent )?contractor|"
    r"contractor (?:role|position|basis|agreement|relationship)|"
    r"\b(?:b2b|freelance) (?:contract|basis|role|position)|contract[\s-]to[\s-]hire|"
    r"this (?:is|will be) an? (?:long[\s-]term |full[\s-]time |part[\s-]time )?contract\b|"
    r"\b\d+[\s-]*(?:months?|meses) (?:paid )?contract\b|\bcontract (?:role|position|basis)\b|"
    r"contrato de prestacao de servicos?|(?:regime|modelo|contratacao) (?:de |como |via )?cooperad"
)
_PJ_TEXT = _rx(
    r"(?:possuir|ter|tenha|com|necessario|necessidade de|abertura de|emitir nota com) "
    r"(?:um )?cnpj(?: ativo)?|\bcnpj (?:ativo|proprio)"
)
_FULLTIME_HINT = _rx(r"full[\s_-]?time|fulltime|permanent|tempo integral|\bintegral\b|employee")
_INTERN = _rx(r"estagio|internship|\bintern\b|vacancy_type_internship|aprendiz|trainee")


def classify_contract(
    hint: str, description: str = "", title: str = "", employer_br: bool = False
) -> Contract:
    """Contract from the source field first, then the title, then explicit text clauses.

    ``employer_br``: a Brazilian company's own ATS posting for a job in Brazil. There a
    "full-time" employment type means a CLT hire (PJ is always spelled out in Brazil).
    """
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
        clt, pj = bool(_CLT.search(d)), bool(_PJ.search(d) or _PJ_TEXT.search(d))
        if clt != pj:
            return Contract.CLT if clt else Contract.PJ
        if not clt and _CONTRACTOR_TEXT.search(d):
            return Contract.CONTRACTOR
    if employer_br and _FULLTIME_HINT.search(fold(hint)):
        return Contract.CLT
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
