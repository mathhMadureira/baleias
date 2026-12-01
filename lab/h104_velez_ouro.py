"""H104 (01/12/2026): recuo do Velez no ouro (GC=F, 15 min, Yahoo, 60 dias), sem as barreiras da checagem.
Pré-registro em lab/PROTOCOLO_LAB.md (H104). Uso: python3 -m lab.h104_velez_ouro → dados/lab/h104_velez_ouro.json"""
import json
import math
import urllib.request
from collections import defaultdict
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
SAIDA = RAIZ / "dados" / "lab" / "h104_velez_ouro.json"
URL = "https://query1.finance.yahoo.com/v8/finance/chart/GC%3DF?interval=15m&range=60d"
CUSTO, PRAZO, ALVO_R, TOQUE_ATR, FOLGA_ATR = 0.0012, 16, 2.0, 0.25, 0.1


def velas():
    d = json.load(urllib.request.urlopen(urllib.request.Request(URL, headers={"User-Agent": "Mozilla/5.0"}), timeout=30))["chart"]["result"][0]
    q = d["indicators"]["quote"][0]
    return [(t, o, h, l, c) for t, o, h, l, c in zip(d["timestamp"], q["open"], q["high"], q["low"], q["close"]) if None not in (o, h, l, c)]


def sma(c, n, i):
    return sum(c[i - n + 1:i + 1]) / n


def atr(v, i, n=14):
    return sum(max(v[k][2] - v[k][3], abs(v[k][2] - v[k - 1][4]), abs(v[k][3] - v[k - 1][4])) for k in range(i - n + 1, i + 1)) / n


def sinal(v, c, i):
    m20, m20a, m200, a = sma(c, 20, i), sma(c, 20, i - 3), sma(c, 200, i), atr(v, i)
    t, o, h, l, cl = v[i]
    prev = v[i - 1]
    if m20 < m200 and m20 < m20a:                               # tendência de baixa (imagem de força do Velez)
        sobe = sum(1 for k in (i - 3, i - 2, i - 1) if v[k][4] > v[k][1])
        toca = max(h, prev[2]) >= m20 - TOQUE_ATR * a
        if sobe >= 2 and toca and cl < prev[3]:
            return "venda", max(x[2] for x in v[i - 2:i + 1]) + FOLGA_ATR * a
    if m20 > m200 and m20 > m20a:
        desce = sum(1 for k in (i - 3, i - 2, i - 1) if v[k][4] < v[k][1])
        toca = min(l, prev[3]) <= m20 + TOQUE_ATR * a
        if desce >= 2 and toca and cl > prev[2]:
            return "compra", min(x[3] for x in v[i - 2:i + 1]) - FOLGA_ATR * a
    return None, None


def simular(v, i, lado, stop_px):
    px = v[i + 1][1]
    risco = (stop_px - px) if lado == "venda" else (px - stop_px)
    if risco <= 0:
        return None, i + 1
    alvo_px = px - ALVO_R * risco if lado == "venda" else px + ALVO_R * risco
    fim = min(len(v) - 1, i + PRAZO)
    for k in range(i + 1, fim + 1):
        _, o, h, l, c = v[k]
        if lado == "venda":
            if h >= stop_px:
                return (px - stop_px) / px, k
            if l <= alvo_px:
                return (px - alvo_px) / px, k
        else:
            if l <= stop_px:
                return (stop_px - px) / px, k
            if h >= alvo_px:
                return (alvo_px - px) / px, k
    c = v[fim][4]
    return ((px - c) if lado == "venda" else (c - px)) / px, fim


def stats(xs):
    n = len(xs)
    if n < 2:
        return {"n": n}
    m = sum(xs) / n
    dp = math.sqrt(sum((x - m) ** 2 for x in xs) / (n - 1))
    return {"n": n, "media_pct": round(m * 100, 4), "t": round(m / (dp / math.sqrt(n)), 2) if dp else None}


def medir(v):
    c = [x[4] for x in v]
    res, i = [], 210
    while i < len(v) - 2:
        lado, stop = sinal(v, c, i)
        if lado:
            r, fim = simular(v, i, lado, stop)
            if r is not None:
                res.append((v[i][0], lado, r - CUSTO))
            i = fim + 1
        else:
            i += 1
    xs = [r for *_, r in res]
    h = len(xs) // 2
    pd_ = defaultdict(list)
    for t, _, r in res:
        pd_[t // 86400].append(r)
    sd = stats([sum(x) / len(x) for _, x in sorted(pd_.items())])
    out = {"velas": len(v), "por_sinal": stats(xs), "acerto_pct": round(100 * sum(x > 0 for x in xs) / len(xs), 1) if xs else None,
           "metade1_pct": stats(xs[:h]).get("media_pct"), "metade2_pct": stats(xs[h:]).get("media_pct"), "por_dia": sd,
           "por_lado": {l: stats([r for _, ll, r in res if ll == l]) for l in ("compra", "venda")}, "sinais_por_dia": round(len(xs) / max(1, len(pd_)), 2)}
    out["passa"] = bool(len(xs) >= 60 and (out["por_sinal"].get("media_pct") or -1) > 0 and (sd.get("t") or 0) >= 2
                        and (out["metade1_pct"] or -1) > 0 and (out["metade2_pct"] or -1) > 0)
    return out


if __name__ == "__main__":
    out = medir(velas())
    print(json.dumps(out, ensure_ascii=False, indent=1))
    SAIDA.parent.mkdir(parents=True, exist_ok=True)
    SAIDA.write_text(json.dumps(out, ensure_ascii=False, indent=1))
