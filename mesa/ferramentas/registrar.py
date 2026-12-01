"""Registro de trabalho dos agentes de IA do OpenBot para o painel (01/12/2026, dono: "ligue o painel aos agentes, cada um com a
sua função, executando suas tarefas"). Cada agente anota o começo e o fim de cada tarefa; o painel mostra ao vivo.
Uso:
  python3 -I registrar.py inicio <agente> "<tarefa>"
  python3 -I registrar.py fim <agente> "<resultado em 1 linha, com número>"
  python3 -I registrar.py parado <agente> "<motivo>"
Agentes: radar, risco, juiz, engenheiro, operador, memes, tesouro, wealth, baleias. Só grava em equipe/agentes_ia.json(l); não mexe na mesa."""
import fcntl
import json
import sys
import time
from pathlib import Path

EQUIPE = Path("/home/servidor-de-producao/OpenBot/Shared/baleias/equipe")
AGENTES = ("radar", "risco", "juiz", "engenheiro", "operador", "memes", "tesouro", "wealth", "baleias")
ESTADOS = {"inicio": "trabalhando", "fim": "pronto", "parado": "parado"}
TEXTO_MAX = 240             # cabe numa linha do painel


def registrar(estado, agente, texto, equipe=None, agora=None):
    equipe = equipe or EQUIPE
    agente, agora = agente.lower().strip(), agora or time.time()
    if agente not in AGENTES:
        raise ValueError(f"agente desconhecido: {agente} (use um de {', '.join(AGENTES)})")
    if estado not in ESTADOS:
        raise ValueError(f"estado desconhecido: {estado} (use inicio, fim ou parado)")
    texto = " ".join(str(texto).split())[:TEXTO_MAX]
    ev = {"t": agora, "agente": agente, "estado": ESTADOS[estado], "texto": texto}
    equipe.mkdir(parents=True, exist_ok=True)
    with open(equipe / "agentes_ia.lock", "w") as trava:
        fcntl.flock(trava, fcntl.LOCK_EX)
        try:
            st = json.loads((equipe / "agentes_ia.json").read_text())
        except (OSError, ValueError):
            st = {}
        a = st.setdefault(agente, {"tarefas": 0})
        a.update(estado=ev["estado"], t=agora)
        if estado == "inicio":
            a.update(tarefa=texto, desde=agora)
            a["tarefas"] = int(a.get("tarefas") or 0) + 1
        elif estado == "fim":
            a["resultado"] = texto
        else:
            a["motivo"] = texto
        tmp = equipe / "agentes_ia.json.tmp"
        tmp.write_text(json.dumps(st, ensure_ascii=False))
        tmp.replace(equipe / "agentes_ia.json")
        with open(equipe / "agentes_ia.jsonl", "a") as f:
            f.write(json.dumps(ev, ensure_ascii=False) + "\n")
    return ev


if __name__ == "__main__":
    if len(sys.argv) < 4:
        print(__doc__)
        sys.exit(2)
    try:
        print(json.dumps(registrar(sys.argv[1], sys.argv[2], " ".join(sys.argv[3:])), ensure_ascii=False))
    except ValueError as ex:
        print(json.dumps({"ok": False, "erro": str(ex)}, ensure_ascii=False))
        sys.exit(2)
