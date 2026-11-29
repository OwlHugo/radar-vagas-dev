from datetime import date

from radar.models import Origin, RawJob
from radar.normalize import job_key, norm_company, norm_title, normalize

TODAY = date(2026, 11, 29)


def test_norm_company() -> None:
    assert norm_company("VERITAS CONSULTORIA LTDA") == "veritas consultoria"
    assert norm_company("Cadmus Tecnologia S.A.") == "cadmus"
    assert norm_company("Digital") == "digital"  # never empty


def test_norm_title_removes_gender_and_noise() -> None:
    assert (
        norm_title("Desenvolvedor(a) Back-end Sr - 100% Remoto") == "desenvolvedor back end senior"
    )
    assert norm_title("Pessoa Desenvolvedora Back-end Sênior") == "desenvolvedor back end senior"


def test_job_key_is_stable_across_sources() -> None:
    assert job_key("Acme LTDA", "Desenvolvedora Python Pleno") == job_key(
        "ACME", "Desenvolvedor(a) Python Pleno"
    )


def raw(**kw: object) -> RawJob:
    base: dict[str, object] = {
        "source": "test",
        "source_id": "1",
        "url": "https://example.test/1",
        "title": "Desenvolvedor Python Pleno",
        "company": "Acme",
    }
    base.update(kw)
    return RawJob(**base)


def test_drops_non_dev_and_non_brazil() -> None:
    assert normalize(raw(title="Vendedor Externo", brazil_eligible=True), TODAY) is None
    assert normalize(raw(location="Remote (US only)"), TODAY) is None
    assert normalize(raw(location="Remote - Brazil"), TODAY) is not None


def test_remote_job_has_no_city_and_onsite_keeps_it() -> None:
    remote = normalize(
        raw(brazil_eligible=True, workplace_hint="remote", city="Recife", state="PE"), TODAY
    )
    onsite = normalize(
        raw(brazil_eligible=True, workplace_hint="presencial", location="Recife, PE, BR"), TODAY
    )
    assert remote is not None and onsite is not None
    assert (remote.city, remote.state) == ("", "")
    assert (onsite.city, onsite.state, onsite.country) == ("Recife", "PE", "BR")


def test_salary_cleanup_and_unknowns() -> None:
    job = normalize(
        raw(brazil_eligible=True, salary_min=0, salary_max=0, salary_currency="BRL"), TODAY
    )
    assert job is not None
    assert job.salary_min is None and job.salary_currency is None
    swapped = normalize(
        raw(
            brazil_eligible=True,
            salary_min=9000,
            salary_max=7000,
            salary_currency="BRL",
            salary_period="month",
        ),
        TODAY,
    )
    assert swapped is not None
    assert (swapped.salary_min, swapped.salary_max) == (7000, 9000)
    assert job.contract.value == "unknown"  # no hint, no text: do not guess
    assert job.origin == Origin.UNKNOWN


def test_published_model_has_no_description() -> None:
    job = normalize(raw(brazil_eligible=True, description="texto longo da vaga " * 50), TODAY)
    assert job is not None
    dumped = job.model_dump_json()
    assert "texto longo" not in dumped
    assert "description" not in dumped
