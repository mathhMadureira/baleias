"""H113 (02/12/2026): seguir a multidão (lado que PAGA a taxa extrema) em moedas não vistas na H112. Pré-registro em lab/PROTOCOLO_LAB.md.
Uso: python3 -m lab.h113_multidao → dados/lab/h113_multidao.json"""
import json
import time
from collections import defaultdict
from pathlib import Path

from lab import h112_funding as H

SAIDA = Path(__file__).resolve().parent.parent / "dados" / "lab" / "h113_multidao.json"
L = 0.0010


def operacoes(hist, sym):
    ops = []
    for (t0, f0, p0), (t1, f1, p1) in zip(hist, hist[1:]):
        if abs(f0) >= L and p0 > 0 and 0 < t1 - t0 <= 9 * 3600:
            s = 1 if f0 > 0 else -1                      # lado da multidão: compra quando a taxa é positiva
            ops.append((t0, s * (p1 / p0 - 1) - s * f1 - H.CUSTO, (p1 / p0 - 1), -f1, sym))
    return ops


def main():
    syms = H.universo(100)[30:]
    ops = []
    for s in syms:
        h = H.historico(s)
        if len(h) > 50:
            ops += operacoes(h, s)
        time.sleep(0.3)
    st = H.stats(ops)
    if ops:
        st["acaso_media_pct"], st["acaso_dp_pct"] = H.acaso([(t, r, ret, f) for t, r, ret, f, _ in ops])
        st["z_contra_acaso"] = round((st["media_pct"] - st["acaso_media_pct"]) / (st["acaso_dp_pct"] or 1), 2)
    por = defaultdict(float)
    for *_, sym in ops:
        pass
    for t, r, _, _, sym in ops:
        por[sym] += r
    lucro = sum(v for v in por.values() if v > 0) or 1
    st["maior_par"], st["maior_par_fatia"] = (max(por, key=por.get), round(max(por.values()) / lucro, 2)) if por else (None, None)
    st["passa"] = bool(st["n"] >= 40 and st.get("media_pct", -1) > 0 and (st.get("t_dia") or 0) >= 2.6 and st.get("metade1_pct", -1) > 0
                       and st.get("metade2_pct", -1) > 0 and (st.get("z_contra_acaso") or 0) >= 2 and (st["maior_par_fatia"] or 1) <= 0.5)
    st["pares"] = len(syms)
    SAIDA.write_text(json.dumps(st, ensure_ascii=False, indent=1))
    print(st)


if __name__ == "__main__":
    main()
