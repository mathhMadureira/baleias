"""Leitura do PRESENTE no ouro (04/12/2026, dono: "nenhum agente olhando dados antigos; ler o mercado em tempo real").
Janela escolhida pelo dono: só a última hora. Usa:
  - velas de 1 min dos últimos 60 min (fechadas): preço médio ponderado por volume (VWAP 60 min), variação de 15 min, ATR de 1 min
  - livro de ofertas agora (20 níveis): compradores ÷ vendedores
  - últimos 100 negócios (segundos): fatia de volume dos compradores agressores
Entra quando os três concordam: preço do lado certo do VWAP + 15 min a favor + fluxo e livro a favor.
Stop: maior entre 0,12% e 3 ATR de 1 min; alvo: 2× o stop (a mesa ainda aplica o alvo mínimo); prazo 60 min.
Nenhum dado com mais de 1 hora."""
import json
import urllib.request

API = "https://open-api.bingx.com/openApi/swap"
FLUXO_MIN, LIVRO_MIN = 0.55, 1.0
STOP_MIN, PRAZO_MIN = 0.0012, 60


def _get(caminho, t=10):
    with urllib.request.urlopen(urllib.request.Request(API + caminho, headers={"User-Agent": "Mozilla/5.0"}), timeout=t) as r:
        return json.load(r).get("data")


def dados(base):
    s = f"{base}-USDT"
    k = _get(f"/v3/quote/klines?symbol={s}&interval=1m&limit=61") or []
    book = _get(f"/v2/quote/depth?symbol={s}&limit=20") or {}
    neg = _get(f"/v2/quote/trades?symbol={s}&limit=100") or []
    velas = sorted(([int(x["time"]), float(x["open"]), float(x["high"]), float(x["low"]), float(x["close"]), float(x["volume"])] for x in k),
                   key=lambda x: x[0])[:-1]                       # tira a vela que ainda está se formando
    return velas, book, neg


def ler(velas, book, neg):
    """Devolve a leitura no formato do Analista da mesa (lado None = sem entrada) — função pura, testável."""
    if len(velas) < 20 or not neg:
        return {"lado": None, "motivo": "dados ao vivo insuficientes"}
    c = [v[4] for v in velas]
    px = float(neg[-1]["price"]) if isinstance(neg[-1], dict) else c[-1]
    vol = sum(v[5] for v in velas) or 1
    vwap = sum((v[2] + v[3] + v[4]) / 3 * v[5] for v in velas) / vol
    var15 = c[-1] / c[-16] - 1 if len(c) >= 16 else 0.0
    tr = [max(velas[i][2] - velas[i][3], abs(velas[i][2] - velas[i - 1][4]), abs(velas[i][3] - velas[i - 1][4])) for i in range(1, len(velas))]
    atr1 = sum(tr) / len(tr)
    compra_v = sum(float(n["qty"]) for n in neg if not n.get("isBuyerMaker"))
    total_v = sum(float(n["qty"]) for n in neg) or 1
    fluxo = compra_v / total_v
    bids = sum(float(q) for _, q in book.get("bids") or [])
    asks = sum(float(q) for _, q in book.get("asks") or []) or 1
    livro = bids / asks
    lado = None
    if px > vwap and var15 > 0 and fluxo >= FLUXO_MIN and livro >= LIVRO_MIN:
        lado = "compra"
    elif px < vwap and var15 < 0 and fluxo <= 1 - FLUXO_MIN and livro <= 1 / LIVRO_MIN:
        lado = "venda"
    stop = max(STOP_MIN, 3 * atr1 / px)
    return {"lado": lado, "preco": px, "vwap": vwap, "var15": var15, "fluxo": fluxo, "livro": livro, "atr1": atr1,
            "sup": min(v[3] for v in velas), "res": max(v[2] for v in velas), "stop": stop, "alvo": 2 * stop, "prazo_min": PRAZO_MIN,
            "evento": (f"presente: preço {'acima' if px > vwap else 'abaixo'} do VWAP 60 min, {100 * var15:+.2f}% em 15 min, "
                       f"compradores {100 * fluxo:.0f}% dos negócios, livro {livro:.2f}×")}


def analisar(base):
    """Leitura completa no formato que mesa.py espera de analisar(chk, base)."""
    r = ler(*dados(base))
    px = r.get("preco") or 0
    d = {"moeda": base, "preco": px, "lado": r["lado"], "evento": r.get("evento") or r.get("motivo"), "modo": "presente",
         "forca": round(r.get("fluxo", 0) / max(1e-9, 1 - r.get("fluxo", 0)), 3) if r.get("fluxo") is not None else 0.0,
         "livro": r.get("livro", 0.0), "sup": r.get("sup"), "res": r.get("res"),
         "atr15": r.get("atr1", 0) * 15 ** 0.5, "barreiras": [], "veredito": {}, "v2": {"15m": {"estado": "presente (60 min)"}},
         "raciocinio": {}, "votos": {}, "conf_tag": "presente"}
    if r["lado"]:
        d["plano_fixo"] = {"stop": r["stop"], "alvo": r["alvo"], "prazo_min": r["prazo_min"]}
    return d
