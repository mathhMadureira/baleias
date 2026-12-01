# Estratégias de day trade — catálogo da equipe (01/12/2026)

Pedido do dono: estudar as estratégias de day trade da internet e passar aos bots. Cada linha diz a fonte, se já foi medida aqui (custo 0,12%, t por dia, metades) e o que a mesa faz com ela. Fonte dos dados: `equipe/estrategias.json` (o painel lê o mesmo arquivo).

| Estratégia | Fonte | Teste | Resultado | Situação |
|---|---|---|---|---|
| Oliver Velez: recuo à MMA20, elefante, 180, BT/TT, 3–5 barras | livro_velez.md; Pristine | H90, H91, H98, H104 | perde (ouro: −0,15%/op.) | é a regra principal da mesa (com barreiras) |
| Suporte/resistência, pavio, força e livro (checagem) | price action clássico | H100, H101 (em coleta) | barreiras evitam perda | em uso como barreiras |
| Cruzamento de médias exponenciais | clássico | H105 | perde (melhor −0,08%/op.) | não usar |
| Rompimento de N velas | clássico (Donchian) | H105 | perde | não usar |
| Reversão à média RSI2/RSI3 (Connors) | Connors & Alvarez | H105, H106 ao vivo | perde (−0,10%/op.) | experimento ligado por ordem do dono |
| Bollinger: volta para dentro da banda | Bollinger | H105 | perde | não usar |
| Scalper de 5 min (recuo e rompimento) | diversos | H103 | perde (−0,12%/op.) | recusado pelo dono |
| Rompimento da 1ª vela (ORB 5 min) | Zarattini & Aziz 2023–24 (SSRN 4416622, 4729284) | H108 | NY: bruto +0,09%, líquido −0,03% | o mais perto; vigiar |
| Momento intradiário (início prevê o fim) | Gao, Han, Li & Zhou, JFE 2018; Baltussen 2021 | H109 | perde (−0,13%/op.) | não usar |
| Noite × dia (horário) | J. Econ. Finance 2018 | H107 | perde | não usar |
| Modelo de árvore (LightGBM) próprio do ouro | ML | H102 | não ganha da moeda ao ar | não usar |
| Cérebro v4 (LightGBM em cripto) | ML | H99 | 53,7% ao vivo em cripto | voto informativo (não vota no ouro) |
| Fluxo de ordens (delta, absorção, livro) | order-flow-mcp | H96 | informativo | voto informativo |
| VWAP (volta ao preço médio do dia) | institucional | — | não testado | candidato: precisa de volume confiável do ouro |
| Pontos de pivô (S1/R1) | clássico | — | não testado | candidato |
| MACD | clássico; bot de ouro 231★ | — | o bot público mira lucro < custo | não usar como está |
| Gap de abertura (gap fade) | ações | — | não se aplica (ouro negocia ~23 h) | — |
| Notícias / dados dos EUA | diversos | — | não testável sem calendário confiável | — |
| Memecoins: compra na queda após 8 filtros (savipww) | post X | — | não se aplica ao ouro | referência para o Memes |
| Camada de decisão + portões (AI Pirate) | post X | — | organização, não estratégia | portão de fechamento em uso |

Resumo: 13 famílias medidas no ouro e no cripto; nenhuma regra de entrada paga o custo de 0,12% por operação com teste fora da amostra. A mais perto é o ORB da abertura de Nova York (bruto +0,09%). Estudos sobre day traders (um grande estudo em Taiwan, citado na revisão da TradingView; um estudo de day traders dos EUA) acham a maioria perdendo dinheiro.
