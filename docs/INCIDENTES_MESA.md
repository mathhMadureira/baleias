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
| IP da internet muda e a BingX recusa a chave (erro 100419) | o motor não manda ordem; stop e alvo seguem na corretora; o painel mostra "BingX desconectada desde HH:MM" com o motivo e o IP novo | `operar/motor.py` (status_corretora), painel | o dono adiciona o IP novo à chave (bingx.com → Gestão de API → editar → IPs; pede passkey ou código) |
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

## 04/12/2026 — a internet mudou de IP e a BingX recusou a chave (15:39 → 16:48, horário de Brasília)
- **Achado por:** dono ("não vejo o painel conectado à minha corretora") + log do motor (erro 100419: IP fora da lista da chave).
- **Causa:** a internet caiu de 2 a 3 min às 15:39 (falha de DNS) e voltou com outro IP público. A chave da API só aceitava o IP antigo.
- **Impacto:** 1 h 09 min sem corretora (sem leitura e sem ordem nova). Stop e alvo estavam na BingX e fecharam sozinhos: ouro +US$ 0,30 (alvo), ETH −US$ 0,42 (stop).
- **Controle aplicado:** o motor grava a conexão em `equipe/corretora_status.json`, e o painel mostra "BingX conectada" ou "desconectada desde HH:MM", com o motivo e o IP novo. Os pedidos à BingX saem só por IPv4, porque o IPv6 de casa muda sozinho.
- **Correção:** o IP novo foi adicionado à lista da chave na BingX (Gestão de API), com a verificação (passkey) feita pelo dono. A chave e o segredo não mudaram. Reconectou às 16:48:34.
- **Vai se repetir:** o IP de casa muda quando a internet reconecta. O passo é o mesmo: adicionar o IP que o painel mostrar (até 20 IPs por chave).
