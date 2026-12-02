"""H112 (02/12/2026): ficar do lado que recebe a taxa de financiamento extrema ganha do acaso? Pré-registro em lab/PROTOCOLO_LAB.md.
Uso: python3 -m lab.h112_funding → dados/lab/h112_funding.json"""
import json
import math
import random
import time
import urllib.request
from collections import defaultdict
from pathlib import Path

SAIDA = Path(__file__).resolve().parent.parent / "dados" / "lab" / "h112_funding.json"
API = "https://open-api.bingx.com/openApi/swap"
CUSTO = 0.0012
LIMIARES = (0.0003, 0.0005, 0.0010)


def _get(url):
    for k in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=20) as r:
                return json.load(r)
        except Exception:
            time.sleep(2 * (k + 1))
    return {}


def universo(n=30):
    t = _get(f"{API}/v2/quote/ticker").get("data") or []
    t = [x for x in t if x.get("symbol", "").endswith("-USDT") and not x["symbol"].startswith(("NC", "USDC"))]
    t.sort(key=lambda x: -float(x.get("quoteVolume") or 0))
    return [x["symbol"] for x in t[:n]]


def historico(sym):
    d = _get(f"{API}/v2/quote/fundingRate?symbol={sym}&limit=1000").get("data") or []
    return sorted(((int(x["fundingTime"]) // 1000, float(x["fundingRate"]), float(x["markPrice"])) for x in d if x.get("markPrice")), key=lambda x: x[0])


def operacoes(hist, L):
    ops = []
    for (t0, f0, p0), (t1, f1, p1) in zip(hist, hist[1:]):
        if abs(f0) >= L and p0 > 0 and 0 < t1 - t0 <= 9 * 3600:
            s = 1 if f0 > 0 else -1
            ops.append((t0, -s * (p1 / p0 - 1) + s * f1 - CUSTO, (p1 / p0 - 1), f1))
    return ops


def stats(op):
    xs = [r for _, r, *_ in sorted(op)]
    n = len(xs)
    if n < 2:
        return {"n": n, "passa": False}
    m = sum(xs) / n
    pd_ = defaultdict(list)
    for t, r, *_ in op:
        pd_[t // 86400].append(r)
    dias = [sum(v) / len(v) for _, v in sorted(pd_.items())]
    md = sum(dias) / len(dias)
    dp = math.sqrt(sum((x - md) ** 2 for x in dias) / (len(dias) - 1)) if len(dias) > 1 else 0
    h = n // 2
    return {"n": n, "dias": len(dias), "media_pct": round(100 * m, 4), "acerto_pct": round(100 * sum(x > 0 for x in xs) / n, 1),
            "t_dia": round(md / (dp / math.sqrt(len(dias))), 2) if dp else None,
            "metade1_pct": round(100 * sum(xs[:h]) / h, 4), "metade2_pct": round(100 * sum(xs[h:]) / (n - h), 4)}


def acaso(op, sorteios=200, semente=11):
    rnd, medias = random.Random(semente), []
    for _ in range(sorteios):
        rs = []
        for _, _, ret, f1 in op:
            s = rnd.choice((1, -1))
            rs.append(-s * ret + s * f1 - CUSTO)
        medias.append(sum(rs) / len(rs))
    m = sum(medias) / len(medias)
    dp = math.sqrt(sum((x - m) ** 2 for x in medias) / (len(medias) - 1))
    return round(100 * m, 4), round(100 * dp, 4)


def main():
    syms = universo()
    dados = {}
    for s in syms:
        h = historico(s)
        if len(h) > 50:
            dados[s] = h
        time.sleep(0.3)
    out = {"pares": list(dados), "liquidacoes": sum(len(h) for h in dados.values()),
           "de": time.strftime("%Y-%m-%d", time.gmtime(min(h[0][0] for h in dados.values()))), "limiares": {}}
    for L in LIMIARES:
        op = [o for h in dados.values() for o in operacoes(h, L)]
        s = stats(op)
        if op:
            s["acaso_media_pct"], s["acaso_dp_pct"] = acaso(op)
            s["z_contra_acaso"] = round((s["media_pct"] - s["acaso_media_pct"]) / (s["acaso_dp_pct"] or 1), 2)
        s["passa"] = bool(s["n"] >= 40 and s.get("media_pct", -1) > 0 and (s.get("t_dia") or 0) >= 2.6 and s.get("metade1_pct", -1) > 0
                          and s.get("metade2_pct", -1) > 0 and s.get("media_pct", -1) > s.get("acaso_media_pct", 0))
        out["limiares"][f"{100 * L:.2f}%"] = s
        print(f"L {100 * L:.2f}%:", s, flush=True)
    out["passa"] = [k for k, v in out["limiares"].items() if v["passa"]]
    SAIDA.write_text(json.dumps(out, ensure_ascii=False, indent=1))
    print("PASSA:", out["passa"])


if __name__ == "__main__":
    main()
