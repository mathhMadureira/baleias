"""H103 (01/12/2026): scalper no ouro (GC=F, 5 min, Yahoo, 60 dias). Pré-registro em lab/PROTOCOLO_LAB.md (H103).
Uso: python3 -m lab.h103_scalper_ouro → dados/lab/h103_scalper_ouro.json"""
import json
import math
import urllib.request
from collections import defaultdict
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
SAIDA = RAIZ / "dados" / "lab" / "h103_scalper_ouro.json"
URL = "https://query1.finance.yahoo.com/v8/finance/chart/GC%3DF?interval=5m&range=60d"
STOP_ATR, ALVO_ATR, PRAZO = 1.0, 1.5, 12
CUSTOS = (0.0012, 0.0005)       # 0,12% = critério; 0,05% = só informação


def velas():
    d = json.load(urllib.request.urlopen(urllib.request.Request(URL, headers={"User-Agent": "Mozilla/5.0"}), timeout=30))["chart"]["result"][0]
    q = d["indicators"]["quote"][0]
    return [(t, o, h, l, c) for t, o, h, l, c in zip(d["timestamp"], q["open"], q["high"], q["low"], q["close"]) if None not in (o, h, l, c)]


def sma(xs, n, i):
    return sum(xs[i - n + 1:i + 1]) / n if i >= n - 1 else None


def atr(v, i, n=14):
    tr = [max(v[k][2] - v[k][3], abs(v[k][2] - v[k - 1][4]), abs(v[k][3] - v[k - 1][4])) for k in range(i - n + 1, i + 1)]
    return sum(tr) / n


def sinal(v, c, i, var):
    m20, m50, m50a = sma(c, 20, i), sma(c, 50, i), sma(c, 50, i - 6)
    if None in (m20, m50, m50a):
        return None
    _, o, h, l, cl = v[i]
    if var == "S1":
        if m20 > m50 and l <= m20 < cl:
            return "compra"
        if m20 < m50 and h >= m20 > cl:
            return "venda"
    else:
        hi, lo = max(x[2] for x in v[i - 12:i]), min(x[3] for x in v[i - 12:i])
        if cl > hi and m50 > m50a:
            return "compra"
        if cl < lo and m50 < m50a:
            return "venda"
    return None


def simular(v, i, lado, a):
    """Entra na abertura da vela i+1; devolve (retorno bruto, última vela usada)."""
    px = v[i + 1][1]
    stop, alvo = STOP_ATR * a / px, ALVO_ATR * a / px
    fim = min(len(v) - 1, i + PRAZO)
    for k in range(i + 1, fim + 1):
        _, o, h, l, c = v[k]
        if lado == "compra":
            if l <= px * (1 - stop):
                return -stop, k
            if h >= px * (1 + alvo):
                return alvo, k
        else:
            if h >= px * (1 + stop):
                return -stop, k
            if l <= px * (1 - alvo):
                return alvo, k
    c = v[fim][4]
    return ((c - px) if lado == "compra" else (px - c)) / px, fim


def stats(xs):
    n = len(xs)
    if n < 2:
        return {"n": n}
    m = sum(xs) / n
    dp = math.sqrt(sum((x - m) ** 2 for x in xs) / (n - 1))
    return {"n": n, "media_pct": round(m * 100, 4), "t": round(m / (dp / math.sqrt(n)), 2) if dp else None}


def medir(v, var):
    c = [x[4] for x in v]
    brutos, i = [], 60
    while i < len(v) - PRAZO - 1:
        lado = sinal(v, c, i, var)
        if lado:
            r, fim = simular(v, i, lado, atr(v, i))
            brutos.append((v[i][0], r))
            i = fim + 1                                  # um sinal por vez
        else:
            i += 1
    out = {}
    for custo in CUSTOS:
        xs = [r - custo for _, r in brutos]
        h = len(xs) // 2
        pd_ = defaultdict(list)
        for (t, _), x in zip(brutos, xs):
            pd_[t // 86400].append(x)
        sd = stats([sum(x) / len(x) for _, x in sorted(pd_.items())])
        out[f"custo_{custo * 100:.2f}%"] = {"por_sinal": stats(xs), "acerto_pct": round(100 * sum(x > 0 for x in xs) / len(xs), 1) if xs else None,
                                            "metade1_pct": stats(xs[:h]).get("media_pct"), "metade2_pct": stats(xs[h:]).get("media_pct"), "por_dia": sd,
                                            "sinais_por_dia": round(len(xs) / max(1, len(pd_)), 1)}
    k = out["custo_0.12%"]
    out["passa"] = bool(len(brutos) >= 100 and (k["por_sinal"].get("media_pct") or -1) > 0 and (k["por_dia"].get("t") or 0) >= 2.4
                        and (k["metade1_pct"] or -1) > 0 and (k["metade2_pct"] or -1) > 0)
    return out


def main():
    v = velas()
    a_med = sum(atr(v, i) / v[i][4] for i in range(20, len(v))) / (len(v) - 20)
    out = {"velas": len(v), "atr5m_medio_pct": round(a_med * 100, 4), "S1 recuo na tendência": medir(v, "S1"), "S2 rompimento": medir(v, "S2")}
    print(json.dumps(out, ensure_ascii=False, indent=1))
    SAIDA.parent.mkdir(parents=True, exist_ok=True)
    SAIDA.write_text(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
