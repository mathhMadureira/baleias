# Livros da O'Reilly — o que foi lido e o que virou código

15/11/2026. O dono deixou 10 livros em `~/Downloads` (PDF e EPUB). Os livros ficam na máquina dele e não sobem para o repositório.
Nenhum dos 10 é de trading ou de análise técnica. Quatro servem ao projeto; seis não.

| livro | serve? | por quê |
|---|---|---|
| Machine Learning for High-Risk Applications (Hall, Curtis, Pandey) | **sim, o mais útil** | como monitorar, testar e desligar um modelo que decide dinheiro |
| Analytical Skills for AI and Data Science (Vaughan) | sim | correlação × causa, confundidores, valor esperado, incerteza |
| Learning LangChain (Mayo Oshin) | sim | arquitetura de agentes: supervisor, reflexão, saída estruturada, avaliação |
| Data Science from Scratch (Grus) | sim | teste de hipótese, p-hacking, teste A/B |
| Building Generative AI Services with FastAPI | pouco | servidor web de IA; o painel já é Python puro e local |
| The AI Organization (Carmona) | não | gestão de empresa |
| Low-Code AI, Practical AI on Google Cloud | não | ferramentas pagas ou de nuvem do Google |
| AI and ML for On-Device Development, Practical AI with Swift | não | celular e Apple |

## O que cada livro ensinou e onde está no projeto

### 1. Machine Learning for High-Risk Applications, cap. 3 (depuração e implantação)

| lição do livro | no Baleias |
|---|---|
| "Modelos aprendem de uma foto parada do passado; o mundo muda" (deriva) e "monitore as previsões ao vivo com limites de controle" | **`executor/vigia_v4.py`**: a cada rodada da nuvem, acerto ao vivo do v4 nos últimos 7 dias contra os 53,46% do laboratório (H41), com alarme a 2 e 3 erros-padrão |
| Benchmark: "se o modelo simples ganha do modelo complexo, use o simples" | o vigia mede nas mesmas apostas duas referências triviais: "segue as 24 h da moeda" e "segue a maioria do mercado" |
| Análise de resíduos por segmento: "o erro médio esconde os pontos fracos" | o vigia quebra o acerto por lado, faixa de horário e faixa de confiança. Achado: 18–24 h UTC acertou 44,2% ao vivo (H46, pré-registrada) |
| Dados correlacionados enganam os testes | erro-padrão calculado por vela, não por aposta (as moedas de uma vela andam juntas) |
| Asserções de modelo: regras de negócio por cima do modelo | já existiam (stop, regra da tendência de 24 h); agora o chefe da mesa pode dar ordens aos robôs |
| Botão de desligar e monitoramento em tempo real | `PARAR`, piso de US$ 5, alarme de rotina parada; o vigia avisa na Sala de operações quando o estado muda |
| Retreino com o mesmo rigor do primeiro treino | já existia: `retreino.yml` com juiz (H41) |

### 2. Analytical Skills for AI and Data Science, caps. 2 e 6

- **Confundidores:** compras 48,1% × vendas 57,8% ao vivo não é achado, porque o mercado caiu nesses dias. Ficou anotado na H46 para ninguém
  "consertar" o lado com base nisso.
- **Valor esperado:** uma aposta só vale se acerto × ganho − erro × perda − custo > 0. É o critério que o laboratório já usa (custo de 0,12%).

### 3. Learning LangChain, caps. 7, 8 e 10

- **Arquitetura de supervisor** (um agente decide e delega aos outros): é a Sala de operações, com o Robô Claude como chefe (`baleias/equipe.py`).
- **Reflexão com dados externos** (o agente revisa a própria resposta conferindo com dados): cartilha, seção 7, com autocrítica em 5 pontos
  conferidos no retrato antes de gravar a decisão.
- **Saída estruturada:** a decisão do chefe é um JSON com campos fixos; o executor ignora ordem, agente ou ação fora da lista.
- **Avaliação com regras fixas antes de usar outro modelo como juiz:** é o que o juiz do laboratório faz (critério escrito antes de rodar).

### 4. Data Science from Scratch, cap. 7

- **p-hacking:** "teste hipóteses suficientes e uma vai parecer significativa". O protocolo já conta tentativas e corrige (Bonferroni, Sharpe
  deflacionado). A H46 nasceu dos dados ao vivo, por isso só pode ser julgada com apostas novas, de 16 a 22/11.

## 30/11/2026 — segunda leitura, com o REA (extração dos EPUB) e aplicada na mesa cirúrgica
Os EPUB foram abertos com o REA (`rea extract-artifact`, sem executar nada) e convertidos em texto; o PDF com `pdftotext`. Lidos por inteiro os
capítulos que tocam os problemas atuais da mesa:

| livro, capítulo | lição | no projeto |
|---|---|---|
| ML for High-Risk Applications, cap. 3 | "se o sistema não ganha de uma referência simples, volte à prancheta"; resíduos por segmento; monitorar com referência ao vivo; botão de desligar | **H97, avaliação em sombra** (`mesa/cirurgia/sombra.py`): cada leitura do Analista vira caso rotulado com o resultado real em 60 min, comparado com moeda ao ar e segue 24 h, por mercado e por voto de fluxo; cartão no painel |
| Learning LangChain, cap. 10 | conjunto de casos vindo dos registros da aplicação; avaliar resposta, passo e trajetória do agente; teste de regressão antes de mudar | a mesma sombra é o conjunto de casos; mudança de regra só entra se a sombra não piorar (regressão) |
| Learning LangChain, caps. 6–7 | um agente com uma função e um supervisor; sem dois atores no mesmo recurso | **um único executor**: com a mesa ligada, o motor não acorda mais agentes de IA de fora (o Risco tinha fechado a JTO sozinho) |
| Building Generative AI Services with FastAPI, cap. 6 | eventos do servidor (SSE) em vez de perguntar sem parar; reconexão automática | **painel por SSE** (`/api/cirurgia/stream`), com volta a perguntar a cada 3 s se cair |
| Analytical Skills, cap. 6 | valor esperado e incerteza: decidir pelo resultado médio, não pelo caso que deu certo | a sombra mede valor esperado por operação com t e metades; o modo faixa foi desligado por 0 de 5 |
| Data Science from Scratch, cap. 7 | p-hacking, intervalo de confiança, poder do teste | critério da H97 fixado antes (≥ 200 casos, t ≥ 2, metades); H95/H96 julgadas só com amostra suficiente |

**REA no painel:** `analyze_javascript_application` no JavaScript do painel achou 4 requisições e 5 temporizadores; conferidos à mão: sem tempo limite,
sem checar `res.ok`, e resposta antiga do gráfico podendo sobrescrever o ativo novo. Os três foram corrigidos.

### 30/11/2026 — passada completa nos 10 livros e aplicação fora da mesa
- **Extração:** os 7 EPUB foram extraídos com o REA pela linha de comando (`npx rea-agents@6.8.0 extract-artifact`; as chamadas do REA pelo MCP recusaram o caminho e não foram usadas); os 3 PDF com `pdftotext`. Total: 991.702 palavras.
- **Leitura:** passada completa, capítulo a capítulo, nos 10 livros (152 capítulos): títulos de seção e todas as frases de recomendação de cada capítulo, em notas por livro; leitura integral dos capítulos que tocam o projeto (LangChain cap. 10; ML High-Risk cap. 3; trechos de Analytical Skills cap. 6, Data Science cap. 7, FastAPI cap. 6).
- **Sem aplicação no projeto (confirmado capítulo a capítulo):** *AI and ML for On-Device Development* (Android/iOS, TF Lite), *Practical AI with Swift* (visão, áudio, gestos em Apple), *Low-Code AI* (AutoML no Google), *Practical AI on Google Cloud* (serviços pagos do Google).

| área | lição (livro, cap.) | o que mudou |
|---|---|---|
| Risco da mesa, sombra, fluxo, proteções | "comece por ataques aleatórios" (ML High-Risk 3 e 8) | 5.000 entradas quebradas: o Risco aprovava plano com alvo infinito ou `nan`; sombra e voto de fluxo caíam com dado faltando. Corrigido; teste permanente `AtaqueAleatorio` |
| Corretor pessoal (Wealth) | comparar sempre com referência simples (ML High-Risk 3); KPI medível sem atraso (Analytical Skills 2) | `carteira_papel.py ver` mostra BOVA11 e CDI no mesmo período e a diferença |
| Painel | autenticação e segurança (FastAPI 8–9) | conferido: escuta só em 127.0.0.1 e na rede privada Tailscale (o celular do dono entra); a única escrita só aceita pedido da própria página |
| Agentes de IA (Operador, Radar, Risco, Juiz) | um executor e supervisor (LangChain 6–7); credencial mínima (LangChain 9) | o motor não acorda mais esses agentes com a mesa ligada; a chave da corretora já não tem permissão de transferência |

**Fora desta rodada, e por quê:** robô diário em papel (H79) e julgamento da H79 — pausados pelo "pare tudo" e sem crédito na conta DeepSeek; pump.fun (Memes) — pausado, carteira sem saldo; Tesouro e Engenheiro — rotinas pausadas pelo "pare tudo", sem decisão de dinheiro; fluxos da nuvem no GitHub — desligados. Nenhum deles opera hoje; voltam a ser revistos quando o dono religar.

### O que foi lido por inteiro e o que foi só varrido (30/11/2026, 3ª passada)
**Lidos por inteiro (texto corrido, sem os blocos de código):** *Learning LangChain* caps. 6, 7 e 10; *ML for High-Risk Applications* caps. 3 e 12;
*Analytical Skills* cap. 6; *Data Science from Scratch* cap. 7; *Generative AI Services with FastAPI* cap. 6.

**Só varridos** (títulos de seção + todas as frases de recomendação de cada capítulo, em `/tmp/livros_notas/`): *Learning LangChain* caps. 1–5, 8, 9, 11;
*ML High-Risk* caps. 1, 2, 4–11 (o cap. 5, segurança, e o cap. 8, depuração de XGBoost, ficaram só varridos); *Analytical Skills* caps. 1–5, 7, 8;
*Data Science from Scratch* todos menos o 7; *FastAPI* caps. 1–5 e 7–12; *The AI Organization* inteiro; e os 4 livros sem aplicação (celular, Swift,
AutoML e Google Cloud).

**O que a leitura integral mudou nesta passada:**
- *ML High-Risk* cap. 3 ("dados duplicados", erros não independentes): a sombra (H97) contava o mesmo ativo em janelas de 60 min sobrepostas; agora só
  conta casos independentes (emenda registrada antes de qualquer caso rotulado).
- *ML High-Risk* caps. 3 e 12 (enumerar incidentes previsíveis, plano de resposta, botão de desligar, limites manuais): `docs/INCIDENTES_MESA.md`; e o
  veto de **mercado parado** (sem negócio há 10 min), um incidente previsível que não tinha controle.
- *ML High-Risk* cap. 12 (desconfiar de resultado publicado por quem vende; limitar dependências): o servidor de fluxo de ordens foi clonado, não
  instalado; promessas de vídeos (Grok Bot "39×") entram como hipótese a medir.
- *Analytical Skills* cap. 6 (decisão ex-ante × "first-best" ex-post): o oráculo entra na sombra só como teto de referência.
- *FastAPI* cap. 6: o servidor sugere o intervalo de reconexão (`retry`) do painel.
- *LangChain* caps. 6–7 (arquitetura de agentes: fluxo customizado com partes determinísticas; reflexão ancorada em informação externa): a mesa já é
  esse desenho — Radar→Analista→Risco→Operador em código, e o Risco é a crítica ancorada na checagem ao vivo. Nada a mudar.
- *Data Science* cap. 7 (poder do teste, p-hacking): o critério da H97 já foi fixado antes; com ≥ 200 casos independentes o teste t é razoável.

### Áreas e agentes do projeto: revisado ou fora, e por quê
| área / agente | situação |
|---|---|
| Mesa cirúrgica (Radar, Analista, Risco, Operador, Vigia, Juiz) | revisada: sombra, ataque aleatório, mercado parado, executor único, plano de incidentes |
| Painel | revisado: SSE com retry, correções do REA, segurança conferida |
| Wealth Operator (corretor pessoal) | revisado: carteira no papel contra BOVA11 e CDI |
| Agentes de IA Operador, Radar, Risco, Juiz, Engenheiro, Tesouro | fora: rotinas pausadas desde o "pare tudo" e substituídos na operação pela mesa em código; revisar quando o dono religar |
| Memes / pump.fun | fora: pausado e carteira sem saldo |
| Robô diário em papel (H79) e julgamento da H79 | fora: pausados e a conta DeepSeek sem crédito |
| Fluxos da nuvem (GitHub Actions) | fora: desligados desde o "pare tudo" |
| Laboratório (`lab/`) | já segue o método dos livros (pré-registro, metades, custo); sem mudança |
