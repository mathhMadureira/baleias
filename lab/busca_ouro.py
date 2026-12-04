"""H115 (04/12/2026): ciclo testar → escolher → confirmar no COFRE, no ouro de 1 h. Pré-registro em lab/PROTOCOLO_LAB.md.
Uso: python3 -m lab.busca_ouro → dados/lab/busca_ouro.json (+ dados/lab/cofre_ouro.json guarda até onde o cofre já foi gasto)"""
import json
import math
import time
import urllib.request
from collections import defaultdict
from pathlib import Path

PASTA = Path(__file__).resolve().parent.parent / "dados" / "lab"
SAIDA, COFRE = PASTA / "busca_ouro.json", PASTA / "cofre_ouro.json"
URL = "https://query1.finance.yahoo.com/v8/finance/chart/GC%3DF?interval=1h&range=730d"
CUSTO = 0.0008
SAIDAS = [(ks, ka, pz) for ks in (1.0, 2.0, 3.0) for ka in (1.0, 2.0, 3.0, 5.0) for pz in (8, 24, 72)]


def velas():
    d = json.load(urllib.request.urlopen(urllib.request.Request(URL, headers={"User-Agent": "Mozilla/5.0"}), timeout=60))["chart"]["result"][0]
    q = d["indicators"]["quote"][0]
    return [(t, o, h, l, c) for t, o, h, l, c in zip(d["timestamp"], q["open"], q["high"], q["low"], q["close"]) if None not in (o, h, l, c)]


def ema(c, n):
    a, e, out = 2 / (n + 1), c[0], []
    for x in c:
        e = a * x + (1 - a) * e
        out.append(e)
    return out


def rsi(c, n):
    out, g, p = [50.0] * len(c), 0.0, 0.0
    for i in range(1, len(c)):
        d = c[i] - c[i - 1]
        up, dn = max(d, 0), max(-d, 0)
        g, p = (g * (n - 1) + up) / n, (p * (n - 1) + dn) / n
        out[i] = 100 if p == 0 else 100 - 100 / (1 + g / p)
    return out


def atr(v, n=14):
    out, a = [0.0] * len(v), 0.0
    for i in range(1, len(v)):
        tr = max(v[i][2] - v[i][3], abs(v[i][2] - v[i - 1][4]), abs(v[i][3] - v[i - 1][4]))
        a = tr if i == 1 else (a * (n - 1) + tr) / n
        out[i] = a
    return out


def sinais(v):
    """{nome: [lado por vela (+1, −1, 0)], ...} — sinal no fechamento da vela i, entrada na abertura da i+1."""
    c = [x[4] for x in v]
    N, S = len(v), {}
    for f in (5, 8, 13, 20):
        ef = ema(c, f)
        for s in (21, 34, 55, 100, 200):
            if s <= f:
                continue
            es = ema(c, s)
            x = [0] * N
            for i in range(1, N):
                if ef[i] > es[i] and ef[i - 1] <= es[i - 1]:
                    x[i] = 1
                elif ef[i] < es[i] and ef[i - 1] >= es[i - 1]:
                    x[i] = -1
            S[f"EMA {f}×{s}"] = x
            S[f"EMA {f}×{s} contra"] = [-y for y in x]
    for n in (10, 20, 40, 80):
        x = [0] * N
        for i in range(n, N):
            hi, lo = max(v[k][2] for k in range(i - n, i)), min(v[k][3] for k in range(i - n, i))
            x[i] = 1 if c[i] > hi else -1 if c[i] < lo else 0
        S[f"Donchian {n}"] = x
        S[f"Donchian {n} contra"] = [-y for y in x]
    for n in (2, 3, 5, 14):
        r = rsi(c, n)
        for lo in (10, 20, 30):
            S[f"RSI{n} {lo}/{100 - lo}"] = [1 if r[i] < lo else -1 if r[i] > 100 - lo else 0 for i in range(N)]
    for n in (20, 50):
        for z0 in (2.0, 2.5):
            x = [0] * N
            for i in range(n, N):
                w = c[i - n + 1:i + 1]
                m = sum(w) / n
                dp = math.sqrt(sum((y - m) ** 2 for y in w) / n) or 1
                z = (c[i] - m) / dp
                x[i] = -1 if z > z0 else 1 if z < -z0 else 0
            S[f"Bollinger {n} z{z0}"] = x
    return S


def simular(v, a, sinal, ks, ka, pz, i0, i1):
    ops, i = [], i0
    while i < i1 - 1:
        lado = sinal[i]
        if not lado or a[i] <= 0:
            i += 1
            continue
        px = v[i + 1][1]
        st, al = px - lado * ks * a[i], px + lado * ka * a[i]
        fim, r, k = min(i1 - 1, i + 1 + pz), None, i + 1
        for k in range(i + 1, fim + 1):
            _, o, h, l, cl = v[k]
            if (lado == 1 and l <= st) or (lado == -1 and h >= st):
                r = lado * (st - px) / px
                break
            if (lado == 1 and h >= al) or (lado == -1 and l <= al):
                r = lado * (al - px) / px
                break
        if r is None:
            r = lado * (v[fim][4] - px) / px
            k = fim
        ops.append((v[i][0], r - CUSTO))
        i = k + 1
    return ops


def hora(v, h, lado, pz, i0, i1):
    ops, i = [], i0
    while i < i1 - pz - 1:
        if time.gmtime(v[i][0]).tm_hour == h:
            px = v[i + 1][1]
            ops.append((v[i][0], lado * (v[i + pz][4] - px) / px - CUSTO))
            i += pz
        i += 1
    return ops


def stats(op):
    xs = [r for _, r in op]
    n = len(xs)
    if n < 2:
        return {"n": n, "media_pct": None, "t_dia": None}
    pd_ = defaultdict(list)
    for t, r in op:
        pd_[t // 86400].append(r)
    dias = [sum(x) / len(x) for x in pd_.values()]
    md = sum(dias) / len(dias)
    dp = math.sqrt(sum((x - md) ** 2 for x in dias) / (len(dias) - 1)) if len(dias) > 1 else 0
    return {"n": n, "media_pct": round(100 * sum(xs) / n, 4), "acerto_pct": round(100 * sum(x > 0 for x in xs) / n, 1),
            "t_dia": round(md / (dp / math.sqrt(len(dias))), 2) if dp else None}


def main():
    v = velas()
    a = atr(v)
    N = len(v)
    cofre_ini = int(N * 0.8)
    gasto = json.loads(COFRE.read_text()).get("gasto_ate", 0) if COFRE.exists() else 0
    if gasto and v[cofre_ini][0] <= gasto:
        novo = next((i for i in range(N) if v[i][0] > gasto), N)
        if N - novo < 200:
            print(f"COFRE GASTO até {time.strftime('%Y-%m-%d', time.gmtime(gasto))}: faltam velas novas ({N - novo}); espere dados novos.")
            return
        cofre_ini = novo
    b1, b2 = int(cofre_ini * 0.75), cofre_ini
    S = sinais(v)
    cand = []
    for nome, sg in S.items():
        for ks, ka, pz in SAIDAS:
            st = stats(simular(v, a, sg, ks, ka, pz, 200, b1))
            if st["n"] >= 40 and (st["media_pct"] or 0) > 0:
                cand.append((st["t_dia"] or 0, f"{nome} | stop {ks} ATR, alvo {ka} ATR, prazo {pz} h", ("regra", nome, ks, ka, pz), st))
    for h in range(24):
        for lado in (1, -1):
            for pz in (1, 2, 4, 8):
                st = stats(hora(v, h, lado, pz, 200, b1))
                if st["n"] >= 40 and (st["media_pct"] or 0) > 0:
                    cand.append((st["t_dia"] or 0, f"hora {h:02d} UTC {'compra' if lado == 1 else 'venda'}, sai em {pz} h", ("hora", h, lado, pz), st))
    testadas = len(S) * len(SAIDAS) + 24 * 2 * 4
    cand.sort(key=lambda x: -x[0])
    top = cand[:20]

    def rodar(spec, i0, i1):
        if spec[0] == "regra":
            _, nome, ks, ka, pz = spec
            return stats(simular(v, a, S[nome], ks, ka, pz, i0, i1))
        _, h, lado, pz = spec
        return stats(hora(v, h, lado, pz, i0, i1))
    escolha = []
    for t, desc, spec, st in top:
        sv = rodar(spec, b1, b2)
        escolha.append({"regra": desc, "busca": st, "escolha": sv})
    vivos = [e for e, (_, _, spec, _) in zip(escolha, top) if (e["escolha"]["media_pct"] or -1) > 0 and (e["escolha"]["t_dia"] or 0) >= 1.5][:3]
    specs = {d: s for _, d, s, _ in top}
    for e in vivos:
        e["cofre"] = rodar(specs[e["regra"]], b2, N)
        c = e["cofre"]
        e["passa"] = bool(c["n"] >= 20 and (c["media_pct"] or -1) > 0 and (c["t_dia"] or 0) >= 2)
    if vivos:
        COFRE.write_text(json.dumps({"gasto_ate": v[-1][0], "quando": time.time()}))
    dt = lambda i: time.strftime("%Y-%m-%d", time.gmtime(v[min(i, N - 1)][0]))
    out = {"variacoes_testadas": testadas, "positivas_na_busca": len(cand), "periodos": {"busca": [dt(200), dt(b1)], "escolha": [dt(b1), dt(b2)], "cofre": [dt(b2), dt(N - 1)]},
           "custo_pct": 100 * CUSTO, "top20": escolha, "foram_ao_cofre": vivos, "passa": [e["regra"] for e in vivos if e.get("passa")]}
    SAIDA.write_text(json.dumps(out, ensure_ascii=False, indent=1))
    print(json.dumps({k: out[k] for k in ("variacoes_testadas", "positivas_na_busca", "periodos", "passa")}, ensure_ascii=False))
    for e in escolha:
        print(f"{e['regra'][:70]:70s} busca {e['busca']['media_pct']}% t {e['busca']['t_dia']} | escolha {e['escolha']['media_pct']}% t {e['escolha']['t_dia']} n {e['escolha']['n']}")
    for e in vivos:
        print("COFRE", e["regra"], e["cofre"], "PASSA" if e["passa"] else "não passa")


if __name__ == "__main__":
    main()
