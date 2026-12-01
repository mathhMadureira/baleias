"""H107 (01/12/2026): ouro noite × dia (GC=F, 1 h, Yahoo, 2 anos). Pré-registro em lab/PROTOCOLO_LAB.md (H107)."""
import json
import math
import time
import urllib.request
from pathlib import Path

SAIDA = Path(__file__).resolve().parent.parent / "dados" / "lab" / "h107_ouro_noite.json"
URL = "https://query1.finance.yahoo.com/v8/finance/chart/GC%3DF?interval=1h&range=730d"
CUSTO, STOP = 0.0012, 0.005


def velas():
    d = json.load(urllib.request.urlopen(urllib.request.Request(URL, headers={"User-Agent": "Mozilla/5.0"}), timeout=30))["chart"]["result"][0]
    q = d["indicators"]["quote"][0]
    return [(t, o, h, l, c) for t, o, h, l, c in zip(d["timestamp"], q["open"], q["high"], q["low"], q["close"]) if None not in (o, h, l, c)]


def operar(v, h_ent, h_sai, lado):
    out, i = [], 0
    while i < len(v):
        t = v[i][0]
        if time.gmtime(t).tm_hour == h_ent and time.gmtime(t).tm_min == 0:
            px, r = v[i][1], None
            for k in range(i, min(len(v), i + 30)):
                tk = time.gmtime(v[k][0])
                if k > i and tk.tm_hour == h_sai:
                    r = (v[k][1] - px) / px * (1 if lado == "compra" else -1)
                    break
                if lado == "compra" and v[k][3] <= px * (1 - STOP) or lado == "venda" and v[k][2] >= px * (1 + STOP):
                    r = -STOP
                    break
            if r is not None:
                out.append((t, r - CUSTO, r))
            i += 6
        else:
            i += 1
    return out


def stats(op):
    xs = [r for _, r, _ in op]
    n = len(xs)
    m = sum(xs) / n
    dp = math.sqrt(sum((x - m) ** 2 for x in xs) / (n - 1))
    h = n // 2
    return {"n": n, "media_pct": round(100 * m, 4), "bruto_pct": round(100 * sum(b for *_, b in op) / n, 4), "t_dia": round(m / (dp / math.sqrt(n)), 2),
            "acerto_pct": round(100 * sum(x > 0 for x in xs) / n, 1), "metade1_pct": round(100 * sum(xs[:h]) / h, 4), "metade2_pct": round(100 * sum(xs[h:]) / (n - h), 4)}


if __name__ == "__main__":
    v = velas()
    out = {"velas": len(v), "A noite compra 22→07": stats(operar(v, 22, 7, "compra")), "B dia venda 08→16": stats(operar(v, 8, 16, "venda"))}
    for k in ("A noite compra 22→07", "B dia venda 08→16"):
        s = out[k]
        s["passa"] = bool(s["n"] >= 100 and s["media_pct"] > 0 and s["t_dia"] >= 2.4 and s["metade1_pct"] > 0 and s["metade2_pct"] > 0)
    print(json.dumps(out, ensure_ascii=False, indent=1))
    SAIDA.write_text(json.dumps(out, ensure_ascii=False, indent=1))
