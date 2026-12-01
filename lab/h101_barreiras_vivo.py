"""H101 (01/12/2026): as barreiras ao vivo da checagem (força, livro, pavio e repique do 5 min) protegem ou só bloqueiam?
Pré-registro em lab/PROTOCOLO_LAB.md (H101). Lê a sombra (H97), só casos independentes e rotulados, com o campo `barreiras`.
Uso: python3 -I lab/h101_barreiras_vivo.py → imprime e grava dados/lab/h101_barreiras_vivo.json"""
import importlib.util
import json
import math
import re
from collections import defaultdict
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("sombra_h101", RAIZ / "mesa" / "cirurgia" / "sombra.py")
S = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(S)
SAIDA = RAIZ / "dados" / "lab" / "h101_barreiras_vivo.json"
VIVO = re.compile(r"força (COMPRADORA|VENDEDORA)|parede de (COMPRA|VENDA)|pavio (inferior|superior)|repique")
VELAS = re.compile(r"SUPORTE|RESIST|reversão de (ALTA|BAIXA)|MME20|imagem de força do 1 h")


def stats(xs):
    n = len(xs)
    if n < 2:
        return {"n": n}
    m = sum(xs) / n
    dp = math.sqrt(sum((x - m) ** 2 for x in xs) / (n - 1))
    return {"n": n, "media_pct": round(m * 100, 4), "t": round(m / (dp / math.sqrt(n)), 2) if dp else None}


def lados(casos):
    """Cada caso → 2 lados: (t, grupo, resultado)."""
    out = []
    for c in casos:
        b = c.get("barreiras") or {}
        for lado, r in (("compra", c.get("r_compra")), ("venda", c.get("r_venda"))):
            if r is None:
                continue
            bs = b.get(lado) or []
            vivo, velas = any(VIVO.search(x) for x in bs), any(VELAS.search(x) for x in bs)
            g = "L" if vivo and not velas else ("V" if not vivo else "misto")
            out.append((c["t"], g, r))
    return out


def medir(casos):
    rot = [c for c in casos if "barreiras" in c and c.get("r_compra") is not None]
    ind = S.independentes([c for c in rot if c.get("lado")]) + S.independentes([c for c in rot if not c.get("lado")])
    ls = sorted(lados(ind))
    T = [r for _, _, r in ls]
    L = [r for _, g, r in ls if g == "L"]
    V = [r for _, g, r in ls if g == "V"]
    dia_T, dia_L = defaultdict(list), defaultdict(list)
    for t, g, r in ls:
        dia_T[int(t // 86400)].append(r)
        if g == "L":
            dia_L[int(t // 86400)].append(r)
    dif = [sum(dia_L[d]) / len(dia_L[d]) - sum(dia_T[d]) / len(dia_T[d]) for d in sorted(dia_L)]
    h = len(L) // 2
    Lt = [(t, r) for t, g, r in ls if g == "L"]
    metades = [stats([r for _, r in Lt[:h]]).get("media_pct"), stats([r for _, r in Lt[h:]]).get("media_pct")]
    Tm = [stats([r for t, _, r in ls if t < (Lt[h][0] if Lt else 0)]).get("media_pct"),
          stats([r for t, _, r in ls if t >= (Lt[h][0] if Lt else 0)]).get("media_pct")]
    s_dif = stats(dif)
    mL, mT = stats(L).get("media_pct"), stats(T).get("media_pct")
    dias = len(dia_L)
    if len(L) < 150 or dias < 3:
        veredito = f"amostra curta ({len(L)} lados em L, {dias} dias; precisa ≥ 150 e ≥ 3)"
    elif mL is not None and mT is not None and mL - mT <= -0.05 and (s_dif.get("t") or 0) <= -2:
        veredito = "PROTEGEM (ficam)"
    elif mL is not None and mT is not None and mL >= mT and all(a is not None and b is not None and a >= b for a, b in zip(metades, Tm)):
        veredito = "SÓ BLOQUEIAM (proposta de tirar, com novo pré-registro)"
    else:
        veredito = "inconclusivo (ficam como estão)"
    return {"casos_independentes": len(ind), "lados": len(ls), "T": stats(T), "L_so_vivo": stats(L), "V_sem_vivo": stats(V),
            "L_menos_T_por_dia": s_dif, "dias": dias, "metades_L": metades, "metades_T": Tm, "veredito": veredito}


if __name__ == "__main__":
    out = medir(S.ler())
    print(json.dumps(out, ensure_ascii=False, indent=1))
    SAIDA.parent.mkdir(parents=True, exist_ok=True)
    SAIDA.write_text(json.dumps(out, ensure_ascii=False, indent=1))
