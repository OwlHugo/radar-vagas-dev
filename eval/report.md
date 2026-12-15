# Acerto da classificação

Gerado em 2026-12-15T06:18:58+00:00 por `uv run radar eval`.

Gabarito: 200 vagas reais em `eval/gold.jsonl`, estratificadas por fonte e rotuladas por um agente de IA lendo vaga a vaga (não por uma pessoa). Encontradas na última coleta: 118; medidas (vaga de dev aberta no Brasil segundo o gabarito): 112.

Todas as colunas medem as mesmas vagas: as que têm resposta da IA no cache (`data/ai-eval-cache.json`), 34 vagas. Regras + IA usa o limite padrão: a IA só preenche área, empresa BR/fora quando as regras deixaram "desconhecido".

Acerto = respostas certas ÷ todas as vagas medidas (um "desconhecido" conta como erro; no inglês, como "não pedido"). Cobertura = vagas com resposta diferente de "desconhecido".

| campo | regras: acerto | regras: cobertura | regras + IA: acerto | regras + IA: cobertura | só IA: acerto | só IA: cobertura |
|---|---|---|---|---|---|---|
| contrato | 100% | 62% | 100% | 62% | 50% | 94% |
| nível | 82% | 65% | 82% | 65% | 62% | 82% |
| área | 79% | 74% | 76% | 94% | 71% | 94% |
| modelo de trabalho | 94% | 88% | 94% | 88% | 85% | 97% |
| inglês pedido | 100% | 44% | 100% | 44% | 53% | 15% |
| empresa BR/fora | 82% | 100% | 82% | 100% | 71% | 79% |

Regras sobre todas as 112 vagas medidas (inclui as sem resposta da IA): contrato 94%, nível 87%, área 75%, modelo de trabalho 92%, inglês pedido 69%, empresa BR/fora 79%.

| campo | regras | regras + IA | só IA |
|---|---|---|---|
| tecnologias exigidas (F1) | 81% | 81% | 50% |

Tecnologias (regras): precisão 74%, cobertura 90%, lista exata em 47% das vagas.
Tecnologias (regras + IA): precisão 74%, cobertura 90%, lista exata em 47% das vagas.

Parcela respondida como "desconhecido" pelas regras: contrato 38%, nível 35%, área 26%, modelo de trabalho 12%, empresa BR/fora 0%.

IA: partial (cache:qwen2.5:7b; 0 classificadas agora, 38 do cache, 42 sem resposta); github-models:openai/gpt-4.1-mini: not an API answer: text/plain 'OK\r\n'.

Na coleta semanal do GitHub a IA não roda: o GitHub Models respondeu HTTP 200 com texto "OK" em vez de JSON, então lá a classificação é só por regras. Os números de IA acima vêm do cache de respostas do qwen2.5:7b (Ollama local), sem chamar modelo.

## Como ler

- Inglês: "sim" contra "não pedido"; um "desconhecido" conta como "não pedido".
- Tecnologias: só as exigidas (título e requisitos); diferenciais e a stack da empresa ficam de fora. F1 junta precisão (não inventar) e cobertura (não esquecer).
- Contrato: o gabarito só marca CLT/PJ/contractor quando a vaga diz; "CLT ou PJ" é desconhecido.

## Erros mais comuns das regras

- contrato: gabarito unknown → regra clt (4×); gabarito unknown → regra pj (1×); gabarito pj → regra unknown (1×); gabarito pj → regra clt (1×)
- nível: gabarito senior → regra unknown (8×); gabarito mid → regra unknown (3×); gabarito senior → regra lead (2×); gabarito unknown → regra senior (1×)
- área: gabarito backend → regra unknown (9×); gabarito fullstack → regra unknown (8×); gabarito fullstack → regra frontend (2×); gabarito devops → regra ai-ml (1×)
- modelo de trabalho: gabarito unknown → regra onsite (3×); gabarito hybrid → regra onsite (2×); gabarito hybrid → regra remote (1×); gabarito onsite → regra hybrid (1×)
- empresa BR/fora: gabarito foreign → regra br (11×); gabarito br → regra unknown (7×); gabarito foreign → regra unknown (4×); gabarito br → regra foreign (2×)
