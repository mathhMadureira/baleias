# Plano de incidentes da mesa cirúrgica (30/11/2026)

Livro *Machine Learning for High-Risk Applications*, caps. 3 e 12: enumerar os incidentes previsíveis, ter um controle testado para cada um,
um botão de desligar e um plano do que fazer. Cada controle abaixo foi conferido no código nesta data.

**Botão de desligar (o dono):** `python3 -I /home/servidor-de-producao/OpenBot/Shared/baleias/cirurgia/mesa.py desligar` → nenhuma entrada nova; a chave
geral vai para "parado"; posições abertas seguem com stop e alvo **na corretora**. Para zerar tudo: `operar/motor.py sair <MOEDA> baleias "<motivo>"`.

| incidente previsível | controle que existe | onde | o que fazer |
|---|---|---|---|
| Sequência de perdas | StoplossGuard (3 stops em 6 h → 4 h sem entrar), MaxDrawdown (15% em 48 h → 12 h) | `wealth/protecoes.py`, Risco | esperar a trava; revisar a regra na sombra (H97) |
| Posição sem stop na corretora | o motor repõe o stop; se a corretora recusar, fecha a posição | `operar/corretora.py` (conciliar) | conferir o log do baleias-motor |
| Máquina dorme / VirtualBox pausa | stop e alvo ficam na corretora, não na máquina | motor | nada; ao voltar, o motor concilia e avisa "a máquina dormiu" |
| Corretora fora do ar ou devolvendo lixo | leitura falha = sem entrada; dado quebrado = veto (ataque aleatório testado) | Analista, Risco | nada; a mesa volta sozinha |
| Mercado parado (forex no fim de semana) | sem negócio há 10 min = veto "mercado parado" | Risco + `fluxo.py` | nada |
| Ordem dupla / passar do limite | ordem a caminho conta como posição; 1 por ativo; máximo 3 | Risco | nada |
| Dois agentes mexendo na mesma conta | com a mesa ligada, o motor não acorda agentes de IA de fora | `operar/motor.py` (acordar) | se acontecer, `mesa.py desligar` e avisar o Baleias |
| Regra nova que só parece boa | pré-registro + avaliação em sombra contra moeda ao ar, com casos independentes | `lab/PROTOCOLO_LAB.md`, `cirurgia/sombra.py` | não ligar regra sem passar o critério |
| Salto de preço além do stop (gap) | **sem controle além do tamanho**: risco de 2% por operação e margem isolada | Risco | aceitar; não aumentar o risco por operação |
| Promessa de terceiros ("39× numa noite", "92% de acerto") | resultado próprio não verificado não entra; mede-se antes | protocolo | tratar como hipótese, nunca como fato (livro, cap. 12) |
| Dinheiro real por engano | a mesa opera só a demo VST; dinheiro real só com aprovação do dono ordem a ordem | `cirurgia/mesa.py`, Wealth | `mesa.py desligar` |

## 01/12/2026 — a máquina dormiu 429 min (00:46 → 07:56, horário de Brasília)
- **Achado por:** agente Operador (buraco nas leituras do ouro) + log do motor ("a máquina dormiu 429 min: sem vigia nesse tempo; só os stops na corretora protegeram").
- **Impacto:** a compra aberta às 00:43 ficou sem Vigia; o alvo estava na corretora e fechou em +US$ 0,21.
- **Controle aplicado:** serviço `baleias-acordado` (systemd-inhibit sleep:idle, modo block) impede ESTA máquina virtual de suspender sozinha.
- **Fora do nosso alcance:** se o computador hospedeiro do VirtualBox dormir ou pausar a máquina virtual, ela para do mesmo jeito. O dono precisa desligar a suspensão do hospedeiro.
