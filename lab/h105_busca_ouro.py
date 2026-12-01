"""H105 (01/12/2026): busca sistemática de regra rápida no ouro (GC=F, 5 e 15 min, Yahoo, 60 dias).
Escolha nos primeiros 40 dias; validação UMA vez nos últimos 20, só para a escolhida. Pré-registro em lab/PROTOCOLO_LAB.md (H105).
Uso: python3 -m lab.h105_busca_ouro → dados/lab/h105_busca_ouro.json"""
import json
import math
import urllib.request
from collections import defaultdict
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
SAIDA = RAIZ / "dados" / "lab" / "h105_busca_ouro.json"
URL = "https://query1.finance.yahoo.com/v8/finance/chart/GC%3DF?interval={iv}&range=60d"
CUSTO, PRAZO, DIAS_ESCOLHA = 0.0012, 12, 40
STOPS, ALVOS = (1.0, 1.5), (1.0, 1.5, 2.0)


def velas(iv):
    d = json.load(urllib.request.urlopen(urllib.request.Request(URL.format(iv=iv), headers={"User-Agent": "Mozilla/5.0"}), timeout=30))["chart"]["result"][0]
    q = d["indicators"]["quote"][0]
    return [(t, o, h, l, c) for t, o, h, l, c in zip(d["timestamp"], q["open"], q["high"], q["low"], q["close"]) if None not in (o, h, l, c)]


def ema(c, n):
    a, out, e = 2 / (n + 1), [], c[0]
    for x in c:
        e = a * x + (1 - a) * e
        out.append(e)
    return out


def sma(c, n):
    out, s = [None] * len(c), 0.0
    for i, x in enumerate(c):
        s += x
        if i >= n:
            s -= c[i - n]
        if i >= n - 1:
            out[i] = s / n
    return out


def rsi(c, n):
    out, g, p = [None] * len(c), 0.0, 0.0
    for i in range(1, len(c)):
        d = c[i] - c[i - 1]
        up, dn = max(d, 0), max(-d, 0)
        if i <= n:
            g += up / n
            p += dn / n
        else:
            g = (g * (n - 1) + up) / n
            p = (p * (n - 1) + dn) / n
        if i >= n:
            out[i] = 100 if p == 0 else 100 - 100 / (1 + g / p)
    return out


def atr(v, n=14):
    tr = [v[0][2] - v[0][3]] + [max(v[i][2] - v[i][3], abs(v[i][2] - v[i - 1][4]), abs(v[i][3] - v[i - 1][4])) for i in range(1, len(v))]
    return sma(tr, n)


def sinais(v):
    """{nome: lista de +1/−1/0 por vela (decidido no fechamento da vela)}."""
    c = [x[4] for x in v]
    h = [x[2] for x in v]
    lo = [x[3] for x in v]
    m50, m100, m20, m200 = sma(c, 50), sma(c, 100), sma(c, 20), sma(c, 200)
    a = atr(v)
    S = {}
    for r_ in (5, 9, 13):                                         # 1. cruzamento de médias exponenciais
        for l_ in (21, 34, 55):
            er, el = ema(c, r_), ema(c, l_)
            S[f"EMA {r_}x{l_}"] = [0] + [1 if er[i] > el[i] and er[i - 1] <= el[i - 1] else -1 if er[i] < el[i] and er[i - 1] >= el[i - 1] else 0
                                         for i in range(1, len(c))]
    for n in (6, 12, 24):                                         # 2. rompimento a favor da MMA50
        s = [0] * len(c)
        for i in range(max(n, 56), len(c)):
            sobe = m50[i] > m50[i - 5]
            if c[i] > max(h[i - n:i]) and sobe:
                s[i] = 1
            elif c[i] < min(lo[i - n:i]) and not sobe:
                s[i] = -1
        S[f"rompimento {n}"] = s
    for n in (2, 3):                                              # 3. reversão à média (Connors), a favor da MMA100
        r = rsi(c, n)
        for lim in (10, 20):
            S[f"RSI{n} {lim}/{100 - lim}"] = [0 if r[i] is None or m100[i] is None else
                                               1 if r[i] < lim and c[i] > m100[i] else -1 if r[i] > 100 - lim and c[i] < m100[i] else 0
                                               for i in range(len(c))]
    s = [0] * len(c)                                              # 4. Bollinger: volta para dentro da banda
    for i in range(21, len(c)):
        w = c[i - 19:i + 1]
        m = sum(w) / 20
        dp = math.sqrt(sum((x - m) ** 2 for x in w) / 20)
        wa = c[i - 20:i]
        ma = sum(wa) / 20
        dpa = math.sqrt(sum((x - ma) ** 2 for x in wa) / 20)
        if c[i - 1] < ma - 2 * dpa and c[i] > m - 2 * dp:
            s[i] = 1
        elif c[i - 1] > ma + 2 * dpa and c[i] < m + 2 * dp:
            s[i] = -1
    S["Bollinger volta"] = s
    s = [0] * len(c)                                              # 5. recuo do Velez (H104)
    for i in range(203, len(c)):
        if None in (m20[i], m20[i - 3], m200[i], a[i]):
            continue
        if m20[i] < m200[i] and m20[i] < m20[i - 3] and sum(v[k][4] > v[k][1] for k in (i - 3, i - 2, i - 1)) >= 2 \
                and max(h[i], h[i - 1]) >= m20[i] - 0.25 * a[i] and c[i] < lo[i - 1]:
            s[i] = -1
        elif m20[i] > m200[i] and m20[i] > m20[i - 3] and sum(v[k][4] < v[k][1] for k in (i - 3, i - 2, i - 1)) >= 2 \
                and min(lo[i], lo[i - 1]) <= m20[i] + 0.25 * a[i] and c[i] > h[i - 1]:
            s[i] = 1
    S["Velez recuo"] = s
    return S, a


def simular(v, a, s, st, al, ini, fim):
    """Operações (t, retorno líquido, retorno da moeda ao ar) entre as velas ini e fim; uma por vez; entra na abertura seguinte."""
    out, i = [], ini
    while i < fim - 1:
        if not s[i] or a[i] is None:
            i += 1
            continue
        lado, px = s[i], v[i + 1][1]
        stp, alv = st * a[i] / px, st * al * a[i] / px
        k_fim = min(fim - 1, i + PRAZO)
        r = None
        def res(ld):
            for k in range(i + 1, k_fim + 1):
                _, o, h, l, c = v[k]
                if ld == 1:
                    if l <= px * (1 - stp):
                        return -stp, k
                    if h >= px * (1 + alv):
                        return alv, k
                else:
                    if h >= px * (1 + stp):
                        return -stp, k
                    if l <= px * (1 - alv):
                        return alv, k
            c = v[k_fim][4]
            return ld * (c - px) / px, k_fim
        r, k = res(lado)
        ao_ar = (res(1)[0] + res(-1)[0]) / 2
        out.append((v[i][0], r - CUSTO, ao_ar - CUSTO))
        i = k + 1
    return out


def stats(op):
    xs = [r for _, r, _ in op]
    n = len(xs)
    if n < 2:
        return {"n": n}
    m = sum(xs) / n
    pd_ = defaultdict(list)
    for t, r, _ in op:
        pd_[t // 86400].append(r)
    dias = [sum(x) / len(x) for _, x in sorted(pd_.items())]
    md = sum(dias) / len(dias)
    dpd = math.sqrt(sum((x - md) ** 2 for x in dias) / (len(dias) - 1)) if len(dias) > 1 else 0
    h = n // 2
    return {"n": n, "media_pct": round(m * 100, 4), "acerto_pct": round(100 * sum(x > 0 for x in xs) / n, 1),
            "t_dia": round(md / (dpd / math.sqrt(len(dias))), 2) if dpd else None, "dias": len(dias),
            "metade1_pct": round(100 * sum(xs[:h]) / h, 4), "metade2_pct": round(100 * sum(xs[h:]) / (n - h), 4),
            "ao_ar_pct": round(100 * sum(a for *_, a in op) / n, 4)}


def main():
    todas, cands = [], []
    for iv in ("5m", "15m"):
        v = velas(iv)
        corte_t = v[0][0] + DIAS_ESCOLHA * 86400
        corte = next(i for i, x in enumerate(v) if x[0] >= corte_t)
        S, a = sinais(v)
        for nome, s in S.items():
            for st in STOPS:
                for al in ALVOS:
                    e = stats(simular(v, a, s, st, al, 210, corte))
                    reg = {"tempo": iv, "regra": nome, "stop_atr": st, "alvo_x": al, "escolha": e}
                    todas.append(reg)
                    if e.get("n", 0) >= 60 and (e.get("metade1_pct") or -1) > 0 and (e.get("metade2_pct") or -1) > 0:
                        cands.append((reg, v, a, s, corte))
    todas.sort(key=lambda r: -(r["escolha"].get("t_dia") or -99))
    out = {"regras_testadas": len(todas), "candidatas_escolha": len(cands), "top10_escolha": todas[:10]}
    if cands:
        reg, v, a, s, corte = max(cands, key=lambda x: x[0]["escolha"].get("t_dia") or -99)
        val = stats(simular(v, a, s, reg["stop_atr"], reg["alvo_x"], corte, len(v)))
        reg["validacao"] = val
        reg["passa"] = bool(val.get("n", 0) >= 20 and (val.get("media_pct") or -1) > 0 and (val.get("t_dia") or 0) >= 2
                            and (val.get("media_pct") or -1) > (val.get("ao_ar_pct") or 0))
        out["escolhida"] = reg
    else:
        out["escolhida"] = None
    out["passa"] = bool(out["escolhida"] and out["escolhida"]["passa"])
    print(json.dumps(out, ensure_ascii=False, indent=1))
    SAIDA.parent.mkdir(parents=True, exist_ok=True)
    SAIDA.write_text(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
