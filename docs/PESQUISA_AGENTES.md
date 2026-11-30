# Pesquisa: agentes de trading e como construir agentes (30/11/2026)

Pedido do dono: "vasculhar a internet atrás de projetos de agentes de trading que possam melhorar você e os agentes; pesquisar como se constrói um agente e como funciona" (com o post dos "20 repositórios do GitHub").

## 1. Os repositórios do post (conferidos no GitHub em 30/11)
| projeto | ★ | licença | o que é de verdade | o que serve para a mesa |
|---|---|---|---|---|
| TauricResearch/TradingAgents | 124 mil | Apache-2.0 | Artigo (arXiv 2412.20138): 4 analistas (fundamentos, sentimento, notícias, técnica) → debate touro × urso com mediador → trader → time de risco (agressivo/neutro/conservador) → gestor do fundo aprova. Agentes trocam **documentos estruturados**, não conversa solta. O README atual é um assistente de pesquisa que "não manda ordem". | Fluxo e papéis; documento estruturado entre agentes; gestor final de risco (→ Wealth Operator). Resultado do artigo: só 3 meses, 3 ações, sem custo real — fraco como evidência. |
| virattt/ai-hedge-fund | 65 mil | MIT | Time de "agentes investidores"; backtest com curva contra referência; **paper trading com aprovação antes de cada ordem, livro-razão com hash encadeado e botão de parada**. "Educacional, não opera de verdade." | Aprovação ordem a ordem, livro-razão, parada (→ Wealth Operator). |
| microsoft/qlib + RD-Agent | 51 mil | MIT | Plataforma quant; RD-Agent faz o laço **propor hipótese → escrever código → rodar → feedback**; afirma ~2× o retorno anual de bibliotecas de fatores com 70% menos fatores, por < US$ 10. | É o nosso laboratório (pré-registro → código → medida) automatizado. Só Linux + Docker. |
| shiyu-coder/Kronos | 48 mil | MIT | Modelo de base para velas (OHLCV), treinado em 45+ corretoras; mini 4,1M, small 24,7M, base 102M parâmetros; roda em CPU. | Testado na H92 (abaixo). |
| freqtrade/freqtrade | 57 mil | GPL-3.0 | Robô cripto: backtest, **análise de viés de olhar o futuro**, **proteções** (StoplossGuard, MaxDrawdown, CooldownPeriod, LowProfitPairs), hyperopt, FreqAI, modo simulado. | Proteções ligadas (H93); checar viés de futuro nos nossos testes. |
| goldmansachs/gs-quant | 14,5 mil | Apache-2.0 | Kit quant do Goldman (precificação, risco); boa parte pede conta Marquee. | Pouco para nós. |
| janestreet/agent_skills | 12,5 mil | MIT | **Não é de trading**: tem só um "tutor socrático". | Nada. O post exagera. |
| Extras achados | | | HKUDS/Vibe-Trading (39 mil, agente pessoal de trading, validação walk-forward), OpenByteInc/QuantDinger (14 mil). | Walk-forward + reserva fora da amostra = nosso critério de metades + confirmação. |

## 2. O que os resultados públicos dizem (para não se iludir)
- **Alpha Arena (nof1, out–nov/2025, US$ 10 mil reais por modelo em perpétuos da Hyperliquid, 17 dias):** 4 de 6 modelos perderam; Qwen 3 Max +22%; outros entre −30% e −63%. Sem referência de comprar e segurar nem teste de significância.
- **FINSABER (arXiv 2505.07078, KDD 2026):** com 20 anos e 100+ ações, as vantagens dos agentes LLM "se deterioram significativamente"; conservadores demais em alta e sem controle de risco na queda.
- **Leitura:** LLM decidindo trade sozinho não tem vantagem comprovada. O valor está em **disciplina, dados, teste e risco** — o que medimos.

## 3. Como se constrói um agente (Anthropic, guias de engenharia)
- **Fluxo × agente:** fluxo = caminho fixo no código; agente = o modelo decide os passos e as ferramentas num laço com retorno do ambiente. "Comece pelo mais simples e só aumente quando precisar."
- **Padrões:** encadeamento com portões; roteamento; paralelização (seções ou votos); orquestrador-trabalhadores; avaliador-otimizador; agente autônomo (custo maior, erros se acumulam → teste em ambiente isolado e grades de proteção).
- **Multiagente:** bom para pesquisa larga e paralela; ruim quando todos precisam do mesmo contexto. Custa ~15× os tokens de um chat (agente único ~4×). Delegação boa = objetivo, formato de saída, ferramentas/fontes e limites claros; instrução curta gera trabalho duplicado.
- **Ferramentas (interface agente-computador):** poucas e consolidadas, nomes sem ambiguidade, caminhos absolutos, mensagens de erro acionáveis, respostas curtas por padrão; "gastamos mais tempo nas ferramentas do que no prompt".
- **Contexto:** recurso finito; notas estruturadas fora da janela (arquivos), busca na hora (caminhos, não despejo), resumo ao compactar.
- **Avaliação:** ~20 casos reais, juiz LLM com nota 0–1 e passa/não passa, mais teste humano; para agentes que mudam estado, julgue o estado final.
- **Falhas de sistemas multiagente (MAST, Berkeley, 1.600+ rastros):** 3 grupos — especificação, desalinhamento entre agentes e verificação da tarefa.

## 4. O que já foi aplicado (30/11)
1. **WEALTH OPERATOR** (agente novo): gestor do fundo — audita no livro-razão encadeado (`wealth/livro_razao.py`), confere proteções, aperta o botão de parada, e é o único que pode propor ordem real, sempre com aprovação do dono ordem a ordem.
2. **H93 — proteções do freqtrade como portão** (`wealth/protecoes.py`, ligadas em `ordem_bingx.py`): no replay das 50 operações do motor, a trava de stops teria barrado 24 entradas que somaram −1,75 de −1,98. Confirmar fora da amostra.
3. **H92 — Kronos** (resultado no PROTOCOLO_LAB).

## 5. Próximas melhorias (por ordem de valor/medida)
1. **Mensagens estruturadas entre agentes** (TradingAgents/MAST): IDEIA e ORDEM como JSON com campos fixos (ativo, lado, evento, local, stop, alvo, onde está errado, checagem) em vez de texto livre no canal. Mede-se pelo % de ordens recusadas por campo faltando.
2. **Debate touro × urso no cético:** o Risco escreve o melhor argumento CONTRA antes de aprovar (já é o H88; falta o campo obrigatório).
3. **Conjunto de avaliação da equipe:** 20 situações reais do ouro (prints + checagem) com a resposta certa; rodar Operador/Radar nelas a cada mudança de instrução (juiz LLM + passa/não passa).
4. **Viés de olhar o futuro:** rodar nos nossos testes (H85–H91) a ideia do `lookahead-analysis` do freqtrade (recalcular cada sinal só com dados até a vela).
5. **Laço automático do laboratório (RD-Agent):** propor hipótese → código → medir → registrar, sempre com pré-registro.

## Fontes
- [TradingAgents](https://github.com/TauricResearch/TradingAgents) · [artigo](https://arxiv.org/abs/2412.20138)
- [ai-hedge-fund](https://github.com/virattt/ai-hedge-fund) · [Vibe-Trading](https://github.com/HKUDS/Vibe-Trading)
- [Kronos](https://github.com/shiyu-coder/Kronos) · [freqtrade](https://www.freqtrade.io/en/stable/) · [proteções](https://www.freqtrade.io/en/stable/plugins/#protections) · [lookahead-analysis](https://www.freqtrade.io/en/stable/lookahead-analysis/)
- [RD-Agent](https://github.com/microsoft/RD-Agent) · [qlib](https://github.com/microsoft/qlib) · [gs-quant](https://github.com/goldmansachs/gs-quant) · [agent_skills](https://github.com/janestreet/agent_skills)
- [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents) · [Multi-agent research system](https://www.anthropic.com/engineering/multi-agent-research-system) · [Context engineering](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents) · [Writing tools for agents](https://www.anthropic.com/engineering/writing-tools-for-agents)
- [MAST: Why do multi-agent LLM systems fail?](https://arxiv.org/abs/2503.13657) · [FINSABER](https://arxiv.org/abs/2505.07078) · [Alpha Arena S1 (Decrypt)](https://decrypt.co/345006) · [Qwen vence a S1](https://www.gncrypto.news/news/qwen-wins-alpha-arena-season-1-with-22-percent-returns/)
