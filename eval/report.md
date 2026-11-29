# Acerto da classificação

Gerado em 2026-11-29T18:49:00+00:00 por `uv run radar eval`.

Gabarito: 200 vagas reais em `eval/gold.jsonl`, estratificadas por fonte e rotuladas por um agente de IA lendo vaga a vaga (não por uma pessoa). Encontradas na última coleta: 159; medidas (vaga de dev aberta no Brasil segundo o gabarito): 152.

Todas as colunas medem as mesmas vagas: as que têm resposta da IA no cache (`data/ai-eval-cache.json`), 79 vagas. Regras + IA usa o limite padrão: a IA só preenche área, empresa BR/fora quando as regras deixaram "desconhecido".

Acerto = respostas certas ÷ todas as vagas medidas (um "desconhecido" conta como erro; no inglês, como "não pedido"). Cobertura = vagas com resposta diferente de "desconhecido".

| campo | regras: acerto | regras: cobertura | regras + IA: acerto | regras + IA: cobertura | só IA: acerto | só IA: cobertura |
|---|---|---|---|---|---|---|
| contrato | 98% | 56% | 98% | 56% | 57% | 89% |
| nível | 85% | 73% | 85% | 73% | 66% | 80% |
| área | 72% | 71% | 68% | 95% | 62% | 95% |
| modelo de trabalho | 96% | 89% | 96% | 89% | 86% | 99% |
| inglês pedido | 86% | 47% | 86% | 47% | 66% | 15% |
| empresa BR/fora | 86% | 96% | 87% | 99% | 63% | 82% |

Regras sobre todas as 152 vagas medidas (inclui as sem resposta da IA): contrato 92%, nível 86%, área 72%, modelo de trabalho 95%, inglês pedido 82%, empresa BR/fora 70%.

| campo | regras | regras + IA | só IA |
|---|---|---|---|
| tecnologias exigidas (F1) | 87% | 87% | 68% |

Tecnologias (regras): precisão 82%, cobertura 94%, lista exata em 53% das vagas.
Tecnologias (regras + IA): precisão 82%, cobertura 94%, lista exata em 53% das vagas.

Parcela respondida como "desconhecido" pelas regras: contrato 44%, nível 27%, área 29%, modelo de trabalho 11%, empresa BR/fora 4%.

IA: partial (cache:qwen2.5:7b; 0 classificadas agora, 83 do cache, 76 sem resposta); github-models:openai/gpt-4.1-mini: not an API answer: text/plain 'OK\r\n'.

Na coleta semanal do GitHub a IA não roda: o GitHub Models respondeu HTTP 200 com texto "OK" em vez de JSON, então lá a classificação é só por regras. Os números de IA acima vêm do cache de respostas do qwen2.5:7b (Ollama local), sem chamar modelo.

## Como ler

- Inglês: "sim" contra "não pedido"; um "desconhecido" conta como "não pedido".
- Tecnologias: só as exigidas (título e requisitos); diferenciais e a stack da empresa ficam de fora. F1 junta precisão (não inventar) e cobertura (não esquecer).
- Contrato: o gabarito só marca CLT/PJ/contractor quando a vaga diz; "CLT ou PJ" é desconhecido.

## Erros mais comuns das regras

- contrato: gabarito unknown → regra clt (5×); gabarito clt → regra unknown (3×); gabarito clt → regra contractor (2×); gabarito unknown → regra contractor (1×)
- nível: gabarito senior → regra unknown (11×); gabarito mid → regra unknown (5×); gabarito senior → regra lead (3×); gabarito junior → regra unknown (2×)
- área: gabarito backend → regra unknown (17×); gabarito fullstack → regra unknown (9×); gabarito fullstack → regra frontend (3×); gabarito fullstack → regra backend (2×)
- modelo de trabalho: gabarito hybrid → regra onsite (3×); gabarito onsite → regra remote (2×); gabarito remote → regra hybrid (1×); gabarito remote → regra unknown (1×)
- empresa BR/fora: gabarito br → regra unknown (23×); gabarito foreign → regra unknown (14×); gabarito br → regra foreign (4×); gabarito foreign → regra br (4×)
