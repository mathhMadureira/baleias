# Agentes robustos — o que foi lido com o REA e aplicado (01/12/2026)

Páginas lidas com o REA (`capture_browser_scenario`, árvore de acessibilidade de cada página):
- Anthropic — Equipping agents for the real world with Agent Skills: https://www.anthropic.com/engineering/equipping-agents-for-the-real-world-with-agent-skills
- Anthropic — Skill authoring best practices: https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices
- Anthropic — repositório de exemplos: https://github.com/anthropics/skills
- Anthropic — Building effective agents: https://www.anthropic.com/engineering/building-effective-agents
- Arize — AI agent guardrails vs. evals: https://arize.com/blog/ai-agent-guardrails-vs-evals

| Lição da fonte | Aplicado em |
|---|---|
| "Guardrails constrain in code; evals judge" (Arize) | Trava de executor único EM CÓDIGO: com a mesa ligada, `operar/ordem_bingx.py` (abrir/sair/aprovar/vetar) e `operar/motor.py` (set/sair/bloquear) recusam quem não é a mesa (`BALEIAS_EXECUTOR=mesa`). Antes só o texto da habilidade impedia. |
| "Provide utility scripts", "solve, don't defer", saída estruturada (guia de habilidades) | `mesa/ferramentas/saude.py`, `juiz.py`, `risco.py`: um comando, saída JSON, código de saída 0/1; só leem. |
| "Ground truth from the environment at each step" (Building effective agents) | As habilidades do Engenheiro, Juiz e Risco mandam rodar o script antes de afirmar qualquer coisa; nunca "parece ok" sem o JSON. |
| "Feedback loops: validator → fix → repeat" | Engenheiro: corrigir → testes → copiar → rodar `saude.py` de novo até sair 0. |
| "Build evaluations first; at least three" | `evals.json` com 3 cenários reais em cada uma das 10 habilidades; `ferramentas/checar_habilidade.py` valida o checklist (descrição com o quê/quando, < 500 linhas, scripts citados existem, ≥ 3 cenários). |
| "No voodoo constants" | Cada limite dos scripts tem o porquê ao lado (ex.: `ESTADO_MAX_S = 90`, igual ao vigia). |

Achados reais dos scripts novos no primeiro uso:
- `saude.py` pegou `/api/nuvem` levando 7,7 s a cada 10 s → recálculo em segundo plano (0,006 s).
- `saude.py` pegou 3 arquivos de produção diferentes do repositório (as edições deste trabalho, antes da cópia).
- O diário do painel escondia a operação real do ouro (compra 00:43, alvo +US$ 0,21) porque filtrava pelo último "ligar" → mostra a história.
