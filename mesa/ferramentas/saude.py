"""Engenheiro — saúde da mesa em UM comando, saída JSON (01/12/2026; guia de habilidades da Anthropic: "provide utility scripts",
"solve, don't defer"). Uso: python3 -I saude.py [--rotas]   → imprime JSON; sai 0 se tudo ok, 1 se há problema.
Só lê: serviços, agendamentos, saude.json, idade do estado e da cópia diária, cópias repo × Shared, erros na última hora."""
import json
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

SHARED = Path("/home/servidor-de-producao/OpenBot/Shared/baleias")
REPO = Path("/home/servidor-de-producao/baleias")
BACKUPS = Path("/home/servidor-de-producao/backups/baleias")
SERVICOS = ("baleias-mesa", "baleias-motor", "baleias-painel", "baleias-v4")      # os 4 que rodam (docs/INVENTARIO.md)
TIMERS = ("baleias-vigia.timer", "baleias-backup.timer", "baleias-h79.timer", "baleias-h79-juiz.timer")
ESTADO_MAX_S = 90          # a mesa grava o estado a cada 2 s; 90 s sem gravar = travada (mesmo limite do vigia_saude.py)
BACKUP_MAX_S = 2 * 86400   # a cópia roda 1×/dia; 2 dias = perdeu uma
ROTAS = ("/", "/api/cirurgia", "/api/mesa", "/api/nuvem", "/api/replay", "/api/candles?par=NCCOGOLD2USDUSDT&int=5m",
         "/api/tique?par=NCCOGOLD2USDUSDT", "/api/mercado?par=NCCOGOLD2USDUSDT", "/api/equipe-ia")   # 01/12: sugestão do Engenheiro
ROTA_MAX_S = 5             # mesmo limite do teste RotasPainel


def _sh(*a):
    try:
        return subprocess.run(a, capture_output=True, text=True, timeout=20).stdout.strip()
    except (OSError, subprocess.SubprocessError) as ex:
        return f"erro: {type(ex).__name__}"


def checar(rotas=False):
    agora, prob = time.time(), []
    serv = {s: _sh("systemctl", "--user", "is-active", s) for s in SERVICOS}
    prob += [f"serviço {s}: {v}" for s, v in serv.items() if v != "active"]
    tim = {t: _sh("systemctl", "--user", "is-active", t) for t in TIMERS}
    prob += [f"agendamento {t}: {v}" for t, v in tim.items() if v != "active"]
    try:
        cmd = json.loads((SHARED / "equipe" / "mesa_cmd.json").read_text())
        est = json.loads((SHARED / "equipe" / "mesa_estado.json").read_text())
        idade = round(agora - float(est.get("t") or 0))
        if cmd.get("ligada") and idade > ESTADO_MAX_S:
            prob.append(f"mesa ligada mas o estado não é gravado há {idade} s")
    except (OSError, ValueError) as ex:
        cmd, idade = {}, None
        prob.append(f"estado da mesa ilegível: {type(ex).__name__}")
    try:
        vig = json.loads((SHARED / "equipe" / "saude.json").read_text())
        prob += [f"vigia: {p}" for p in vig.get("problemas") or []]
    except (OSError, ValueError):
        vig = None
        prob.append("saude.json ilegível")
    bks = sorted(BACKUPS.glob("*.tar.gz"), key=lambda p: p.stat().st_mtime) if BACKUPS.exists() else []
    bk_idade = round(agora - bks[-1].stat().st_mtime) if bks else None
    if bk_idade is None or bk_idade > BACKUP_MAX_S:
        prob.append(f"cópia diária velha ou ausente ({bk_idade} s)")
    fora = []                                  # o que roda (Shared) tem de ser igual ao repositório (mesa/)
    for f in (REPO / "mesa").rglob("*.py"):
        if "__pycache__" in f.parts:
            continue
        s = SHARED / f.relative_to(REPO / "mesa")
        if s.exists() and s.read_bytes() != f.read_bytes():
            fora.append(str(f.relative_to(REPO)))
    prob += [f"cópia em produção diferente do repositório: {f}" for f in fora]
    erros = {s: _sh("bash", "-c", f"journalctl --user -u {s} --since -1h --no-pager | grep -c Traceback || true") for s in SERVICOS}
    prob += [f"{s}: {n} tracebacks na última hora" for s, n in erros.items() if n.isdigit() and int(n) > 0]
    rt = {}
    if rotas:
        for r in ROTAS:
            t0 = time.time()
            try:
                cod = urllib.request.urlopen("http://127.0.0.1:8787" + r, timeout=ROTA_MAX_S + 5).status
            except Exception as ex:
                cod = type(ex).__name__
            rt[r] = {"status": cod, "s": round(time.time() - t0, 2)}
            if cod != 200 or rt[r]["s"] > ROTA_MAX_S:
                prob.append(f"rota {r}: {cod} em {rt[r]['s']} s")
    return {"ok": not prob, "problemas": prob, "servicos": serv, "agendamentos": tim, "mesa_ligada": bool(cmd.get("ligada")),
            "estado_idade_s": idade, "copia_idade_s": bk_idade, "fora_de_sincronia": fora, "tracebacks_1h": erros, "rotas": rt}


if __name__ == "__main__":
    out = checar("--rotas" in sys.argv)
    print(json.dumps(out, ensure_ascii=False, indent=1))
    sys.exit(0 if out["ok"] else 1)
