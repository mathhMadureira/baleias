"""H100 (01/12/2026): a entrada principal da mesa com as barreiras afrouxadas, nas velas de 15 min.
Pré-registro em lab/PROTOCOLO_LAB.md (H100). Só as barreiras que saem das velas; força, livro e 5 min ficam de fora (sem histórico).
Uso: python3 -m lab.h100_barreiras → dados/lab/h100_barreiras.json"""
import bisect
import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "mesa"))
sys.path.insert(0, str(RAIZ))
import checagem as K  # noqa: E402
import velez as V  # noqa: E402
from lab import h91_velez as H91  # noqa: E402
from lab.h98_independencia import agrupado, stats  # noqa: E402

SAIDA = RAIZ / "dados" / "lab" / "h100_barreiras.json"
CUSTO, PRAZO, SEPARA = 0.0012, 16, 4 * 3600
JAN = 300


def barreiras(v15, i, lado, est1h):
    """As barreiras da checagem que dá para refazer com velas de 15 min (mesmo texto da checagem.py)."""
    w = [x[1:] for x in v15[i - JAN + 1:i + 1]]                  # [o,h,l,c,vol] como a checagem
    c, a = w[-1][3], K.atr(w)
    e20 = K.ema([x[3] for x in w], 20)
    nv = K.niveis(w[-120:])
    sup = max((n for n in nv if n[2] == "sup"), key=lambda n: n[0], default=None)
    res = min((n for n in nv if n[2] == "res"), key=lambda n: n[0], default=None)
    rv = K.reversao(w)
    b = []
    if lado == "venda":
        if sup and (c - sup[0]) / a < 1.0:
            b.append("suporte")
        if any(s == "compra" for _, s in rv):
            b.append("reversão de alta")
        if not c < e20:
            b.append("acima da MME20")
        if est1h == "alta":
            b.append("1 h em alta")
    else:
        if res and (res[0] - c) / a < 1.0:
            b.append("resistência")
        if any(s == "venda" for _, s in rv):
            b.append("reversão de baixa")
        if not c > e20:
            b.append("abaixo da MME20")
        if est1h == "baixa":
            b.append("1 h em baixa")
    return b, a


def simular(v15, i, lado, a):
    """Entra na abertura da vela i+1; stop max(0,5%, 1,2 ATR), alvo 2× o stop, 16 velas; stop e alvo na mesma vela = stop."""
    if i + 1 >= len(v15):
        return None
    px = v15[i + 1][1]
    stop = max(0.005, 1.2 * a / px)
    alvo = 2 * stop
    fim = min(len(v15) - 1, i + PRAZO)
    if fim <= i + 1:
        return None
    for k in range(i + 1, fim + 1):
        _, o, h, l, c, _ = v15[k]
        if lado == "compra":
            if l <= px * (1 - stop):
                return -stop - CUSTO
            if h >= px * (1 + alvo):
                return alvo - CUSTO
        else:
            if h >= px * (1 + stop):
                return -stop - CUSTO
            if l <= px * (1 - alvo):
                return alvo - CUSTO
    c = v15[fim][4]
    return ((c - px) / px if lado == "compra" else (px - c) / px) - CUSTO


def sinais(moeda):
    v15, v1h = H91.velas(moeda, "15m"), H91.velas(moeda, "1h")
    t1h = [x[0] for x in v1h]
    out = []
    for i in range(JAN, len(v15) - 1):
        r = V.leitura_v2(v15[i - JAN + 1:i + 1])
        if not r or r["estado"] == "largo" or not r["local"]:
            continue
        for lado in ("compra", "venda"):
            if not any(s == lado for _, s in r["eventos"]):
                continue
            cont = r["maximas_seguidas"] if lado == "compra" else r["minimas_seguidas"]
            if cont >= 3:
                continue
            j = bisect.bisect_right(t1h, v15[i][0] + 900 - 3600) - 1   # última vela de 1 h FECHADA até o fim desta vela de 15 min
            est1h = V.leitura(v1h[max(0, j - JAN + 1):j + 1])[0] if j >= 210 else None
            b, a = barreiras(v15, i, lado, est1h)
            out.append({"t": v15[i][0], "moeda": moeda, "lado": lado, "n_barreiras": len(b), "barreiras": b, "i": i, "a": a, "v": v15})
    return out


def main():
    moedas = json.loads(H91.MOEDAS_H90.read_text())["moedas"]
    todos = []
    for m in moedas:
        try:
            s = sinais(m)
        except Exception as ex:
            print(m, "falhou", type(ex).__name__, ex, flush=True)
            continue
        print(m, len(s), "sinais brutos", flush=True)
        todos += s
    out = {"moedas": len(moedas), "sinais_brutos": len(todos)}
    for nome, lim in (("A 0 barreiras", 0), ("B até 1 barreira", 1), ("C ignora barreiras", 99)):
        ult, pares = {}, []
        for s in sorted((s for s in todos if s["n_barreiras"] <= lim), key=lambda s: s["t"]):
            if s["t"] - ult.get(s["moeda"], -1e18) < SEPARA:
                continue
            r = simular(s["v"], s["i"], s["lado"], s["a"])
            if r is None:
                continue
            ult[s["moeda"]] = s["t"]
            pares.append((s["t"], r))
        xs = [x for _, x in pares]
        h = len(xs) // 2
        d = agrupado(pares, 86400)
        passa = bool(len(xs) >= 60 and (stats(xs).get("media_pct") or -1) > 0 and (d.get("t") or 0) >= 2.4
                     and (d.get("metade1_pct") or -1) > 0 and (d.get("metade2_pct") or -1) > 0)
        out[nome] = {"por_sinal": {**stats(xs), "acerto_pct": round(100 * sum(x > 0 for x in xs) / len(xs), 1) if xs else None,
                                   "metade1_pct": stats(xs[:h]).get("media_pct"), "metade2_pct": stats(xs[h:]).get("media_pct")},
                     "por_dia": d, "sinais_por_dia": round(len(xs) / max(1, len({int(t // 86400) for t, _ in pares})), 2), "passa": passa}
        print(nome, json.dumps(out[nome], ensure_ascii=False), flush=True)
    from collections import Counter
    out["barreiras_mais_comuns"] = Counter(b for s in todos for b in s["barreiras"]).most_common()
    out["dist_n_barreiras"] = Counter(s["n_barreiras"] for s in todos).most_common()
    SAIDA.parent.mkdir(parents=True, exist_ok=True)
    SAIDA.write_text(json.dumps(out, ensure_ascii=False, indent=1))
    print(json.dumps({k: out[k] for k in ("sinais_brutos", "barreiras_mais_comuns", "dist_n_barreiras")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
