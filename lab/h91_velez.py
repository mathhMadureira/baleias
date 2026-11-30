"""H91 (30/11/2026): Velez completo — PBS/PSS e CBS (plano Pristine/T3), os 4 eventos com local (aulas do canal oficial),
Lei 4, regra dos 50%, e as afirmações de follow-through dele. Pré-registro em lab/PROTOCOLO_LAB.md (H91); nada aqui muda depois
de ver o resultado. Uso: python3 -m lab.h91_velez → dados/lab/h91_velez.json"""
import json
import math
import sys
import time
import urllib.request
from collections import defaultdict
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "mesa"))
from velez import sma, _atr, _rng  # noqa: E402

O, H, L, C = 1, 2, 3, 4
SAIDA = RAIZ / "dados" / "lab" / "h91_velez.json"
MOEDAS_H90 = RAIZ / "dados" / "lab" / "h90_velez.json"
CACHE = Path("/tmp/h91_velas")
URL = "https://open-api.bingx.com/openApi/swap/v3/quote/klines?symbol={s}-USDT&interval={i}&limit=1000"
PLANO = {"5m": 3, "15m": 3, "1h": 1}
CUSTO = 0.0012


def velas(moeda, iv):
    CACHE.mkdir(exist_ok=True)
    arq = CACHE / f"{moeda}_{iv}.json"
    if arq.exists() and time.time() - arq.stat().st_mtime < 6 * 3600:
        return json.loads(arq.read_text())
    out, fim = {}, None
    for _ in range(PLANO[iv]):
        u = URL.format(s=moeda, i=iv) + (f"&endTime={fim}" if fim else "")
        d = json.load(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=20)).get("data") or []
        if not d:
            break
        for x in d:
            out[int(x["time"]) // 1000] = [int(x["time"]) // 1000, float(x["open"]), float(x["high"]), float(x["low"]), float(x["close"]), float(x["volume"])]
        fim = min(int(x["time"]) for x in d) - 1
    v = [out[k] for k in sorted(out)][:-1]                     # tira a vela ainda aberta
    arq.write_text(json.dumps(v))
    return v


def resumo(xs):
    n = len(xs)
    if n < 2:
        return {"n": n}
    m = sum(xs) / n
    dp = math.sqrt(sum((x - m) ** 2 for x in xs) / (n - 1))
    return {"n": n, "media_pct": round(m * 100, 4), "t": round(m / (dp / math.sqrt(n)), 2) if dp else 0.0}


# ---------- definições fixadas no pré-registro ----------
def verde(b):
    return b[C] > b[O]


def verm(b):
    return b[C] < b[O]


def corpo(b):
    return abs(b[C] - b[O]) / _rng(b)


def mr10(v, i):
    return sum(_rng(v[k]) for k in range(i - 10, i)) / 10


def elefante(v, i):
    return _rng(v[i]) >= 1.5 * mr10(v, i) and corpo(v[i]) >= 0.7


def pavio_inf(b):
    return (min(b[O], b[C]) - b[L]) >= 2 / 3 * _rng(b)


def pavio_sup(b):
    return (b[H] - max(b[O], b[C])) >= 2 / 3 * _rng(b)


def ctx(v, i, cl):
    m20, m20a, m200, a = sma(cl, 20, i), sma(cl, 20, i - 3), sma(cl, 200, i), _atr(v, i)
    if None in (m20, m20a, m200, a) or i < 225:
        return None
    m200a = sma(cl, 200, i - 20)
    dist = abs(m20 - m200)
    est = "estreito" if dist < 0.5 * a else ("largo" if dist >= 3 * a else "tendencia")
    return {"m8": sma(cl, 8, i), "m20": m20, "sobe": m20 > m20a, "cai": m20 < m20a, "m200": m200,
            "m200_plana": abs(m200 - m200a) < 0.5 * a, "atr": a, "estado": est}


def sinais(v):
    """Lista de sinais: {"i", "setup", "lado", "gatilho", "stop", "alvo"(opcional), "evento": (máx, mín) da barra-evento}."""
    cl = [b[C] for b in v]
    out = []
    cx_ant = None
    for i in range(226, len(v)):
        cx = ctx(v, i, cl)
        if cx is None:
            cx_ant = None
            continue
        b, p, a, m20 = v[i], v[i - 1], cx["atr"], cx["m20"]
        ini = len(out)

        def add(setup, lado, stop=None, alvo=None, gat=None):
            g = gat if gat is not None else (b[H] if lado == "compra" else b[L])
            s = stop if stop is not None else (b[L] if lado == "compra" else b[H])
            out.append({"i": i, "setup": setup, "lado": lado, "gatilho": g, "stop": s, "alvo": alvo})

        perto20_c = abs(b[L] - m20) <= 0.5 * a
        perto20_v = abs(b[H] - m20) <= 0.5 * a
        tend = cx["estado"] == "tendencia"
        # 1. Troca de cor na MMA20 a favor (entrada acima da máxima da vermelha anterior = já na própria barra verde)
        if tend and cx["sobe"] and b[C] > m20 - 0.5 * a and verm(p) and verde(b) and b[H] > p[H] and perto20_c:
            add("Troca de cor na MMA20", "compra", gat=p[H], stop=min(b[L], p[L]))
        if tend and cx["cai"] and b[C] < m20 + 0.5 * a and verde(p) and verm(b) and b[L] < p[L] and perto20_v:
            add("Troca de cor na MMA20", "venda", gat=p[L], stop=max(b[H], p[H]))
        # 2. Pavio na MMA20 a favor
        if tend and cx["sobe"] and pavio_inf(b) and perto20_c:
            add("Pavio na MMA20", "compra")
        if tend and cx["cai"] and pavio_sup(b) and perto20_v:
            add("Pavio na MMA20", "venda")
        # 3. Elefante saindo do estado estreito (posição +1 / −1)
        if cx_ant and cx_ant["estado"] == "estreito" and elefante(v, i):
            topo, fundo = max(m20, cx["m200"]), min(m20, cx["m200"])
            if verde(b) and b[C] > topo:
                add("Elefante saindo do estreito", "compra")
            if verm(b) and b[C] < fundo:
                add("Elefante saindo do estreito", "venda")
        # 4. Elefante+ na MMA200 plana, limpando os corpos das 5 velas anteriores
        if cx["m200_plana"] and elefante(v, i) and abs(b[O] - cx["m200"]) <= 1.0 * a:
            corpos = v[i - 5:i]
            if verde(b) and b[C] > max(max(x[O], x[C]) for x in corpos):
                add("Elefante+ na MMA200 plana", "compra")
            if verm(b) and b[C] < min(min(x[O], x[C]) for x in corpos):
                add("Elefante+ na MMA200 plana", "venda")
        # 5. Bull/Bear 180
        r10 = mr10(v, i)
        if verm(p) and corpo(p) >= 0.6 and _rng(p) >= r10 and verde(b) and corpo(b) >= 0.6 and _rng(b) >= _rng(p) and b[C] > p[H]:
            add("Bull/Bear 180", "compra", stop=min(b[L], p[L]))
            if abs(p[L] - m20) <= 0.5 * a or abs(p[L] - cx["m200"]) <= 0.5 * a:
                add("180 na MMA20/200", "compra", stop=min(b[L], p[L]))
        if verde(p) and corpo(p) >= 0.6 and _rng(p) >= r10 and verm(b) and corpo(b) >= 0.6 and _rng(b) >= _rng(p) and b[C] < p[L]:
            add("Bull/Bear 180", "venda", stop=max(b[H], p[H]))
            if abs(p[H] - m20) <= 0.5 * a or abs(p[H] - cx["m200"]) <= 0.5 * a:
                add("180 na MMA20/200", "venda", stop=max(b[H], p[H]))
        # 6. Dois pavios seguidos
        if pavio_inf(b) and pavio_inf(p):
            add("Dois pavios", "compra", stop=min(b[L], p[L]))
        if pavio_sup(b) and pavio_sup(p):
            add("Dois pavios", "venda", stop=max(b[H], p[H]))
        # 7. PBS / PSS (plano T3)
        jan = v[i - 20:i + 1]
        k_top = max(range(len(jan)), key=lambda k: jan[k][H])
        k_fun = min(range(len(jan)), key=lambda k: jan[k][L])
        rev_c = verde(b) or pavio_inf(b) or _rng(b) <= 0.6 * r10
        rev_v = verm(b) or pavio_sup(b) or _rng(b) <= 0.6 * r10

        def seq(cond, ate):
            n = 0
            while n < 8 and cond(ate - n):
                n += 1
            return n
        if cx["sobe"] and b[C] > m20 - 0.5 * a and rev_c:
            topo_i = i - 20 + k_top
            topo = v[topo_i][H]
            base = min(x[L] for x in v[max(0, topo_i - 20):topo_i + 1])
            rec = min(x[L] for x in v[topo_i:i + 1])
            lh = seq(lambda k: v[k][H] < v[k - 1][H], i - 1)
            rd = seq(lambda k: verm(v[k]), i - 1)
            if topo > base and (lh >= 3 or rd >= 3) and topo_i < i - 2:
                retr = (topo - rec) / (topo - base)
                perto = min(abs(rec - m20), abs(rec - cx["m8"])) <= 0.5 * a
                if 0.4 <= retr <= 0.6 and perto:
                    add("PBS/PSS", "compra", stop=rec, alvo=topo)
        if cx["cai"] and b[C] < m20 + 0.5 * a and rev_v:
            fun_i = i - 20 + k_fun
            fundo = v[fun_i][L]
            base = max(x[H] for x in v[max(0, fun_i - 20):fun_i + 1])
            rec = max(x[H] for x in v[fun_i:i + 1])
            hl = seq(lambda k: v[k][L] > v[k - 1][L], i - 1)
            gr = seq(lambda k: verde(v[k]), i - 1)
            if base > fundo and (hl >= 3 or gr >= 3) and fun_i < i - 2:
                retr = (rec - fundo) / (base - fundo)
                perto = min(abs(rec - m20), abs(rec - cx["m8"])) <= 0.5 * a
                if 0.4 <= retr <= 0.6 and perto:
                    add("PBS/PSS", "venda", stop=rec, alvo=fundo)
        # 8. CBS / CSS (climático)
        lh5 = seq(lambda k: v[k][H] < v[k - 1][H], i - 1)
        rd5 = seq(lambda k: verm(v[k]), i - 1)
        if (lh5 >= 5 or rd5 >= 5) and m20 - min(x[L] for x in v[i - 5:i + 1]) >= 2 * a and rev_c:
            add("CBS/CSS climático", "compra", stop=min(x[L] for x in v[i - 8:i + 1]), alvo=m20)
        hl5 = seq(lambda k: v[k][L] > v[k - 1][L], i - 1)
        gr5 = seq(lambda k: verde(v[k]), i - 1)
        if (hl5 >= 5 or gr5 >= 5) and max(x[H] for x in v[i - 5:i + 1]) - m20 >= 2 * a and rev_v:
            add("CBS/CSS climático", "venda", stop=max(x[H] for x in v[i - 8:i + 1]), alvo=m20)
        # 9. Lei 4: ≥ 3 mínimas descendentes, depois falha em fazer nova mínima e fecha verde
        ll = seq(lambda k: v[k][L] < v[k - 1][L], i - 1)
        if ll >= 3 and b[L] > p[L] and verde(b):
            add("Lei 4 (falha de nova mínima/máxima)", "compra", stop=p[L])
        hh = seq(lambda k: v[k][H] > v[k - 1][H], i - 1)
        if hh >= 3 and b[H] < p[H] and verm(b):
            add("Lei 4 (falha de nova mínima/máxima)", "venda", stop=p[H])
        # 10. Regra dos 50% (rótulo para os setups 1 e 2)
        for s in out[ini:]:
            if s["setup"] in ("Troca de cor na MMA20", "Pavio na MMA20") and "metade" not in s:
                if s["lado"] == "compra":
                    topo = max(x[H] for x in v[i - 20:i + 1]); base = min(x[L] for x in v[i - 40:i - 19])
                    s["metade"] = "metade de cima" if topo > base and (topo - s["gatilho"]) / (topo - base) <= 0.5 else "abaixo de 50%"
                else:
                    fundo = min(x[L] for x in v[i - 20:i + 1]); base = max(x[H] for x in v[i - 40:i - 19])
                    s["metade"] = "metade de cima" if base > fundo and (s["gatilho"] - fundo) / (base - fundo) <= 0.5 else "abaixo de 50%"
        cx_ant = cx
    return out


def entrada(v, s):
    i, compra = s["i"], s["lado"] == "compra"
    if i + 1 >= len(v):
        return None
    nx, g = v[i + 1], s["gatilho"]
    if compra:
        return None if nx[H] < g else max(g, nx[O])
    return None if nx[L] > g else min(g, nx[O])


def simular(v, s, gestao):
    """G1: stop do setup, sai no fechamento da 5ª vela depois da entrada (3–5 barras). G2: stop o mais longe entre o do setup e 1 ATR,
    alvo = alvo do setup (mínimo 1R) ou 2R, prazo 16 velas. Stop e alvo na mesma vela = stop."""
    compra = s["lado"] == "compra"
    ent = entrada(v, s)
    if ent is None:
        return None
    a = _atr(v, s["i"])
    stop = s["stop"]
    if gestao == "G2":
        stop = min(stop, ent - a) if compra else max(stop, ent + a)
    risco = (ent - stop) if compra else (stop - ent)
    if risco <= 0 or risco / ent > 0.08:
        return None
    if gestao == "G1":
        alvo, prazo = None, 6                                 # vela da entrada + 5
    else:
        alvo = ent + 2 * risco if compra else ent - 2 * risco
        if s.get("alvo"):
            alvo = max(s["alvo"], ent + risco) if compra else min(s["alvo"], ent - risco)
        prazo = 16
    saida = None
    for k in range(s["i"] + 1, min(len(v), s["i"] + 1 + prazo)):
        b = v[k]
        if (b[L] <= stop) if compra else (b[H] >= stop):
            saida = stop
            break
        if alvo is not None and ((b[H] >= alvo) if compra else (b[L] <= alvo)):
            saida = alvo
            break
    if saida is None:
        saida = v[min(len(v) - 1, s["i"] + prazo)][C]
    bruto = (saida / ent - 1) if compra else (1 - saida / ent)
    return bruto - CUSTO


def seguimento(v):
    """Afirmações do Velez: a vela seguinte passa do extremo da barra-evento no sentido dela (e fecha na direção)."""
    cont = defaultdict(lambda: [0, 0, 0])                     # evento → [n, passou do extremo, fechou na direção]
    for i in range(12, len(v) - 1):
        b, p, nx = v[i], v[i - 1], v[i + 1]
        evs = []
        if elefante(v, i):
            evs.append(("Elefante", verde(b)))
        if pavio_inf(b):
            evs.append(("Barra de pavio", True))
        if pavio_sup(b):
            evs.append(("Barra de pavio", False))
        if pavio_inf(b) and pavio_inf(p):
            evs.append(("Dois pavios seguidos", True))
        if pavio_sup(b) and pavio_sup(p):
            evs.append(("Dois pavios seguidos", False))
        if (verde(b) or verm(b)) and corpo(b) >= 0.5:
            evs.append(("Qualquer barra de corpo ≥ 50% (cor segue?)", verde(b)))
        for nome, alta in evs:
            c = cont[nome]
            c[0] += 1
            c[1] += (nx[H] > b[H]) if alta else (nx[L] < b[L])
            c[2] += (nx[C] > b[C]) if alta else (nx[C] < b[C])
    return cont


def main():
    moedas = json.loads(MOEDAS_H90.read_text())["moedas"]
    g = defaultdict(list)
    seg = defaultdict(lambda: [0, 0, 0])
    for iv in PLANO:
        for m in moedas:
            try:
                v = velas(m, iv)
            except Exception as ex:
                print(m, iv, "sem velas", ex)
                continue
            for nome, c in seguimento(v).items():
                for k in range(3):
                    seg[(nome, iv)][k] += c[k]
            for s in sinais(v):
                t = v[s["i"]][0]
                for ge in ("G1", "G2"):
                    r = simular(v, s, ge)
                    if r is None:
                        continue
                    g[(s["setup"], s["lado"], ge, iv)].append((t, r))
                    if "metade" in s:
                        g[(s["setup"] + " · " + s["metade"], s["lado"], ge, iv)].append((t, r))
    linhas = []
    for (setup, lado, ge, iv), xs in sorted(g.items()):
        xs.sort()
        liq = [x[1] for x in xs]
        meio = len(liq) // 2
        rs, a, b = resumo(liq), resumo(liq[:meio]), resumo(liq[meio:])
        ok = rs["n"] >= 80 and rs.get("media_pct", 0) > 0 and rs.get("t", 0) >= 2 and a.get("media_pct", 0) > 0 and b.get("media_pct", 0) > 0
        linhas.append({"setup": setup, "lado": lado, "gestao": ge, "tempo": iv, **rs, "metade1": a.get("media_pct"),
                       "metade2": b.get("media_pct"), "acerto": round(sum(1 for x in liq if x > 0) / len(liq), 3) if liq else None, "passa": ok})
    segl = [{"evento": n, "tempo": iv, "n": c[0], "passa_extremo": round(c[1] / c[0], 3) if c[0] else None,
             "fecha_na_direcao": round(c[2] / c[0], 3) if c[0] else None} for (n, iv), c in sorted(seg.items())]
    SAIDA.parent.mkdir(parents=True, exist_ok=True)
    SAIDA.write_text(json.dumps({"grupos": linhas, "seguimento": segl, "moedas": moedas}, ensure_ascii=False, indent=1))
    print("== Afirmações de follow-through")
    for x in segl:
        print(f"{x['evento']:45s} {x['tempo']:4s} n {x['n']:6d} passa do extremo {x['passa_extremo']} fecha na direção {x['fecha_na_direcao']}")
    print("== Setups (ordenado por t)")
    for x in sorted(linhas, key=lambda x: -(x.get("t") or 0)):
        print(f"{'PASSA ' if x['passa'] else '      '}{x['setup']:48s} {x['lado']:6s} {x['gestao']} {x['tempo']:4s} n {x['n']:5d} "
              f"média {x.get('media_pct', 0):+.3f}% t {x.get('t', 0):+.2f} metades {x['metade1']} / {x['metade2']} acerto {x['acerto']}")


if __name__ == "__main__":
    main()
