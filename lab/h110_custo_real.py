"""H110 (01/12/2026): famílias no ouro com o CUSTO REAL da BingX TradFi (0,02% maker / 0,05% taker) e entrada por ordem limitada.
Pré-registro em lab/PROTOCOLO_LAB.md (H110). Uso: python3 -m lab.h110_custo_real → dados/lab/h110_custo_real.json"""
import json
import math
import time
import urllib.request
from collections import defaultdict
from pathlib import Path

SAIDA = Path(__file__).resolve().parent.parent / "dados" / "lab" / "h110_custo_real.json"
URL = "https://query1.finance.yahoo.com/v8/finance/chart/GC%3DF?interval={iv}&range={rg}"
MAKER, TAKER, ESCORREGA = 0.0002, 0.0005, 0.0001          # artigo oficial BingX TradFi, usuário comum; escorregão de ordem a mercado
CUSTO_A = 2 * TAKER + ESCORREGA                           # 0,11%: entra e sai a mercado (como a mesa faz hoje)
VALIDADE_LIMITADA = 3                                     # a ordem limitada vale 3 velas; não encheu = não opera


def velas(iv, rg):
    d = json.load(urllib.request.urlopen(urllib.request.Request(URL.format(iv=iv, rg=rg), headers={"User-Agent": "Mozilla/5.0"}), timeout=30))["chart"]["result"][0]
    q = d["indicators"]["quote"][0]
    return [(t, o, h, l, c) for t, o, h, l, c in zip(d["timestamp"], q["open"], q["high"], q["low"], q["close"]) if None not in (o, h, l, c)]


def para_4h(v1):
    g = defaultdict(list)
    for x in v1:
        g[x[0] // 14400].append(x)
    return [(k * 14400, xs[0][1], max(x[2] for x in xs), min(x[3] for x in xs), xs[-1][4]) for k, xs in sorted(g.items()) if len(xs) >= 3]


def ema(c, n):
    a, e, out = 2 / (n + 1), c[0], []
    for x in c:
        e = a * x + (1 - a) * e
        out.append(e)
    return out


def sma(c, n, i):
    return sum(c[i - n + 1:i + 1]) / n


def atr(v, i, n=14):
    return sum(max(v[k][2] - v[k][3], abs(v[k][2] - v[k - 1][4]), abs(v[k][3] - v[k - 1][4])) for k in range(i - n + 1, i + 1)) / n


def rsi(c, n):
    out, g, p = [None] * len(c), 0.0, 0.0
    for i in range(1, len(c)):
        d = c[i] - c[i - 1]
        up, dn = max(d, 0), max(-d, 0)
        if i <= n:
            g += up / n; p += dn / n
        else:
            g = (g * (n - 1) + up) / n; p = (p * (n - 1) + dn) / n
        if i >= n:
            out[i] = 100 if p == 0 else 100 - 100 / (1 + g / p)
    return out


# ---- regras: cada uma devolve, por vela i, None ou (lado ±1, stop_px, alvo_px ou None, prazo em velas)
def r_orb_ny(v):
    def f(i):
        t, o, h, l, c = v[i]
        g = time.gmtime(t)
        if g.tm_hour * 60 + g.tm_min != 13 * 60 + 30 or c == o:
            return None
        lado = 1 if c > o else -1
        fim = next((k for k in range(i + 1, min(len(v), i + 100)) if time.gmtime(v[k][0]).tm_hour >= 20 or v[k][0] // 86400 != t // 86400), i + 78)
        return lado, (l if lado == 1 else h), None, max(1, fim - i)
    return f


def r_velez(v):
    c = [x[4] for x in v]
    def f(i):
        if i < 210:
            return None
        m20, m20a, m200, a = sma(c, 20, i), sma(c, 20, i - 3), sma(c, 200, i), atr(v, i)
        _, o, h, l, cl = v[i]
        pv = v[i - 1]
        if m20 < m200 and m20 < m20a and sum(v[k][4] > v[k][1] for k in (i - 3, i - 2, i - 1)) >= 2 and max(h, pv[2]) >= m20 - 0.25 * a and cl < pv[3]:
            st = max(x[2] for x in v[i - 2:i + 1]) + 0.1 * a
            return -1, st, cl - 2 * (st - cl), 16
        if m20 > m200 and m20 > m20a and sum(v[k][4] < v[k][1] for k in (i - 3, i - 2, i - 1)) >= 2 and min(l, pv[3]) <= m20 + 0.25 * a and cl > pv[2]:
            st = min(x[3] for x in v[i - 2:i + 1]) - 0.1 * a
            return 1, st, cl + 2 * (cl - st), 16
        return None
    return f


def r_ema(v, rapida, lenta, k_stop, k_alvo, prazo):
    c = [x[4] for x in v]
    er, el = ema(c, rapida), ema(c, lenta)
    def f(i):
        if i < lenta + 15:
            return None
        if er[i] > el[i] and er[i - 1] <= el[i - 1]:
            lado = 1
        elif er[i] < el[i] and er[i - 1] >= el[i - 1]:
            lado = -1
        else:
            return None
        a, cl = atr(v, i), c[i]
        return lado, cl - lado * k_stop * a, cl + lado * k_alvo * a, prazo
    return f


def r_rsi3(v):
    c = [x[4] for x in v]
    r = rsi(c, 3)
    def f(i):
        if i < 20 or r[i] is None:
            return None
        lado = 1 if r[i] < 15 else -1 if r[i] > 85 else 0
        if not lado:
            return None
        a, cl = atr(v, i), c[i]
        return lado, cl - lado * 1.5 * a, cl + lado * 3.0 * a, 48
    return f


def r_donchian(v, n, k_stop, k_alvo, prazo):
    c = [x[4] for x in v]
    def f(i):
        if i < n + 15:
            return None
        hi, lo = max(x[2] for x in v[i - n:i]), min(x[3] for x in v[i - n:i])
        lado = 1 if c[i] > hi else -1 if c[i] < lo else 0
        if not lado:
            return None
        a = atr(v, i)
        return lado, c[i] - lado * k_stop * a, c[i] + lado * k_alvo * a, prazo
    return f


def correr(v, i0, lado, stop_px, alvo_px, prazo, px):
    """Do índice i0 em diante: (retorno bruto, como saiu, índice final). Stop e alvo na mesma vela = stop."""
    fim = min(len(v) - 1, i0 + prazo)
    for k in range(i0, fim + 1):
        _, o, h, l, c = v[k]
        if (lado == 1 and l <= stop_px) or (lado == -1 and h >= stop_px):
            return lado * (stop_px - px) / px, "stop", k
        if alvo_px is not None and ((lado == 1 and h >= alvo_px) or (lado == -1 and l <= alvo_px)):
            return lado * (alvo_px - px) / px, "alvo", k
    return lado * (v[fim][4] - px) / px, "prazo", fim


def simular(v, regra, modelo):
    op, i = [], 0
    while i < len(v) - 2:
        s = regra(i)
        if not s:
            i += 1
            continue
        lado, stop_px, alvo_px, prazo = s
        if modelo == "A":
            px = v[i + 1][1]
            if (lado == 1 and stop_px >= px) or (lado == -1 and stop_px <= px):
                i += 1
                continue
            r, como, k = correr(v, i + 1, lado, stop_px, alvo_px, prazo, px)
            op.append((v[i][0], r - CUSTO_A))
            i = k + 1
            continue
        lim = v[i][4]                                          # modelo B: ordem limitada no fechamento da vela do sinal
        k_fill = next((k for k in range(i + 1, min(len(v), i + 1 + VALIDADE_LIMITADA))
                       if (lado == 1 and v[k][3] < lim) or (lado == -1 and v[k][2] > lim)), None)
        if k_fill is None or (lado == 1 and stop_px >= lim) or (lado == -1 and stop_px <= lim):
            i += 1
            continue
        r, como, k = correr(v, k_fill, lado, stop_px, alvo_px, prazo, lim)
        custo = MAKER + (MAKER if como == "alvo" else TAKER + ESCORREGA)
        op.append((v[i][0], r - custo))
        i = k + 1
    return op


def stats(op):
    xs = [r for _, r in op]
    n = len(xs)
    if n < 2:
        return {"n": n, "passa": False}
    m = sum(xs) / n
    pd_ = defaultdict(list)
    for t, r in op:
        pd_[t // 86400].append(r)
    dias = [sum(x) / len(x) for _, x in sorted(pd_.items())]
    md = sum(dias) / len(dias)
    dpd = math.sqrt(sum((x - md) ** 2 for x in dias) / (len(dias) - 1)) if len(dias) > 1 else 0
    h = n // 2
    s = {"n": n, "media_pct": round(100 * m, 4), "acerto_pct": round(100 * sum(x > 0 for x in xs) / n, 1),
         "t_dia": round(md / (dpd / math.sqrt(len(dias))), 2) if dpd else None,
         "metade1_pct": round(100 * sum(xs[:h]) / h, 4), "metade2_pct": round(100 * sum(xs[h:]) / (n - h), 4)}
    s["passa"] = bool(n >= 40 and m > 0 and (s["t_dia"] or 0) >= 2.6 and s["metade1_pct"] > 0 and s["metade2_pct"] > 0)
    return s


def main():
    v5, v15, v1 = velas("5m", "60d"), velas("15m", "60d"), velas("1h", "730d")
    v4 = para_4h(v1)
    regras = {"ORB Nova York (5 min)": (v5, r_orb_ny(v5)), "Recuo do Velez (15 min)": (v15, r_velez(v15)),
              "EMA 13×55 (15 min)": (v15, r_ema(v15, 13, 55, 1.5, 3.0, 16)), "RSI3 15/85 (5 min)": (v5, r_rsi3(v5)),
              "EMA 20×50 (1 h)": (v1, r_ema(v1, 20, 50, 2.0, 3.0, 24)), "EMA 20×50 (4 h)": (v4, r_ema(v4, 20, 50, 2.0, 3.0, 48)),
              "Donchian 20 (4 h)": (v4, r_donchian(v4, 20, 2.0, 4.0, 48))}
    out = {"velas": {"5m": len(v5), "15m": len(v15), "1h": len(v1), "4h": len(v4)}, "custo_A_pct": 100 * CUSTO_A, "regras": {}}
    for nome, (v, f) in regras.items():
        out["regras"][nome] = {"A mercado": stats(simular(v, f, "A")), "B ordem limitada": stats(simular(v, f, "B"))}
        a, b = out["regras"][nome]["A mercado"], out["regras"][nome]["B ordem limitada"]
        print(f"{nome:28s} A: n {a['n']:4d} {a.get('media_pct')}% t {a.get('t_dia')} | B: n {b['n']:4d} {b.get('media_pct')}% t {b.get('t_dia')} "
              f"metades {b.get('metade1_pct')}/{b.get('metade2_pct')} passa {b['passa']}", flush=True)
    out["passa"] = [n for n, x in out["regras"].items() if x["B ordem limitada"]["passa"]]
    SAIDA.write_text(json.dumps(out, ensure_ascii=False, indent=1))
    print("PASSA:", out["passa"])


if __name__ == "__main__":
    main()
