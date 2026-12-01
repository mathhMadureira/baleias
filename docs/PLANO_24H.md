# Plano de 24 h (01/12/2026 ~19:40 UTC → 02/12/2026 ~19:40 UTC) — pedido do dono: "resolva todos os defeitos do projeto"

Ordem = peso no resultado. Cada item: feito / em curso / pendente, com o número que comprova.

| # | Defeito (com número) | Ação | Situação |
|---|---|---|---|
| 1 | Custo: toda ordem a mercado = 0,05% + 0,05% (taxa TradFi da BingX, usuário comum; ordem limitada = 0,02%). Taxas = 28% da perda da mesa (US$ 0,29 de −US$ 1,01). Antes do custo várias regras ficam ~0 ou positivas (ORB NY +0,09%) | H110 medida: ordem limitada melhora TODAS as regras em 0,03–0,05%/op.; nenhuma regra tem vantagem significativa. Motor entra por ordem limitada post-only (20 s, resto a mercado), com testes da corretora e do motor | **feito** (01/12 ~20:10 UTC) |
| 2 | Prazo curto: 5–15 min o movimento ≈ custo | H110: EMA 1 h −0,015%, EMA 4 h −0,104%, Donchian 4 h +0,066% (t 0,25) com ordem limitada — nenhuma significativa | **feito** |
| 3 | Regras trocadas ~8× no dia: nenhuma versão juntou amostra | Depois da H110, congelar UMA versão por ≥ 2 semanas e só julgar no fim | pendente |
| 4 | SEM_REGRAS ligado: entra em qualquer evento do Velez (ordem do dono) | Manter até a H110 dar uma regra medida; então propor ao dono trocar | pendente |
| 5 | Stop de segurança da corretora mais largo que o plano (IMX: −0,77% com stop planejado de −0,50%) | Causa: IMX a 0,0904 com degrau de 0,0001 (= 0,11% por degrau); stop 0,5% arredondado + 1 degrau de escorregão = 0,77%. Não é defeito do motor; no ouro o degrau é 0,0003% | **explicado** |
| 6 | Máquina dormiu 429 min (hospedeiro do VirtualBox) | baleias-acordado (feito); hospedeiro depende do dono | parcial |
| 7 | Cobertura baixa no que decide: laço da mesa 29%, motor 30% | Teste do laço inteiro (3 voltas, corretora/checagem/arquivos falsos): mesa.py 29% → 72% | **feito** |
| 8 | Placar do Juiz zera a cada "ligar" | Placar pela hora da SAÍDA desde início fixo + placar do dia; curva parte do saldo real | **feito** |

- Ordem limitada post-only conferida na conta demo (01/12 ~21:30 UTC): aceita, ficou PENDING, cancelamento OK. A 1ª entrada real com ela vem quando a compra das 19:33 fechar.

- Auditoria completa (REA + pyflakes + integridade + segredos + serviços): `docs/AUDITORIA_2026-12-01.md`. Teste da volta do motor (ordem da mesa → posição com stop → executada) acrescentado.
