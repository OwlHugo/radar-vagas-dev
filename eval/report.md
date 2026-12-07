# Acerto da classificação

Gerado em 2026-12-07T22:37:52+00:00 por `uv run radar eval`.

Gabarito: 200 vagas reais em `eval/gold.jsonl`, estratificadas por fonte e rotuladas por um agente de IA lendo vaga a vaga (não por uma pessoa). Encontradas na última coleta: 143; medidas (vaga de dev aberta no Brasil segundo o gabarito): 135.

Todas as colunas medem as mesmas vagas: as que têm resposta da IA no cache (`data/ai-eval-cache.json`), 53 vagas. Regras + IA usa o limite padrão: a IA só preenche área, empresa BR/fora quando as regras deixaram "desconhecido".

Acerto = respostas certas ÷ todas as vagas medidas (um "desconhecido" conta como erro; no inglês, como "não pedido"). Cobertura = vagas com resposta diferente de "desconhecido".

| campo | regras: acerto | regras: cobertura | regras + IA: acerto | regras + IA: cobertura | só IA: acerto | só IA: cobertura |
|---|---|---|---|---|---|---|
| contrato | 98% | 58% | 98% | 58% | 57% | 89% |
| nível | 85% | 72% | 85% | 72% | 70% | 81% |
| área | 74% | 72% | 72% | 96% | 64% | 96% |
| modelo de trabalho | 94% | 91% | 94% | 91% | 85% | 98% |
| inglês pedido | 96% | 42% | 96% | 42% | 62% | 15% |
| empresa BR/fora | 83% | 100% | 83% | 100% | 64% | 79% |

Regras sobre todas as 135 vagas medidas (inclui as sem resposta da IA): contrato 94%, nível 87%, área 74%, modelo de trabalho 93%, inglês pedido 76%, empresa BR/fora 79%.

| campo | regras | regras + IA | só IA |
|---|---|---|---|
| tecnologias exigidas (F1) | 83% | 83% | 58% |

Tecnologias (regras): precisão 75%, cobertura 93%, lista exata em 55% das vagas.
Tecnologias (regras + IA): precisão 75%, cobertura 93%, lista exata em 55% das vagas.

Parcela respondida como "desconhecido" pelas regras: contrato 42%, nível 28%, área 28%, modelo de trabalho 9%, empresa BR/fora 0%.

IA: partial (cache:qwen2.5:7b; 0 classificadas agora, 57 do cache, 55 sem resposta); github-models:openai/gpt-4.1-mini: not an API answer: text/plain 'OK\r\n'.

Na coleta semanal do GitHub a IA não roda: o GitHub Models respondeu HTTP 200 com texto "OK" em vez de JSON, então lá a classificação é só por regras. Os números de IA acima vêm do cache de respostas do qwen2.5:7b (Ollama local), sem chamar modelo.

## Como ler

- Inglês: "sim" contra "não pedido"; um "desconhecido" conta como "não pedido".
- Tecnologias: só as exigidas (título e requisitos); diferenciais e a stack da empresa ficam de fora. F1 junta precisão (não inventar) e cobertura (não esquecer).
- Contrato: o gabarito só marca CLT/PJ/contractor quando a vaga diz; "CLT ou PJ" é desconhecido.

## Erros mais comuns das regras

- contrato: gabarito unknown → regra clt (3×); gabarito unknown → regra pj (2×); gabarito pj → regra contractor (1×); gabarito pj → regra unknown (1×)
- nível: gabarito senior → regra unknown (9×); gabarito senior → regra lead (3×); gabarito mid → regra unknown (3×); gabarito junior → regra unknown (2×)
- área: gabarito backend → regra unknown (12×); gabarito fullstack → regra unknown (9×); gabarito fullstack → regra frontend (2×); gabarito fullstack → regra backend (2×)
- modelo de trabalho: gabarito unknown → regra onsite (3×); gabarito hybrid → regra onsite (2×); gabarito hybrid → regra remote (1×); gabarito remote → regra onsite (1×)
- empresa BR/fora: gabarito foreign → regra br (12×); gabarito br → regra unknown (9×); gabarito foreign → regra unknown (4×); gabarito br → regra foreign (3×)
