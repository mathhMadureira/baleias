# Pesquisa: agentes de day trade (GitHub, Hugging Face, X) — 01/12/2026

Como foi feito: REA (`capture_browser_scenario`, árvore de acessibilidade) no Hugging Face; API pública de busca do GitHub (as páginas de tópicos pedem login no navegador do REA); X pede login (não lido).

| Projeto | O que é | Estrelas/curtidas | Resultado verificável? |
|---|---|---|---|
| TauricResearch/TradingAgents (Apache-2.0) | agentes LLM: analistas, debate compra×venda, debate de risco, gestor decide | 124.281 ★ | não (artigo de pesquisa; sem operação auditável no ouro) |
| andyluu98/midas-agent (Apache-2.0) | 8 agentes para XAUUSD M15: previsão Kronos + debate + gestor | 16 ★ | não; o próprio autor pede 2 semanas no papel |
| 3aLaee/xauusd-trading-bot (MIT) | MACD + ação do preço, stop 15 pips, alvo 10 pips | 231 ★ | perde por construção: alvo ≈ 0,03% < custo de 0,12% |
| El-Bach/claude-trader (MIT) | 14 agentes Claude em MT5 (EURUSD, XAUUSD…) | 32 ★ | não |
| HF: JonusNattapong/AI-XAUUSD-Trading e outros | modelos de RL/ensemble para ouro | 59 curtidas | não (sem teste fora da amostra publicado) |

Medido aqui no ouro (todas com custo 0,12%, ver PROTOCOLO_LAB.md):
| Teste | O que | Média por operação | t por dia | Passa |
|---|---|---|---|---|
| H102 | modelo LightGBM próprio, com ajuste fino | −0,134% | −8,32 | não |
| H103 | scalper 5 min (2 variantes) | −0,116% / −0,127% | −17 / −16 | não |
| H104 | recuo do Velez sem barreiras, 15 min | −0,152% | −2,13 | não |

Conclusão: a mesa não está "travada por bug" — a regra atual barra entradas que, testadas, perdem. Nenhum projeto público traz evidência que mude isso.
