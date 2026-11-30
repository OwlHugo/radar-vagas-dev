# Acerto da classificação

Gerado em 2026-11-30T22:05:04+00:00 por `uv run radar eval`.

Gabarito: 200 vagas reais em `eval/gold.jsonl`, estratificadas por fonte e rotuladas por um agente de IA lendo vaga a vaga (não por uma pessoa). Encontradas na última coleta: 186; medidas (vaga de dev aberta no Brasil segundo o gabarito): 176.

Todas as colunas medem as mesmas vagas: as que têm resposta da IA no cache (`data/ai-eval-cache.json`), 77 vagas. Regras + IA usa o limite padrão: a IA só preenche área, empresa BR/fora quando as regras deixaram "desconhecido".

Acerto = respostas certas ÷ todas as vagas medidas (um "desconhecido" conta como erro; no inglês, como "não pedido"). Cobertura = vagas com resposta diferente de "desconhecido".

| campo | regras: acerto | regras: cobertura | regras + IA: acerto | regras + IA: cobertura | só IA: acerto | só IA: cobertura |
|---|---|---|---|---|---|---|
| contrato | 96% | 55% | 96% | 55% | 57% | 86% |
| nível | 86% | 74% | 86% | 74% | 73% | 82% |
| área | 73% | 69% | 70% | 96% | 62% | 96% |
| modelo de trabalho | 96% | 92% | 96% | 92% | 88% | 99% |
| inglês pedido | 90% | 44% | 90% | 44% | 66% | 16% |
| empresa BR/fora | 86% | 97% | 86% | 99% | 64% | 80% |

Regras sobre todas as 176 vagas medidas (inclui as sem resposta da IA): contrato 93%, nível 88%, área 72%, modelo de trabalho 96%, inglês pedido 80%, empresa BR/fora 75%.

| campo | regras | regras + IA | só IA |
|---|---|---|---|
| tecnologias exigidas (F1) | 87% | 87% | 68% |

Tecnologias (regras): precisão 81%, cobertura 94%, lista exata em 55% das vagas.
Tecnologias (regras + IA): precisão 81%, cobertura 94%, lista exata em 55% das vagas.

Parcela respondida como "desconhecido" pelas regras: contrato 46%, nível 26%, área 31%, modelo de trabalho 8%, empresa BR/fora 3%.

IA: partial (cache:qwen2.5:7b; 0 classificadas agora, 81 do cache, 92 sem resposta); github-models:openai/gpt-4.1-mini: not an API answer: text/plain 'OK\r\n'.

Na coleta semanal do GitHub a IA não roda: o GitHub Models respondeu HTTP 200 com texto "OK" em vez de JSON, então lá a classificação é só por regras. Os números de IA acima vêm do cache de respostas do qwen2.5:7b (Ollama local), sem chamar modelo.

## Como ler

- Inglês: "sim" contra "não pedido"; um "desconhecido" conta como "não pedido".
- Tecnologias: só as exigidas (título e requisitos); diferenciais e a stack da empresa ficam de fora. F1 junta precisão (não inventar) e cobertura (não esquecer).
- Contrato: o gabarito só marca CLT/PJ/contractor quando a vaga diz; "CLT ou PJ" é desconhecido.

## Erros mais comuns das regras

- contrato: gabarito unknown → regra clt (6×); gabarito clt → regra contractor (2×); gabarito clt → regra unknown (1×); gabarito contractor → regra pj (1×)
- nível: gabarito senior → regra unknown (11×); gabarito senior → regra lead (4×); gabarito mid → regra unknown (4×); gabarito junior → regra unknown (2×)
- área: gabarito backend → regra unknown (17×); gabarito fullstack → regra unknown (11×); gabarito fullstack → regra frontend (4×); gabarito fullstack → regra backend (3×)
- modelo de trabalho: gabarito unknown → regra onsite (4×); gabarito hybrid → regra onsite (2×); gabarito remote → regra unknown (1×)
- empresa BR/fora: gabarito br → regra unknown (16×); gabarito foreign → regra br (14×); gabarito foreign → regra unknown (11×); gabarito br → regra foreign (3×)
