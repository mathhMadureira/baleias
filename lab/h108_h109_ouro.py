"""H108 (ORB de 5 min) e H109 (momento intradiário) no ouro. Pré-registro em lab/PROTOCOLO_LAB.md."""
import json
import math
import time
import urllib.request
from collections import defaultdict
from pathlib import Path

SAIDA = Path(__file__).resolve().parent.parent / "dados" / "lab" / "h108_h109_ouro.json"
URL = "https://query1.finance.yahoo.com/v8/finance/chart/GC%3DF?interval={iv}&range={rg}"
CUSTO, STOP_MIN = 0.0012, 0.0012


def velas(iv, rg):
    d = json.load(urllib.request.urlopen(urllib.request.Request(URL.format(iv=iv, rg=rg), headers={"User-Agent": "Mozilla/5.0"}), timeout=30))["chart"]["result"][0]
    q = d["indicators"]["quote"][0]
    return [(t, o, h, l, c) for t, o, h, l, c in zip(d["timestamp"], q["open"], q["high"], q["low"], q["close"]) if None not in (o, h, l, c)]


def hm(t):
    g = time.gmtime(t)
    return g.tm_hour * 60 + g.tm_min


def stats(op, minimo):
    xs = [r for _, r in op]
    n = len(xs)
    if n < 2:
        return {"n": n, "passa": False}
    m = sum(xs) / n
    dp = math.sqrt(sum((x - m) ** 2 for x in xs) / (n - 1))
    pd_ = defaultdict(list)
    for t, r in op:
        pd_[t // 86400].append(r)
    dias = [sum(v) / len(v) for _, v in sorted(pd_.items())]
    md = sum(dias) / len(dias)
    dpd = math.sqrt(sum((x - md) ** 2 for x in dias) / (len(dias) - 1)) if len(dias) > 1 else 0
    h = n // 2
    s = {"n": n, "media_pct": round(100 * m, 4), "bruto_pct": round(100 * (m + CUSTO), 4), "acerto_pct": round(100 * sum(x > 0 for x in xs) / n, 1),
         "t_dia": round(md / (dpd / math.sqrt(len(dias))), 2) if dpd else None, "metade1_pct": round(100 * sum(xs[:h]) / h, 4),
         "metade2_pct": round(100 * sum(xs[h:]) / (n - h), 4)}
    s["passa"] = bool(n >= minimo[0] and m > 0 and (s["t_dia"] or 0) >= minimo[1] and s["metade1_pct"] > 0 and s["metade2_pct"] > 0)
    return s


def orb(v, abre_min):
    op, dia_feito = [], set()
    for i in range(len(v) - 1):
        t, o, h, l, c = v[i]
        dia = t // 86400
        if hm(t) != abre_min or dia in dia_feito or c == o:
            continue
        dia_feito.add(dia)
        lado = 1 if c > o else -1
        px = v[i + 1][1]
        stop_px = l if lado == 1 else h
        risco = max(STOP_MIN, abs(px - stop_px) / px)
        stop_px = px * (1 - risco) if lado == 1 else px * (1 + risco)
        r = None
        for k in range(i + 1, len(v)):
            tk, ok_, hk, lk, ck = v[k]
            if tk // 86400 != dia or hm(tk) >= 20 * 60:
                r = lado * (ok_ - px) / px
                break
            if (lado == 1 and lk <= stop_px) or (lado == -1 and hk >= stop_px):
                r = -risco
                break
        if r is not None:
            op.append((t, r - CUSTO))
    return op


def momento(v):
    por = {}
    for t, o, h, l, c in v:
        por[(t // 86400, time.gmtime(t).tm_hour)] = (o, c)
    op = []
    for (dia, hr), (o, c) in sorted(por.items()):
        if hr != 19:
            continue
        ini = por.get((dia - 1, 20))
        fim = por.get((dia, 14))
        sai = por.get((dia, 20))
        if not (ini and fim and sai):
            continue
        sinal = fim[0] / ini[0] - 1
        if sinal == 0:
            continue
        lado = 1 if sinal > 0 else -1
        op.append((dia * 86400, lado * (sai[0] - o) / o - CUSTO))
    return op


if __name__ == "__main__":
    v5 = velas("5m", "60d")
    v1 = velas("1h", "730d")
    out = {"velas_5m": len(v5), "velas_1h": len(v1),
           "H108 ORB Londres 08:00": stats(orb(v5, 8 * 60), (30, 2.4)),
           "H108 ORB Nova York 13:30": stats(orb(v5, 13 * 60 + 30), (30, 2.4)),
           "H109 momento intradiário": stats(momento(v1), (100, 2))}
    print(json.dumps(out, ensure_ascii=False, indent=1))
    SAIDA.write_text(json.dumps(out, ensure_ascii=False, indent=1))
