# Auditoria completa do projeto — 01/12/2026 (REA + ferramentas próprias)

| Área | Como | Resultado | Ação |
|---|---|---|---|
| Painel — código JS | REA `analyze_javascript_application` (5.981 nós da árvore de sintaxe, 105 funções, 18 temporizadores) | 8 endereços chamados pelo painel; todos existem | o fluxo `/api/cirurgia/stream` não tinha teste → teste `FluxoAoVivo` |
| Painel — execução | REA `capture_browser_scenario`, 25 s, console + erros de página | 0 erros | — |
| Painel — taxas da corretora | REA lendo o artigo oficial BingX TradFi | maker 0,02% × taker 0,05%; mesa só usava taker | motor entra por ordem limitada post-only (H110); aceita na conta demo (PENDING → cancelada) |
| Python inteiro | pyflakes | 0 nomes indefinidos; 26 imports sem uso, 8 variáveis sem uso (quase todos em código antigo ou reexport) | tirada a leitura inútil do git em `/api/mesa` (`outras`) |
| Banco SQLite | REA `inspect_sqlite_database` (precisa Node ≥ 24.15; esta máquina não tem) → `pragma integrity_check` | ok | — |
| Livro-razão | `livro_razao.py verificar` | corrente íntegra | — |
| Estado e sombra | leitura de todos os JSON + 3.076 linhas da sombra | 0 arquivos ruins | — |
| Segredos | busca no que vai ao GitHub + histórico | nada encontrado | — |
| Serviços | systemd | 5 serviços e 4 agendamentos ativos, 0 com falha | — |
| Testes | `unittest` + coverage | todos passam; cobertura: mesa.py 29% → 72%, painel 70% → 80%, `baleias/mesa.py` 83%, corretora 54% → 61%, motor 31% → ver PLANO | teste `VoltaDoMotor`: ordem da mesa → volta → posição com stop → "executada" |
| Placar | leitura do código | zerava a cada "ligar" e perdia operação aberta antes do "ligar" | placar pela saída desde início fixo + placar do dia |

**Ordem limitada na conta real (histórico da BingX VST, lido às ~21:55 UTC de 01/12):** desde a mudança (~20:10 UTC) nenhuma entrada real foi feita — a mesa segue com a compra a mercado das 19:33 aberta (1 posição por ativo). A única ordem LIMIT na conta é a de teste das 21:35 (3.432,36, cancelada, 0 executado). A 1ª entrada real por ordem limitada será conferida quando acontecer (campo `entrada_via` no diário).
- **02/12 21:30 UTC — 1ª entrada real por ordem limitada:** venda de MEME, 184.067 contratos a 0,000534 (US$ 9,83); taxa de entrada US$ 0,001966 = **0,020%** do valor (a compra de ouro a mercado pagou 0,050%). Confirmado na conta.
