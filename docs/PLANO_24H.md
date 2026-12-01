# Plano de 24 h (01/12/2026 ~19:40 UTC → 02/12/2026 ~19:40 UTC) — pedido do dono: "resolva todos os defeitos do projeto"

Ordem = peso no resultado. Cada item: feito / em curso / pendente, com o número que comprova.

| # | Defeito (com número) | Ação | Situação |
|---|---|---|---|
| 1 | Custo: toda ordem a mercado = 0,05% + 0,05% (taxa TradFi da BingX, usuário comum; ordem limitada = 0,02%). Taxas = 28% da perda da mesa (US$ 0,29 de −US$ 1,01). Antes do custo várias regras ficam ~0 ou positivas (ORB NY +0,09%) | H110: medir as famílias com custo real e entrada por ordem limitada; se passar, motor com ordem limitada (post-only) | em curso |
| 2 | Prazo curto: 5–15 min o movimento ≈ custo | H110 inclui 1 h e 4 h (2 anos de dados) | em curso |
| 3 | Regras trocadas ~8× no dia: nenhuma versão juntou amostra | Depois da H110, congelar UMA versão por ≥ 2 semanas e só julgar no fim | pendente |
| 4 | SEM_REGRAS ligado: entra em qualquer evento do Velez (ordem do dono) | Manter até a H110 dar uma regra medida; então propor ao dono trocar | pendente |
| 5 | Stop de segurança da corretora mais largo que o plano (IMX: −0,77% com stop planejado de −0,50%) | Investigar no motor por que o stop da corretora não é o do plano | pendente |
| 6 | Máquina dormiu 429 min (hospedeiro do VirtualBox) | baleias-acordado (feito); hospedeiro depende do dono | parcial |
| 7 | Cobertura baixa no que decide: laço da mesa 29%, motor 30% | Testes do laço com corretora falsa | pendente |
| 8 | Placar do Juiz zera a cada "ligar" | Placar desde o início do experimento, não do "ligar" | pendente |
