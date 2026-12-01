"""Avaliação em sombra da mesa (H97, 30/11/2026).

Livros: *Machine Learning for High-Risk Applications* cap. 3 (referência simples, análise de resíduos por segmento, monitoramento ao vivo) e
*Learning LangChain* cap. 10 (conjunto de casos vindo dos registros, avaliar cada passo do agente, regressão antes de mudar).

Cada leitura do Analista vira um caso; depois de HORIZONTE_S ele é rotulado com velas de 1 min da BingX, para os dois lados,
com o MESMO plano simétrico (stop = max(mínimo do mercado, 1,2 ATR de 15 min), alvo 2× o stop, saída no fechamento do horizonte).
Assim a mesa é comparada, nos mesmos casos, com 'moeda ao ar' (média dos dois lados) e 'segue as 24 h'. Nada aqui manda ordem.
"""
import json
import math
import time
import urllib.request
from pathlib import Path

ARQ = Path("/home/servidor-de-producao/OpenBot/Shared/baleias/equipe/sombra.jsonl")
API = "https://open-api.bingx.com/openApi/swap"
HORIZONTE_S, CUSTO = 3600, 0.0012
STOP_MIN = {"cripto": 0.005, "memecoins": 0.006, "forex": 0.0012}


def _velas_1m(base, ini_ms, n=61):
    u = f"{API}/v3/quote/klines?symbol={base}-USDT&interval=1m&startTime={int(ini_ms)}&limit={n}"
    d = json.load(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=15)).get("data") or []
    return [[int(x["time"]), float(x["open"]), float(x["high"]), float(x["low"]), float(x["close"])] for x in sorted(d, key=lambda x: x["time"])]


def plano(caso):
    s = max(STOP_MIN.get(caso.get("seg") or "cripto", 0.005), 1.2 * float(caso.get("atr15") or 0) / float(caso["preco"]))
    return s, 2 * s


def simular(velas, preco, lado, stop, alvo, custo=CUSTO):
    """Resultado líquido (fração) de um lado com o plano; stop e alvo na mesma vela = stop (conservador)."""
    ok = lambda x: isinstance(x, (int, float)) and math.isfinite(x)
    velas = [v for v in (velas or []) if len(v) >= 5 and all(ok(x) for x in v[1:5])]
    if not velas or not ok(preco) or preco <= 0:
        return None
    s_px = preco * (1 - stop) if lado == "compra" else preco * (1 + stop)
    a_px = preco * (1 + alvo) if lado == "compra" else preco * (1 - alvo)
    for _, _, h, l, _ in velas:
        bate_s = l <= s_px if lado == "compra" else h >= s_px
        bate_a = h >= a_px if lado == "compra" else l <= a_px
        if bate_s:
            return -stop - custo
        if bate_a:
            return alvo - custo
    fim = velas[-1][4]
    return (fim / preco - 1 if lado == "compra" else 1 - fim / preco) - custo


def registrar(caso, arq=ARQ):
    with open(arq, "a") as f:
        f.write(json.dumps(caso, ensure_ascii=False) + "\n")


def ler(arq=ARQ):
    try:
        return [json.loads(l) for l in arq.read_text().splitlines() if l.strip()]
    except (OSError, ValueError):
        return []


def rotular(agora=None, max_n=15, arq=ARQ, buscar=_velas_1m):
    """Rotula até max_n casos vencidos (mais antigos primeiro). Regrava o arquivo inteiro de forma atômica."""
    agora = agora or time.time()
    casos = ler(arq)
    feitos, mudou = 0, False
    # 01/12: só os casos independentes entram na estatística (relatorio); os repetidos (mesmo ativo dentro da mesma janela) são
    # marcados sem baixar velas — antes a fila de 12/min nunca alcançava os ~700 casos/h que nascem. Mesma regra de relatorio().
    ind = {(c["t"], c["base"]) for c in independentes([c for c in casos if c.get("lado")]) + independentes([c for c in casos if not c.get("lado")])}
    for c in casos:
        if "r_compra" not in c and (c["t"], c["base"]) not in ind:
            c["r_compra"] = c["r_venda"] = None
            c["duplicado"] = True
            mudou = True
    for c in casos:
        if feitos >= max_n:
            break
        if "r_compra" in c or agora - c["t"] < HORIZONTE_S + 90:
            continue
        try:
            v = buscar(c["base"], c["t"] * 1000)
        except Exception:
            continue
        v = [x for x in v if x[0] >= c["t"] * 1000 - 60000 and x[0] <= c["t"] * 1000 + HORIZONTE_S * 1000]
        if len(v) < 30:                                      # dado incompleto: marca e não usa (sem inventar)
            c["r_compra"] = c["r_venda"] = None
            c["sem_dado"] = True
        else:
            s, a = plano(c)
            c["r_compra"], c["r_venda"] = simular(v, c["preco"], "compra", s, a), simular(v, c["preco"], "venda", s, a)
        feitos += 1
    if feitos or mudou:
        tmp = arq.with_suffix(".tmp")
        tmp.write_text("".join(json.dumps(c, ensure_ascii=False) + "\n" for c in casos))
        tmp.replace(arq)
    return feitos


def _stats(xs):
    n = len(xs)
    if n < 2:
        return {"n": n, "media": round(xs[0] * 100, 3) if n else None, "t": None}
    m = sum(xs) / n
    dp = math.sqrt(sum((x - m) ** 2 for x in xs) / (n - 1))
    return {"n": n, "media": round(m * 100, 3), "t": round(m / (dp / math.sqrt(n)), 2) if dp else None}


def independentes(casos, janela_s=HORIZONTE_S):
    """Livro ML High-Risk cap. 3 ('dados duplicados' / erros não independentes): o mesmo ativo lido a cada ~90 s gera janelas de 60 min
    sobrepostas, que contam o mesmo movimento várias vezes e inflam o t. Fica só o 1º caso de cada ativo por janela."""
    ult, out = {}, []
    for c in sorted(casos, key=lambda c: c["t"]):
        if c["t"] - ult.get(c["base"], -1e18) >= janela_s:
            out.append(c)
            ult[c["base"]] = c["t"]
    return out


def relatorio(casos=None):
    """Mesa × moeda ao ar × segue 24 h nos MESMOS casos em que a mesa escolheu lado; resíduos por segmento.
    A estatística usa só casos independentes (sem janelas sobrepostas do mesmo ativo)."""
    brutos = [c for c in (casos if casos is not None else ler()) if c.get("r_compra") is not None]
    casos = independentes([c for c in brutos if c.get("lado")]) + independentes([c for c in brutos if not c.get("lado")])
    casos.sort(key=lambda c: c["t"])
    com = [c for c in casos if c.get("lado")]
    r = lambda c, l: c["r_compra"] if l == "compra" else c["r_venda"]
    out = {"rotulados": len(casos), "com_lado": len(com),
           "mesa": _stats([r(c, c["lado"]) for c in com]),
           "moeda_ao_ar": _stats([(c["r_compra"] + c["r_venda"]) / 2 for c in com]),
           "segue_24h": _stats([r(c, "compra" if (c.get("var24h") or 0) >= 0 else "venda") for c in com]),
           "mesa_menos_moeda": _stats([r(c, c["lado"]) - (c["r_compra"] + c["r_venda"]) / 2 for c in com]),
           "oraculo": _stats([max(c["r_compra"], c["r_venda"]) for c in com]),   # teto ex-post (Analytical Skills cap. 6)
           "rotulados_brutos": len(brutos),
           "todos_moeda_ao_ar": _stats([(c["r_compra"] + c["r_venda"]) / 2 for c in casos])}
    seg = {}
    for chave, f in (("mercado", lambda c: c.get("seg")), ("modo", lambda c: c.get("modo")),
                     ("fluxo", lambda c: {True: "fluxo a favor", False: "fluxo contra"}.get(c.get("fluxo_ok"), "fluxo neutro")),
                     ("votos", lambda c: f"{c.get('votos')} de 5"),
                     ("v4", lambda c: "sem v4" if c.get("v4_p") is None else ("v4 a favor" if (c["v4_p"] >= 0.53) == (c.get("lado") == "compra") and not 0.47 < c["v4_p"] < 0.53
                                                                         else "v4 neutro" if 0.47 < c["v4_p"] < 0.53 else "v4 contra"))):
        g = {}
        for c in com:
            g.setdefault(str(f(c)), []).append(r(c, c["lado"]))
        seg[chave] = {k: _stats(v) for k, v in sorted(g.items())}
    out["por"] = seg
    h = len(com) // 2
    out["metades"] = [_stats([r(c, c["lado"]) - (c["r_compra"] + c["r_venda"]) / 2 for c in com[:h]]).get("media"),
                      _stats([r(c, c["lado"]) - (c["r_compra"] + c["r_venda"]) / 2 for c in com[h:]]).get("media")]
    out["pendentes"] = len([c for c in ler() if "r_compra" not in c]) if casos is not None else None
    return out
