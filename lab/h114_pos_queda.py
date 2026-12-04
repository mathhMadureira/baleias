"""H114 (04/12/2026): depois de queda ≥ 10% em 2 dias, repique ou continuação? Pré-registro em lab/PROTOCOLO_LAB.md.
Uso: python3 -m lab.h114_pos_queda → dados/lab/h114_pos_queda.json"""
import json
import time
from pathlib import Path

from lab import h112_funding as H

SAIDA = Path(__file__).resolve().parent.parent / "dados" / "lab" / "h114_pos_queda.json"
QUEDA, PRAZOS = -0.10, (1, 3, 7)


def velas(sym):
    d = H._get(f"{H.API}/v3/quote/klines?symbol={sym}&interval=1d&limit=1440").get("data") or []
    return sorted((int(x["time"]) // 1000, float(x["close"])) for x in d)


def main():
    syms = H.universo(30)
    ev = {p: {"compra": [], "venda": []} for p in PRAZOS}
    base = {p: [] for p in PRAZOS}
    for s in syms:
        v = velas(s)
        time.sleep(0.3)
        ult = -10
        for i in range(2, len(v) - max(PRAZOS)):
            for p in PRAZOS:
                base[p].append(v[i + p][1] / v[i][1] - 1)
            if v[i][1] / v[i - 2][1] - 1 <= QUEDA and i - ult >= 7:
                ult = i
                for p in PRAZOS:
                    r = v[i + p][1] / v[i][1] - 1
                    ev[p]["compra"].append((v[i][0], r - H.CUSTO))
                    ev[p]["venda"].append((v[i][0], -r - H.CUSTO))
    out = {"pares": len(syms), "casos": {}}
    for p in PRAZOS:
        b = 100 * sum(base[p]) / len(base[p])
        for lado in ("compra", "venda"):
            st = H.stats(ev[p][lado])
            st["base_pct"] = round(b if lado == "compra" else -b, 4)
            st["passa"] = bool(st["n"] >= 40 and st.get("media_pct", -1) > 0 and (st.get("t_dia") or 0) >= 3.0 and st.get("metade1_pct", -1) > 0
                               and st.get("metade2_pct", -1) > 0 and st.get("media_pct", -1) > st["base_pct"])
            out["casos"][f"{lado} {p}d"] = st
            print(f"{lado} {p}d", st, flush=True)
    out["passa"] = [k for k, v in out["casos"].items() if v["passa"]]
    SAIDA.write_text(json.dumps(out, ensure_ascii=False, indent=1))
    print("PASSA:", out["passa"])


if __name__ == "__main__":
    main()
