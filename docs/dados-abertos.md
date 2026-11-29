# Base aberta: o que dá para baixar e com que licença

Em `data/export/` (e no link "Base aberta para baixar" da página), refeitos a cada coleta:

| arquivo | o que tem |
|---|---|
| `jobs.csv`, `jobs.parquet` | as vagas da última coleta, uma por linha: id, título, empresa, link, fontes, datas, local, modelo, contrato, nível, área, tecnologias, inglês, empresa BR/fora, salário informado e como foi classificada |
| `weekly.csv`, `weekly.parquet` | as contagens de cada semana (`data/history/`), em formato longo: semana, dimensão (tech, area, level, workplace, contract, origin, english, salary_band, currency, source, total), valor e contagem |
| `manifest.json` | data de geração, linhas e tamanho de cada arquivo |

Nunca entra o texto do anúncio: só os campos do modelo (`radar/models.py`) e o link para o
anúncio original. No CSV, listas (fontes, tecnologias) vêm separadas por `; `; no Parquet,
são listas de verdade.

## Licença

- **Os dados de cada vaga continuam das fontes.** Título, empresa, local e link vêm dos sites
  e APIs listados em `docs/sources.md`, cada um com seus termos. O radar não reivindica
  direito sobre eles; para uso além de consulta e pesquisa, confira os termos da fonte
  (a coluna `sources` diz de onde veio cada vaga).
- **O que o radar produz** — a classificação (modelo, contrato, nível, área, tecnologias,
  inglês, BR/fora), as contagens semanais e os agregados — é publicado sob
  [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/deed.pt-br): pode usar, inclusive
  comercialmente, citando "Radar de vagas dev".
- O código continua sob a licença MIT do repositório (`LICENSE`).

## Limitações

- A classificação é por regras (a coleta semanal no GitHub não usa IA); "unknown" quer dizer
  "as regras não tinham certeza" e deve ser contado, não descartado. O acerto por campo está
  em `eval/report.md`.
- Uma vaga some do arquivo quando sai da fonte; o histórico de contagens fica em `weekly.*`.
- Salário só aparece quando a vaga informa (uma parte pequena); diga sempre o tamanho da
  amostra.
