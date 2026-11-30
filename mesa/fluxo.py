"""Fluxo de ordens (30/11/2026) — CLONE em Python das análises do order-flow-mcp (github.com/zadescoxp/order-flow-mcp, commit 559c370,
Apache-2.0, © zadescoxp). Nada foi instalado: o código foi lido e analisado com o REA (análise estática, sem executar) e reescrito aqui,
função por função, com os MESMOS parâmetros padrão. Fonte de dados: BingX pública (negócios, livro, contratos em aberto, financiamento),
que cobre também o ouro e o forex da mesa (o original só cobre cripto de 10 corretoras).

Origem de cada parte (arquivo do original → função aqui):
  engine/orderFlowEngine.ts  applyTradeToCandle → pegada();  detectStackedImbalances / imbalance.ts stackedRuns → empilhados();
                             detectDeltaDivergence → divergencia();  computeVolumeProfile → perfil();  computeOBI → obi();
                             getAutoTickSize → tick_auto();  computeZScore → zscore()
  engine/microstructure.ts   AbsorptionDetector (janela 10 s, aquecimento 6, minRatio 1, minShare 0,5, folga 1 tick) → absorcao()
  engine/derivatives.ts      classifyOIRegime (preço 0,05%, OI 0,1%) → regime_oi()
Padrões do original: desequilíbrio 3× (ask/bid na mesma linha), empilhado = 3 linhas seguidas, área de valor 70%.
Uso: python3 -I fluxo.py NCCOGOLD2USD   → leitura em números (nada é estimado sem dado da BingX)
"""
import json
import math
import sys
import time
import urllib.request
from pathlib import Path

API = "https://open-api.bingx.com/openApi/swap"
OI_HIST = Path("/home/servidor-de-producao/OpenBot/Shared/baleias/equipe/fluxo_oi.json")
RAZAO, EMPILHADO, AREA_VALOR = 3.0, 3, 0.70
ABS = {"janela_ms": 10_000, "min_ratio": 1.0, "min_share": 0.5, "folga": 1, "aquecimento": 6}


def _get(caminho):
    r = json.load(urllib.request.urlopen(urllib.request.Request(API + caminho, headers={"User-Agent": "Mozilla/5.0"}), timeout=15))
    return r.get("data")


def tick_auto(preco, divisor=1000):
    """getAutoTickSize: tick 'bonito' 1/2/5 × 10ⁿ ≈ preço/divisor (original: 1000, para a sessão inteira de 10 corretoras).
    ADAPTAÇÃO: a BingX entrega só os últimos 1000 negócios (~2–5 min), então ler() usa divisor 10000 para ter níveis."""
    if not preco or preco <= 0:
        return 1.0
    bruto = preco / divisor
    mag = 10 ** math.floor(math.log10(bruto))
    n = bruto / mag
    return (1 if n <= 1 else 2 if n <= 2 else 5 if n <= 5 else 10) * mag


def arred(preco, tick):
    return round(round(preco / tick) * tick, 12)


def negocios(base):
    """Últimos 1000 negócios. isBuyerMaker=True → o agressor VENDEU."""
    d = _get(f"/v2/quote/trades?symbol={base}-USDT&limit=1000") or []
    out = [{"t": int(x["time"]), "preco": float(x["price"]), "qtd": float(x["qty"]),
            "lado": "venda" if x.get("isBuyerMaker") else "compra"} for x in d]
    return sorted(out, key=lambda x: x["t"])


def pegada(negs, tick, quadro_ms=60_000):
    """applyTradeToCandle: velas de pegada (footprint) com compra/venda agressiva por nível de preço."""
    velas = {}
    for n in negs:
        t0 = n["t"] // quadro_ms * quadro_ms
        v = velas.setdefault(t0, {"t": t0, "open": n["preco"], "high": n["preco"], "low": n["preco"], "close": n["preco"],
                                  "volume": 0.0, "delta": 0.0, "niveis": {}})
        v["close"], v["high"], v["low"] = n["preco"], max(v["high"], n["preco"]), min(v["low"], n["preco"])
        lv = v["niveis"].setdefault(arred(n["preco"], tick), {"compra": 0.0, "venda": 0.0})
        lv[n["lado"]] += n["qtd"]
        v["volume"] += n["qtd"]
        v["delta"] += n["qtd"] if n["lado"] == "compra" else -n["qtd"]
    out, cvd = [], 0.0
    for t0 in sorted(velas):
        cvd += velas[t0]["delta"]
        velas[t0]["cvd"] = cvd
        out.append(velas[t0])
    return out


def desequilibrio(lv, razao=RAZAO):
    """imbalanceOf: 'compra' se agressão compradora ≥ razão × vendedora no mesmo nível (e vice-versa)."""
    if lv["venda"] > 0 and lv["compra"] / lv["venda"] >= razao:
        return "compra"
    if lv["compra"] > 0 and lv["venda"] / lv["compra"] >= razao:
        return "venda"
    return None


def empilhados(vela, razao=RAZAO, minimo=EMPILHADO):
    """stackedRuns: sequências de ≥ minimo níveis seguidos desequilibrados no mesmo sentido."""
    precos = sorted(vela["niveis"])
    out, dir_, ini = [], None, 0

    def fecha(fim):
        if dir_ and fim - ini + 1 >= minimo:
            out.append({"lado": dir_, "de": precos[ini], "ate": precos[fim], "niveis": fim - ini + 1})
    for i, p in enumerate(precos):
        d = desequilibrio(vela["niveis"][p], razao)
        if d != dir_:
            fecha(i - 1)
            dir_, ini = d, i
    fecha(len(precos) - 1)
    return out


def divergencia(velas):
    """detectDeltaDivergence: preço sobe com delta caindo (ou o espelho) entre velas seguidas."""
    out = []
    for i in range(1, len(velas)):
        a, b = velas[i - 1], velas[i]
        if b["close"] > a["close"] and b["delta"] < a["delta"]:
            out.append({"i": i, "tipo": "preço sobe, delta cai", "t": b["t"]})
        elif b["close"] < a["close"] and b["delta"] > a["delta"]:
            out.append({"i": i, "tipo": "preço cai, delta sobe", "t": b["t"]})
    return out


def perfil(velas, area=AREA_VALOR):
    """computeVolumeProfile: POC (nível de maior volume) e área de valor de 70% (VAH/VAL) crescendo para o lado de mais volume."""
    m = {}
    for v in velas:
        for p, lv in v["niveis"].items():
            x = m.setdefault(p, [0.0, 0.0])
            x[0] += lv["venda"]
            x[1] += lv["compra"]
    precos = sorted(m)
    if not precos:
        return None
    vol = lambda p: m[p][0] + m[p][1]
    total = sum(vol(p) for p in precos)
    poc = max(precos, key=vol)
    hi = lo = precos.index(poc)
    acum = vol(poc)
    while acum < total * area and (hi < len(precos) - 1 or lo > 0):
        vh = vol(precos[hi + 1]) if hi < len(precos) - 1 else 0
        vl = vol(precos[lo - 1]) if lo > 0 else 0
        if vh >= vl and hi < len(precos) - 1:
            hi += 1
            acum += vh
        elif lo > 0:
            lo -= 1
            acum += vl
        else:
            break
    compra, venda = sum(x[1] for x in m.values()), sum(x[0] for x in m.values())
    return {"poc": poc, "vah": precos[hi], "val": precos[lo], "volume": total, "compra": compra, "venda": venda, "delta": compra - venda}


def obi(livro):
    """computeOBI + computeBandObi: (compra − venda) ÷ total no livro, na faixa que os dois lados cobrem."""
    bids = [(float(p), float(q)) for p, q in livro.get("bids", [])]
    asks = [(float(p), float(q)) for p, q in livro.get("asks", [])]
    if not bids or not asks:
        return None
    meio = (max(p for p, _ in bids) + min(p for p, _ in asks)) / 2
    faixa = min(max(meio - p for p, _ in bids), max(p - meio for p, _ in asks))
    b = sum(q for p, q in bids if meio - p <= faixa)
    a = sum(q for p, q in asks if p - meio <= faixa)
    return {"obi": (b - a) / (b + a) if b + a else 0.0, "faixa_pct": faixa / meio, "compra": b, "venda": a}


def zscore(janela, valor):
    """computeZScore (desvio populacional, como no original)."""
    if len(janela) < 2:
        return 0.0
    m = sum(janela) / len(janela)
    dp = math.sqrt(sum((x - m) ** 2 for x in janela) / len(janela))
    return (valor - m) / dp if dp else 0.0


def absorcao(negs, tick, o=ABS):
    """AbsorptionDetector: em janelas de 10 s, um nível que recebe ≥ média das janelas anteriores E ≥ 50% da agressão daquele lado,
    sem o preço atravessar o nível (folga 1 tick) = o lado passivo SEGUROU. side 'compra' = compradores seguraram a venda (suporte)."""
    jan, totais, out = None, [], []

    def fechar(w):
        tot = w["ct"] + w["vt"]
        pronto = len(totais) >= o["aquecimento"]
        media = sum(totais) / len(totais) if pronto else 0
        totais.append(tot)
        del totais[:-30]
        if not pronto or media <= 0:
            return
        for i, vol in w["v"].items():
            if vol >= media * o["min_ratio"] and vol >= w["vt"] * o["min_share"] and w["lo"] >= i - o["folga"] and w["close"] >= i:
                out.append({"lado": "compra", "preco": arred(i * tick, tick), "volume": vol, "razao": vol / media, "t": w["ini"] + o["janela_ms"]})
        for i, vol in w["c"].items():
            if vol >= media * o["min_ratio"] and vol >= w["ct"] * o["min_share"] and w["hi"] <= i + o["folga"] and w["close"] <= i:
                out.append({"lado": "venda", "preco": arred(i * tick, tick), "volume": vol, "razao": vol / media, "t": w["ini"] + o["janela_ms"]})
    for n in negs:
        ini = n["t"] // o["janela_ms"] * o["janela_ms"]
        if jan and ini > jan["ini"]:
            fechar(jan)
            jan = None
        if not jan:
            jan = {"ini": ini, "c": {}, "v": {}, "ct": 0.0, "vt": 0.0, "hi": -1e18, "lo": 1e18, "close": 0}
        i = round(n["preco"] / tick)
        lado = jan["c"] if n["lado"] == "compra" else jan["v"]
        lado[i] = lado.get(i, 0.0) + n["qtd"]
        jan["ct" if n["lado"] == "compra" else "vt"] += n["qtd"]
        jan["hi"], jan["lo"], jan["close"] = max(jan["hi"], i), min(jan["lo"], i), i
    return out


def regime_oi(var_preco, var_oi, lim_preco=0.0005, lim_oi=0.001):
    """classifyOIRegime: preço × contratos em aberto (frações)."""
    if abs(var_preco) < lim_preco or abs(var_oi) < lim_oi:
        return "neutro"
    if var_preco > 0:
        return "compras novas" if var_oi > 0 else "vendidos zerando"
    return "vendas novas" if var_oi > 0 else "comprados saindo"


def oi_agora(base, preco, agora=None, janela_s=300):
    """Guarda amostras de contratos em aberto (a BingX só dá o valor atual) e calcula o regime nos últimos 5 min."""
    agora = agora or time.time()
    oi = float((_get(f"/v2/quote/openInterest?symbol={base}-USDT") or {}).get("openInterest") or 0)
    try:
        h = json.loads(OI_HIST.read_text())
    except (OSError, ValueError):
        h = {}
    s = [x for x in h.get(base, []) if agora - x[0] < 3600] + [[agora, preco, oi]]
    h[base] = s
    try:
        OI_HIST.write_text(json.dumps(h))
    except OSError:
        pass
    ant = next((x for x in s if agora - x[0] >= janela_s * 0.8 and agora - x[0] <= janela_s * 2.5), None)
    if not ant or not ant[2] or not ant[1]:
        return {"oi": oi, "regime": None, "nota": "juntando histórico (precisa de ~5 min de amostras)"}
    vp, vo = preco / ant[1] - 1, oi / ant[2] - 1
    return {"oi": oi, "var_preco": vp, "var_oi": vo, "regime": regime_oi(vp, vo), "minutos": round((agora - ant[0]) / 60, 1)}


def ler(base):
    """Leitura completa de fluxo de um ativo da BingX, só com dados desta chamada (e amostras de OI guardadas)."""
    negs = negocios(base)
    if not negs:
        return {"erro": "sem negócios"}
    px = negs[-1]["preco"]
    tick = tick_auto(px, 10000)
    velas = pegada(negs, tick)
    u = velas[-1]
    livro = _get(f"/v2/quote/depth?symbol={base}-USDT&limit=100") or {}
    try:
        fin = float((_get(f"/v2/quote/premiumIndex?symbol={base}-USDT") or {}).get("lastFundingRate") or 0)
    except Exception:
        fin = None
    compra = sum(n["qtd"] for n in negs if n["lado"] == "compra")
    venda = sum(n["qtd"] for n in negs if n["lado"] == "venda")
    abs_ = absorcao(negs, tick)
    return {"base": base, "preco": px, "tick": tick, "negocios": len(negs),
            "janela_min": round((negs[-1]["t"] - negs[0]["t"]) / 60000, 1), "ultimo_negocio_s": round(time.time() - negs[-1]["t"] / 1000, 1),
            "compra_pct": compra / (compra + venda) if compra + venda else None, "delta": compra - venda, "cvd": u["cvd"],
            "delta_ultima_vela": u["delta"], "z_volume": zscore([v["volume"] for v in velas[:-1]], u["volume"]),
            "empilhados": [e for v in velas[-3:] for e in empilhados(v)], "divergencia": divergencia(velas)[-1:] or [],
            "perfil": perfil(velas), "livro": obi(livro), "absorcao": abs_[-3:], "financiamento": fin, "oi": oi_agora(base, px)}


def voto(f, lado):
    """Resume a leitura em um voto ✓/✗ para o lado (usado no painel da mesa; não muda entradas — ver H96)."""
    if not f or f.get("erro"):
        return {"ok": None, "motivo": "sem dados de fluxo"}
    s = 1 if lado == "compra" else -1
    contra, favor = [], []
    num = lambda x: isinstance(x, (int, float)) and math.isfinite(x)
    if not num(f.get("compra_pct")):
        f = {**f, "compra_pct": None}
    if f.get("livro") and not num(f["livro"].get("obi")):
        f = {**f, "livro": None}
    if f["compra_pct"] is not None:
        (favor if (f["compra_pct"] - 0.5) * s > 0.05 else contra if (f["compra_pct"] - 0.5) * s < -0.05 else []).append(f"agressão {f['compra_pct']:.0%} compra")
    if f.get("livro"):
        (favor if f["livro"]["obi"] * s > 0.2 else contra if f["livro"]["obi"] * s < -0.2 else []).append(f"livro {f['livro']['obi']:+.2f}")
    for e in f["empilhados"]:
        (favor if (e["lado"] == lado) else contra).append(f"empilhado {e['lado']} {e['niveis']} níveis")
    for a in f["absorcao"]:
        (favor if a["lado"] == lado else contra).append(f"absorção {a['lado']} em {a['preco']:g}")
    reg = (f.get("oi") or {}).get("regime")
    if reg in ("compras novas", "vendidos zerando"):
        (favor if lado == "compra" else contra).append(f"OI: {reg}")
    elif reg in ("vendas novas", "comprados saindo"):
        (favor if lado == "venda" else contra).append(f"OI: {reg}")
    ok = len(contra) == 0 and len(favor) > 0 if favor or contra else None
    return {"ok": ok, "motivo": "; ".join((contra or favor)[:2]) or "neutro", "favor": favor, "contra": contra}


if __name__ == "__main__":
    f = ler((sys.argv[1] if len(sys.argv) > 1 else "BTC").upper().replace("-USDT", "").replace("USDT", ""))
    if f.get("erro"):
        print(f["erro"])
        sys.exit(2)
    p, lv = f["perfil"] or {}, f["livro"] or {}
    print(f"{f['base']} {f['preco']:g} | {f['negocios']} negócios em {f['janela_min']} min | tick {f['tick']:g}")
    print(f"Agressão: {f['compra_pct']:.0%} compra | delta {f['delta']:+.4g} | CVD {f['cvd']:+.4g} | z do volume da última vela {f['z_volume']:+.2f}")
    print(f"Perfil: POC {p.get('poc')} | área de valor {p.get('val')}–{p.get('vah')} (70%)")
    print(f"Livro: desequilíbrio {lv.get('obi', 0):+.2f} na faixa de ±{lv.get('faixa_pct', 0):.2%}")
    print("Empilhados (3 velas de 1 min): " + (", ".join(f"{e['lado']} {e['de']}–{e['ate']} ({e['niveis']})" for e in f["empilhados"]) or "nenhum"))
    print("Divergência: " + (f["divergencia"][0]["tipo"] if f["divergencia"] else "nenhuma"))
    print("Absorção: " + (", ".join(f"{a['lado']} segurou em {a['preco']:g} ({a['razao']:.1f}× a média)" for a in f["absorcao"]) or "nenhuma"))
    o = f["oi"]
    print(f"Contratos em aberto: {o['oi']:,.0f} | regime: {o.get('regime') or o.get('nota')}" + (f" (preço {o['var_preco']:+.2%}, OI {o['var_oi']:+.2%} em {o['minutos']} min)" if o.get("regime") else ""))
    print(f"Financiamento: {f['financiamento']:+.4%}" if f["financiamento"] is not None else "Financiamento: —")
