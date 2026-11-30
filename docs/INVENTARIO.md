# Inventário do que roda na mesa Baleias (30/11/2026)

Livro *ML for High-Risk Applications*, cap. 5 ("contagem exata dos sistemas implantados, com código, dados, documentação e plano de incidentes").
Plano de incidentes: `docs/INCIDENTES_MESA.md`. Desligar a mesa: `python3 -I /home/servidor-de-producao/OpenBot/Shared/baleias/cirurgia/mesa.py desligar`.

## Ligado
| componente | tipo | o que faz | dinheiro | código |
|---|---|---|---|---|
| baleias-mesa | serviço contínuo | mesa cirúrgica: Radar, Analista, Risco, Operador (único executor), Vigia, Juiz | conta DEMO BingX VST | `mesa/cirurgia/mesa.py` |
| baleias-motor | serviço contínuo | executa as ordens da mesa e mantém stop e alvo na corretora | conta DEMO BingX VST | `mesa/operar/motor.py`, `corretora.py` |
| baleias-painel | serviço contínuo | painel em 127.0.0.1:8787 (e rede privada Tailscale), eventos ao vivo (SSE) | nenhum | `baleias/painel.py`, `cirurgia.html` |
| baleias-v4 | serviço contínuo | cérebro v4 (modelo fixo) a cada vela de 15 min → voto informativo (H99) | nenhum | `mesa/cirurgia/v4_local.py` |
| baleias-vigia | agendamento 2 min | saúde: mesa, motor, painel, dados frescos, cópia diária → faixa no painel | nenhum | `mesa/vigia_saude.py` |
| baleias-h79 | agendamento diário 00:10 UTC | robô único H79 (MA 5×60), só papel | papel | `mesa/robo/robo.py` |
| baleias-h79-juiz | agendamento 23/02/2027 | juiz pré-registrado da H79 → canal | nenhum | `lab/h79_papel.py` |
| baleias-backup | agendamento diário 06:30 UTC | cópia do estado em ~/backups/baleias (14 dias) | nenhum | `deploy/systemd/baleias-backup.service` |

## Desligado, e por quê
| componente | por quê |
|---|---|
| baleias-pump (pump.fun no papel) | o dono quer um único executor; as memecoins já entram na mesa pelos contratos da BingX; carteira real da pump.fun sem saldo. Código blindado (ataque aleatório) |
| baleias-robo (robô Binance antigo) e baleias-v4testnet | outros executores; conflitam com o executor único |
| baleias-padroes (leitor de padrões a cada 2 min) | alimentava o `ordem_bingx.py ver` dos agentes de IA; a mesa lê a estrutura ao vivo pela checagem |
| baleias-pesquisa (Gemini, SEC, funding) | tarefas lentas do sistema antigo; nada na mesa as consome |
| baleias (monitor de carteiras da Hyperliquid) | só leitura, sistema antigo; nada na mesa o consome |
| Nuvem: cerebro, radar, testnet, robo-diario, retreino | robôs no papel e na testnet são outros executores; o radar foi substituído pelo Radar da mesa; o v4 agora roda local (baleias-v4); o retreino muda o modelo e só volta com pré-registro (o v4 é julgado fixo, H99) |
| Rotinas de IA (Operador, Radar, Risco, Juiz, Engenheiro, Tesouro, Memes, Wealth) | pausadas: o dono não quer rotinas de relógio; os perfis foram atualizados para "não executa" e o trabalho de cada um é sob pedido |

## Habilidades dos agentes (revisadas em 30/11/2026)
Todas reescritas para o desenho atual: só a mesa cirúrgica executa, os agentes de IA trabalham sob pedido, sem rotina de relógio.
| Habilidade | Papel agora |
|---|---|
| Equipe Baleias (coletiva) | um executor; fonte única `mesa_estado.json`, sombra, livro-razão; mudança só com pré-registro e t por dia |
| Chefe | liga e desliga a mesa a pedido do dono; código, testes, inventário |
| Radar | estudo, hipótese pré-registrada e medida |
| Risco | auditoria contra o plano de incidentes e ataque aleatório |
| Operador | revisa as decisões da mesa; não executa |
| Juiz | julga a sombra (H97), hipóteses e livro-razão pelo critério escrito antes |
| Engenheiro | serviços, agendamentos, saúde, cópia, testes, segredos |
| Memes | análise e golpe; não compra nem vende |
| Tesouro | ganhos grátis, sob pedido, nunca conecta carteira |
| Publicar propostas de caça | aposentada |
