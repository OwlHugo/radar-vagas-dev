# Acerto da classificação

Gerado em 2026-11-29T18:24:40+00:00 por `uv run radar eval`.

Gabarito: 200 vagas reais em `eval/gold.jsonl`, estratificadas por fonte e rotuladas por um agente de IA lendo vaga a vaga (não por uma pessoa). Encontradas na última coleta: 200; medidas (vaga de dev aberta no Brasil segundo o gabarito): 190.

Todas as colunas medem as mesmas vagas: as que têm resposta da IA no cache (`data/ai-eval-cache.json`), 125 vagas. Regras + IA usa o limite padrão: a IA só preenche área, empresa BR/fora quando as regras deixaram "desconhecido".

Acerto = respostas certas ÷ todas as vagas medidas (um "desconhecido" conta como erro; no inglês, como "não pedido"). Cobertura = vagas com resposta diferente de "desconhecido".

| campo | regras: acerto | regras: cobertura | regras + IA: acerto | regras + IA: cobertura | só IA: acerto | só IA: cobertura |
|---|---|---|---|---|---|---|
| contrato | 98% | 52% | 98% | 52% | 58% | 86% |
| nível | 89% | 77% | 89% | 77% | 68% | 81% |
| área | 71% | 74% | 71% | 97% | 66% | 94% |
| modelo de trabalho | 95% | 93% | 95% | 93% | 86% | 99% |
| inglês pedido | 88% | 41% | 88% | 41% | 68% | 14% |
| empresa BR/fora | 85% | 98% | 86% | 99% | 58% | 77% |

Regras sobre todas as 190 vagas medidas (inclui as sem resposta da IA): contrato 94%, nível 88%, área 72%, modelo de trabalho 96%, inglês pedido 82%, empresa BR/fora 75%.

| campo | regras | regras + IA | só IA |
|---|---|---|---|
| tecnologias exigidas (F1) | 87% | 87% | 72% |

Tecnologias (regras): precisão 82%, cobertura 92%, lista exata em 51% das vagas.
Tecnologias (regras + IA): precisão 82%, cobertura 92%, lista exata em 51% das vagas.

Parcela respondida como "desconhecido" pelas regras: contrato 48%, nível 23%, área 26%, modelo de trabalho 7%, empresa BR/fora 2%.

IA: ok (cache:qwen2.5:7b; 0 classificadas agora, 132 do cache, 0 sem resposta); no AI provider configured: rules only.

Na coleta semanal do GitHub a IA não roda: o GitHub Models respondeu HTTP 200 com texto "OK" em vez de JSON, então lá a classificação é só por regras. Os números de IA acima vêm do cache de respostas do qwen2.5:7b (Ollama local), sem chamar modelo.

## Como ler

- Inglês: "sim" contra "não pedido"; um "desconhecido" conta como "não pedido".
- Tecnologias: só as exigidas (título e requisitos); diferenciais e a stack da empresa ficam de fora. F1 junta precisão (não inventar) e cobertura (não esquecer).
- Contrato: o gabarito só marca CLT/PJ/contractor quando a vaga diz; "CLT ou PJ" é desconhecido.

## Erros mais comuns das regras

- contrato: gabarito unknown → regra clt (6×); gabarito clt → regra contractor (2×); gabarito unknown → regra contractor (1×); gabarito pj → regra unknown (1×)
- nível: gabarito senior → regra unknown (11×); gabarito mid → regra unknown (5×); gabarito senior → regra lead (4×); gabarito junior → regra unknown (2×)
- área: gabarito backend → regra unknown (18×); gabarito fullstack → regra unknown (12×); gabarito fullstack → regra frontend (4×); gabarito fullstack → regra backend (3×)
- modelo de trabalho: gabarito unknown → regra onsite (4×); gabarito hybrid → regra onsite (3×); gabarito remote → regra unknown (1×)
- empresa BR/fora: gabarito br → regra unknown (16×); gabarito foreign → regra br (14×); gabarito foreign → regra unknown (13×); gabarito br → regra foreign (4×)
