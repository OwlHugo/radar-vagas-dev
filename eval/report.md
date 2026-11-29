# Acerto da classificação

Gerado em 2026-11-29T18:05:44+00:00 por `uv run radar eval`.

Gabarito: 200 vagas reais em `eval/gold.jsonl`, estratificadas por fonte e rotuladas por um agente de IA lendo vaga a vaga (não por uma pessoa). Encontradas na última coleta: 200; medidas (vaga de dev aberta no Brasil segundo o gabarito): 190.

| campo | regras | regras + IA | só a resposta da IA |
|---|---|---|---|
| contrato | 96% | 71% | 68% |
| nível | 88% | 81% | 70% |
| área | 72% | 71% | 68% |
| modelo de trabalho | 96% | 92% | 90% |
| inglês pedido | 82% | 82% | 64% |
| empresa BR/fora | 75% | 84% | 58% |
| tecnologias exigidas (F1) | 85% | 69% | 69% |

Tecnologias (regras): precisão 80%, cobertura 90%, lista exata em 53% das vagas.
Tecnologias (regras + IA): precisão 80%, cobertura 61%, lista exata em 30% das vagas.

Parcela respondida como "desconhecido" pelas regras: contrato 58%, nível 20%, área 24%, modelo de trabalho 7%, empresa BR/fora 15%.

IA: ok (cache:qwen2.5:7b; 0 classificadas agora, 192 do cache, 0 sem resposta); no AI provider configured: rules only.

## Como ler

- Inglês: "sim" contra "não pedido"; um "desconhecido" conta como "não pedido".
- Tecnologias: só as exigidas (título e requisitos); diferenciais e a stack da empresa ficam de fora. F1 junta precisão (não inventar) e cobertura (não esquecer).
- Contrato: o gabarito só marca CLT/PJ/contractor quando a vaga diz; "CLT ou PJ" é desconhecido.

## Erros mais comuns das regras

- contrato: gabarito unknown → regra clt (3×); gabarito clt → regra contractor (2×); gabarito unknown → regra contractor (1×); gabarito pj → regra unknown (1×)
- nível: gabarito senior → regra unknown (11×); gabarito senior → regra lead (4×); gabarito mid → regra unknown (4×); gabarito junior → regra unknown (2×)
- área: gabarito backend → regra unknown (18×); gabarito fullstack → regra unknown (12×); gabarito fullstack → regra frontend (4×); gabarito fullstack → regra backend (3×)
- modelo de trabalho: gabarito unknown → regra onsite (4×); gabarito hybrid → regra onsite (3×); gabarito remote → regra unknown (1×)
- empresa BR/fora: gabarito br → regra unknown (16×); gabarito foreign → regra br (14×); gabarito foreign → regra unknown (13×); gabarito br → regra foreign (4×)
