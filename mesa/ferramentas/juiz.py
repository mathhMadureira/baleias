"""Juiz — placar pelo critério escrito antes, em UM comando, saída JSON (01/12/2026).
Uso: python3 -I juiz.py   → sombra H97 (casos independentes), H101 (barreiras ao vivo), livro-razão íntegro. Sai 1 se o livro quebrou."""
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

SHARED = Path("/home/servidor-de-producao/OpenBot/Shared/baleias")
REPO = Path("/home/servidor-de-producao/baleias")


def _mod(nome, caminho):
    spec = importlib.util.spec_from_file_location(nome, caminho)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def julgar():
    S = _mod("sombra_juiz", SHARED / "cirurgia" / "sombra.py")
    rel = S.relatorio()
    n = rel.get("com_lado") or 0                  # o critério completo (t ≥ 2 contra a moeda ao ar E as duas metades) está no PROTOCOLO_LAB.md
    h97 = (f"pronta para julgar ({n} casos): aplicar o critério da H97 do PROTOCOLO_LAB.md" if n >= 200 else
           f"em coleta ({n} de 200 casos com lado da mesa)")
    try:
        h101 = _mod("h101_juiz", REPO / "lab" / "h101_barreiras_vivo.py").medir(S.ler())
    except Exception as ex:                      # o script do laboratório pode mudar; o juiz relata em vez de quebrar
        h101 = {"erro": f"{type(ex).__name__}: {ex}"}
    r = subprocess.run([sys.executable, "-I", str(SHARED / "wealth" / "livro_razao.py"), "verificar"], capture_output=True, text=True, timeout=60)
    livro = {"ok": r.returncode == 0, "saida": (r.stdout or r.stderr).strip()[-300:]}
    return {"ok": livro["ok"], "h97": {"veredito": h97, **{k: rel.get(k) for k in ("rotulados", "com_lado", "mesa", "moeda_ao_ar", "segue_24h")}},
            "h101": {k: h101.get(k) for k in ("lados", "L_so_vivo", "T", "dias", "veredito", "erro") if k in h101}, "livro_razao": livro}


if __name__ == "__main__":
    out = julgar()
    print(json.dumps(out, ensure_ascii=False, indent=1, default=str))
    sys.exit(0 if out["ok"] else 1)
