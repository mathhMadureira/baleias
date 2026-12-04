# Agentes em raciocínio máximo (04/12/2026)

Pedido do dono: "agentes em capacidade máxima de raciocínio, pensamento e processamento; não minta e não me engane".

## O que estava errado (auditoria dos 9 agentes de IA do OpenBot)

| Agente | Raciocínio antes | Skill da equipe antes | Outras falhas |
|---|---|---|---|
| Baleias (chefe) | medium | v10 | modelo reserva num provedor desconectado (antigravity) |
| Juiz | medium | v2 | skill do Juiz v1 (atual v3) |
| Radar | **low** | v2 | skill aposentada de "caça" ainda ligada |
| Engenheiro | medium | v2 | skill do Engenheiro v1 (atual v4) |
| Risco | **low** | v2 | skill do Risco v1 (atual v4) |
| Operador | **low** | v2 | skill do Operador desligada (v3; atual v5) |
| Memes | **low** | v2 | skill do Memes desligada (v2; atual v4) |
| Tesouro | — | v2 | skill do Tesouro v1 (atual v3) |
| Wealth Operator | medium | — | sem a skill da equipe |

Ou seja: quase todos pensavam no nível baixo ou médio e trabalhavam com instruções de 30/11, sem o método de prova, o red team, o mercado no presente nem as lições medidas depois.

## O que a pesquisa mostra (fontes)
- **Esforço (effort)**: controla quanto o modelo pensa antes e durante a resposta; os níveis altos são os indicados para agentes e código. Custa mais tokens e tempo. Fonte: docs da Anthropic, https://platform.claude.com/docs/en/build-with-claude/effort
- **Verificação independente** rende mais que só pensar mais: vários verificadores (Lifshitz et al., ICLR 2025, https://arxiv.org/abs/2502.20379); mistura de modelos e debate como "computação no teste" (https://arxiv.org/abs/2504.00762, https://arxiv.org/pdf/2505.22960, https://aclanthology.org/2026.acl-srw.1.pdf).
- **Avaliador-otimizador**: um agente produz, outro critica com critério claro (Anthropic, "Building effective agents", https://www.anthropic.com/engineering/building-effective-agents).

## O que foi aplicado
1. Os 9 agentes: Claude Opus 5.5 com raciocínio **max** (o maior nível do modelo).
2. Skill da equipe v11 instalada em todos, com dois passos novos: verificação independente (Juiz confere números, Risco ataca o risco, só com fatos, sem a opinião de quem fez) e mercado no presente.
3. Skills de cada função atualizadas para a versão atual; Operador e Memes religadas (versões "não executa"); "caça" desligada no Radar.
4. Modelo reserva do Baleias: Claude Sonnet 5.5 (o anterior estava num provedor desconectado).

## O que NÃO muda (honestidade)
- Mais raciocínio deixa a análise, o código e a checagem melhores; **não cria vantagem no mercado**. A mesa de ouro decide em código (Python), não pelo modelo de IA.
- "Dark web" não foi usada: não há acesso daqui, e não há nela nada sobre raciocínio de modelos que não esteja publicado na web aberta.
- Custo: raciocínio máximo gasta mais do plano de uso por tarefa.
