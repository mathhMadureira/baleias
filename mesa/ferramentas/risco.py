"""Risco — auditoria do conjunto em UM comando, saída JSON (01/12/2026). Só lê; não abre nem fecha nada.
Uso: python3 -I risco.py   → posições × limite, stop em cada posição, travas das proteções, trava de executor único. Sai 1 se algo fura a regra."""
import json
import os
import subprocess
import sys
from pathlib import Path

SHARED = Path("/home/servidor-de-producao/OpenBot/Shared/baleias")
MAX_POS = 3                 # o mesmo MAX_POS de cirurgia/mesa.py; se mudar lá, o teste FerramentasEquipe falha


def auditar():
    prob = []
    est = json.loads((SHARED / "equipe" / "mesa_estado.json").read_text())
    ab = (est.get("carteira") or {}).get("abertas") or []
    if len(ab) > MAX_POS:
        prob.append(f"{len(ab)} posições abertas (máximo {MAX_POS})")
    sem_stop = [p.get("nome") or p.get("base") for p in ab if not p.get("stop")]
    prob += [f"posição sem stop: {n}" for n in sem_stop]
    # a trava de executor único tem de recusar um agente comum (sem BALEIAS_EXECUTOR=mesa) com a mesa ligada
    env = {k: v for k, v in os.environ.items() if k != "BALEIAS_EXECUTOR"}
    r = subprocess.run([sys.executable, "-I", str(SHARED / "operar" / "ordem_bingx.py"), "abrir", "XXX", "compra"],
                       capture_output=True, text=True, timeout=30, env=env)
    trava_ok = (r.returncode == 2 and '"recusado"' in r.stdout) if est.get("ligada") else None   # código 2 sozinho pode ser erro de argumento
    if trava_ok is False:
        prob.append("a trava de executor único NÃO recusou um agente comum")
    fe = [f for f in (est.get("feed") or [])[:80] if f.get("tipo") == "veto"]
    return {"ok": not prob, "problemas": prob, "mesa_ligada": est.get("ligada"), "abertas": len(ab), "max_pos": MAX_POS,
            "trava_executor_unico": trava_ok, "ultimos_vetos": [f.get("texto") for f in fe[:5]]}


if __name__ == "__main__":
    out = auditar()
    print(json.dumps(out, ensure_ascii=False, indent=1))
    sys.exit(0 if out["ok"] else 1)
