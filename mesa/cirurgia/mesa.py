"""Mesa cirúrgica de day trade (30/11/2026, dono: "uma mesa de day trader, onde cada agente tenha uma única função, focado nela, e as
funções se complementam; analisando entradas em criptos, memecoins e forex, constantemente, sem parar; todos os agentes num painel com
o próprio avatar, como um único motor autônomo, operando quando eu pedir; tudo em tempo real; sem números inventados; como uma mesa
de cirurgia com um médico e seus assistentes").

Um processo contínuo (serviço baleias-mesa). Seis funções, cada uma faz UMA coisa e entrega para a próxima:
  🔭 Radar     varre cripto, memecoins e forex da BingX (tickers ao vivo) e escolhe quem está se mexendo
  📐 Analista  lê cada candidato: suporte/resistência, pavios, velas de reversão, força compradora×vendedora, livro, Velez (checagem.py)
  🛡️ Risco     aprova ou veta: proteções (H93), espaço até o próximo nível, stop do outro lado da estrutura, uma posição por ativo
  🩺 Operador  o ÚNICO que executa: manda a ordem ao motor da corretora (stop e alvo ficam NA corretora)
  👁️ Vigia     acompanha cada posição aberta e manda sair no nível oposto quando aparece vela de reversão contra
  ⚖️ Juiz      registra cada decisão no livro-razão encadeado e faz o placar por mercado
Liga e desliga só pelo dono:  python3 -I mesa.py ligar | desligar | estado
Todo número exibido vem de uma chamada à BingX nesta rodada (ou do motor da corretora); nada é estimado sem fonte.
"""
import importlib.util
import json
import os
import math
import subprocess
import sys
import time
import traceback
import urllib.error
import urllib.request
import uuid
from pathlib import Path

SHARED = Path("/home/servidor-de-producao/OpenBot/Shared/baleias")
EQUIPE = SHARED / "equipe"
ESTADO = EQUIPE / "mesa_estado.json"
CMD = EQUIPE / "mesa_cmd.json"
ORDENS, ORDENS_EST = EQUIPE / "ordens_bingx.jsonl", EQUIPE / "ordens_bingx_estado.json"
CONTA = SHARED / "operar" / "corretoras" / "laboratorio.json"
API = "https://open-api.bingx.com/openApi/swap"

MEMES = {"DOGE", "1000PEPE", "PEPE", "WIF", "BONK", "1000BONK", "SHIB", "1000SHIB", "FLOKI", "1000FLOKI", "PENGU", "TRUMP", "PNUT", "NEIRO",
         "POPCAT", "MOODENG", "SPX", "FARTCOIN", "BOME", "MEME", "MEW", "BRETT", "GOAT", "TURBO", "PUMP", "1000SATS", "MUBARAK"}
FORA = {"XAUT", "PAXG", "USDC", "FDUSD", "TUSD", "USDE", "DAI"}
LIQ_MIN = 5_000_000
POR_SEGMENTO = {"cripto": 4, "memecoins": 2, "forex": 2}   # candidatos analisados por volta
REANALISE_S, VIGIA_S, PAUSA_S = 90, 10, 3     # 01/12 (scalper no ouro): o Vigia confere a posição a cada 10 s (era 60)
LEITURA_FIXO_S = 10                          # 01/12: o ouro é relido a cada 10 s (era 30)
FIXOS = ["NCCOGOLD2USD"]                                   # 30/11: o dono acompanha o ouro; entra em toda volta
SEM_REGRAS = True     # 01/12 (dono: "apague todas as regras"): sem barreiras da checagem, sem local/estado/3 barras do Velez, sem proteções
                      # pós-perda e sem travas dos experimentos. FICA: stop em toda ordem, 1 posição por ativo, só conta demo. Voltar: False.
# 02/12 (sabatina com o dono): objetivo = mesa operando muito; ouro + grandes + memecoins; sem regras com filtro de degrau
# de preço; desliga sozinha se o saldo cair US$ 2 (piso US$ 6,91); até 3 posições (MAX_POS).
UNIVERSO = {"NCCOGOLD2USD", "BTC", "ETH", "SOL", "NCFXEUR2USD", "NCFXGBP2USD", "NCFXUSD2JPY"}   # + memecoins de maior volume
DEGRAU_MAX = 0.0002                  # 0,02%: o degrau de preço (tick/preço) máximo; IMX a 0,0904 tinha 0,11% e o stop escorregava
PISO_SALDO = 6.91                    # saldo 8,91 em 02/12 − US$ 2 (limite do dono)
SO_FIXOS = True     # 04/12 (dono: "quero ver a mesa operando apenas xauusd"); antes False (02/12, universo amplo). 01/12 (dono: "operar somente xauusd, comecem agora"): o Radar só escolhe o ouro
PARALELO = 4
FAIXA_LIGADA = False                                         # H95 desligada (dono 30/11, depois de 5 perdas seguidas)
MAX_POS, RISCO, STOP_MAX = 3, 0.05, 0.04      # 02/12 (dono: "proibido centavinho"): risco por operação 2% → 5% da carteira
ALVO_MIN = {"cripto": 0.02, "memecoins": 0.02, "forex": 0.008}   # 02/12: alvo mínimo por mercado (ouro/forex: 0,8%)
PARADO_S = 600                                               # sem negócio há 10 min = dado parado: não entra
STOP_MIN = {"cripto": 0.005, "memecoins": 0.006, "forex": 0.0012}   # 30/11: ouro/forex oscila ~0,3% por vela de 15 min; 0,5% vetava tudo

PAPEIS = [
    {"id": "radar", "nome": "Radar", "avatar": "🔭", "funcao": "varre cripto, memecoins e forex"},
    {"id": "analista", "nome": "Analista", "avatar": "📐", "funcao": "lê estrutura, velas, força e livro"},
    {"id": "risco", "nome": "Risco", "avatar": "🛡️", "funcao": "aprova ou veta a entrada"},
    {"id": "operador", "nome": "Operador", "avatar": "🩺", "funcao": "único que executa na corretora"},
    {"id": "vigia", "nome": "Vigia", "avatar": "👁️", "funcao": "acompanha as posições abertas"},
    {"id": "juiz", "nome": "Juiz", "avatar": "⚖️", "funcao": "registra e faz o placar"},
]


def _mod(nome, caminho):
    spec = importlib.util.spec_from_file_location(nome, caminho)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _json(p, d=None):
    try:
        return json.loads(Path(p).read_text())
    except (OSError, ValueError):
        return d


import importlib.util as _iu_ev                                                    # 01/12: estratégias do catálogo ao vivo
_spec_ev = _iu_ev.spec_from_file_location("estrategias_vivo", Path(__file__).with_name("estrategias_vivo.py"))
EV = _iu_ev.module_from_spec(_spec_ev)
_spec_ev.loader.exec_module(EV)
_spec_pr = _iu_ev.spec_from_file_location("presente", Path(__file__).with_name("presente.py"))
PR = _iu_ev.module_from_spec(_spec_pr)
_spec_pr.loader.exec_module(PR)
PRESENTE = True   # 04/12 (dono: "ler o mercado no presente, não o passado"; janela: só a última hora): o ouro decide por presente.py
                  # (VWAP/velas de 1 min dos últimos 60 min, livro e negócios ao vivo); sem checagem de dias, sem estratégias de horário.

REDE = (urllib.error.URLError, TimeoutError, ConnectionError, OSError)


def _get(caminho, tentativas=3):
    """01/12 (bugfix): quedas curtas de DNS/SSL derrubavam a volta inteira com traceback; agora tenta 3× (1 s, 2 s)."""
    for k in range(tentativas):
        try:
            r = json.load(urllib.request.urlopen(urllib.request.Request(API + caminho, headers={"User-Agent": "Mozilla/5.0"}), timeout=15))
            return r.get("data")
        except REDE:
            if k == tentativas - 1:
                raise
            time.sleep(1 + k)


def velas_t(base, iv, n):
    """Velas FECHADAS com horário: [[t_s, o, h, l, c], ...] (a última, ainda aberta, sai)."""
    d = _get(f"/v3/quote/klines?symbol={base}-USDT&interval={iv}&limit={n}") or []
    v = sorted([[int(x["time"]) // 1000, float(x["open"]), float(x["high"]), float(x["low"]), float(x["close"])] for x in d])
    return v[:-1]


def segmento(base):
    if base.startswith("NCFX") or base.startswith("NCCOGOLD") or base.startswith("NCCOSILVER"):
        return "forex"
    if base.startswith("NC"):
        return None
    return "memecoins" if base in MEMES else "cripto"


def nome_curto(base):
    """NCFXEUR2USD → EUR/USD; NCCOGOLD2USD → OURO (XAU/USD)."""
    if base.startswith("NCFX") and "2" in base:
        a, b = base[4:].split("2", 1)
        return f"{a}/{b}"
    if base.startswith("NCCOGOLD"):
        return "OURO (XAU/USD)"
    if base.startswith("NCCOSILVER"):
        return "PRATA (XAG/USD)"
    return base


# ---------------------------------------------------------------- 🔭 Radar
_TICKS = {"t": 0.0, "d": {}}


def degraus():
    """{base: tamanho do degrau de preço} da tabela de contratos da BingX (cache de 1 h)."""
    if time.time() - _TICKS["t"] > 3600:
        try:
            _TICKS["d"] = {x["symbol"][:-5]: 10 ** -int(x["pricePrecision"]) for x in (_get("/v2/quote/contracts") or []) if x.get("symbol", "").endswith("-USDT")}
            _TICKS["t"] = time.time()
        except (KeyError, ValueError, TypeError) + REDE:
            pass
    return _TICKS["d"]


def radar(tickers, analisados, agora):
    """Escolhe, por mercado, quem está se mexendo agora (variação × liquidez) e ainda não foi lido nos últimos REANALISE_S."""
    por = {"cripto": [], "memecoins": [], "forex": []}
    for t in tickers:
        s = t.get("symbol", "")
        if not s.endswith("-USDT"):
            continue
        base = s[:-5]
        seg = segmento(base)
        if not seg or base in FORA:
            continue
        vol, ch = float(t.get("quoteVolume") or 0), float(t.get("priceChangePercent") or 0)
        if seg != "forex" and vol < LIQ_MIN:
            continue
        if not SO_FIXOS and base not in UNIVERSO and seg != "memecoins":       # 02/12: universo do dono
            continue
        px_ = float(t.get("lastPrice") or 0)
        dg = degraus().get(base)
        if not SO_FIXOS and base not in FIXOS and (not dg or not px_ or dg / px_ > DEGRAU_MAX):   # 02/12: filtro de degrau
            continue
        nota = abs(ch) * (math.log10(max(vol, 10)) if seg != "forex" else 6)
        por[seg].append({"base": base, "seg": seg, "nome": nome_curto(base), "preco": float(t.get("lastPrice") or 0), "var24h": ch,
                         "vol24h": vol, "nota": round(nota, 2)})
    escolhidos = [x for xs in por.values() for x in xs if x["base"] in FIXOS and agora - analisados.get(x["base"], 0) >= LEITURA_FIXO_S]
    if SO_FIXOS:
        return escolhidos, {k: len(v) for k, v in por.items()}
    for seg, xs in por.items():
        xs = [x for x in xs if x["base"] not in FIXOS]
        xs.sort(key=lambda x: -x["nota"])
        frescos = [x for x in xs if agora - analisados.get(x["base"], 0) >= REANALISE_S]
        escolhidos += frescos[:POR_SEGMENTO[seg]]
    return escolhidos, {k: len(v) for k, v in por.items()}


# ---------------------------------------------------------------- 📐 Analista
def analisar(chk, base):
    """checagem.py ao vivo: devolve o lado que passa E tem evento de Velez a favor num local (ou None) e a leitura em números."""
    d = {}
    texto, ver = chk.checar(base, d)
    v2 = (d.get("v2") or {}).get("15m") or {}
    lado = None
    for l in ("compra", "venda"):
        ev = [n for n, s in v2.get("eventos", []) if s == l]
        if SEM_REGRAS:                                           # só o evento do método; nenhuma barreira
            if ev and not lado:
                lado, d["evento"] = l, ev[0]
            continue
        if ver.get(l):
            continue
        cont = v2.get("maximas_seguidas", 0) if l == "compra" else v2.get("minimas_seguidas", 0)
        if ev and v2.get("local") and v2.get("estado") != "largo" and cont < 3:
            lado, d["evento"] = l, ev[0]
    d["modo"] = "principal" if lado else None
    if not lado and FAIXA_LIGADA:                                # H95: modo faixa — DESLIGADO pelo dono em 30/11 (0 de 5, −US$ 0,96)
        lado, sinal = faixa(d)
        if lado:
            d["modo"], d["evento"] = "faixa", sinal
    d["lado"] = lado
    d["barreiras"] = {k: v[:2] for k, v in ver.items()}
    d["raciocinio"] = raciocinio(ver, v2)
    d["votos"] = votos(d, ver, v2)
    try:                                                         # H96: fluxo de ordens (clone do order-flow-mcp) — voto só informativo
        flx = _fluxo().ler(base)
        fv = _fluxo().voto(flx, d["votos"]["lado"])
        d["fluxo"] = {k: flx.get(k) for k in ("ultimo_negocio_s", "compra_pct", "delta", "cvd", "z_volume", "livro", "absorcao", "empilhados", "divergencia", "perfil", "oi", "financiamento")}
        d["votos"]["itens"].append({"nome": "Fluxo", "ok": bool(fv["ok"]), "motivo": fv["motivo"], "informativo": True})
    except Exception as ex:
        d["votos"]["itens"].append({"nome": "Fluxo", "ok": False, "motivo": f"sem dados ({type(ex).__name__})", "informativo": True})
    v4 = (_json(EQUIPE / "v4_previsoes.json", {}) or {})               # H99: cérebro v4 (modelo fixo, 53,7% ao vivo) — voto só informativo
    pv = (v4.get("previsoes") or {}).get(base.replace("1000", ""))
    if pv and time.time() - float(v4.get("t") or 0) < 2400:
        p, lado_v = pv["p_sobe"], d["votos"]["lado"]
        d["v4_p"] = p
        favor = (p >= 0.53 and lado_v == "compra") or (p <= 0.47 and lado_v == "venda")
        contra = (p >= 0.53 and lado_v == "venda") or (p <= 0.47 and lado_v == "compra")
        d["votos"]["itens"].append({"nome": "v4", "ok": favor, "informativo": True,
                                    "motivo": f"p de subir {p:.3f} " + ("a favor" if favor else "contra" if contra else "(neutro, entre 0,47 e 0,53)")})
    return d


_FLX = {}


def _fluxo():
    if "m" not in _FLX:
        _FLX["m"] = _mod("fluxo_m", SHARED / "fluxo.py")
    return _FLX["m"]


CATEGORIAS = [("Estrutura", ("SUPORTE", "RESISTÊNCIA")), ("Velas", ("pavio", "reversão", "repique")), ("Força", ("força",)),
              ("Livro", ("livro",)), ("Médias", ("MME20", "imagem de força"))]


# 01/12 (dono: "mude as regras; nenhum agente esperando 15 min; já são 2 h sem operação" — ordem explícita, 2ª vez):
# H106 EXPERIMENTO DECLARADO na demo. A regra NÃO passou no teste (H105: RSI3 de 5 min = −0,10%/op.); roda porque o dono mandou,
# com trava: desliga sozinha se as operações do experimento somarem −US$ 1 (EXP_LIMITE_USD).
EXPERIMENTO = True
EXP_NOME = "H106 RSI3 5 min"
EXP_LIMITE_USD = 1.0
EXP_STOP_ATR, EXP_ALVO_X = 1.5, 2.0                           # a saída menos ruim da H105 para esta regra
EXP_RSI_BAIXO, EXP_RSI_ALTO = 15, 85                          # 01/12 14:45: sem filtro da MMA100 (ordem do dono)


def _rsi(c, n):
    g = p = 0.0
    r = None
    for i in range(1, len(c)):
        d = c[i] - c[i - 1]
        up, dn = max(d, 0.0), max(-d, 0.0)
        if i <= n:
            g += up / n
            p += dn / n
        else:
            g, p = (g * (n - 1) + up) / n, (p * (n - 1) + dn) / n
        if i >= n:
            r = 100.0 if p == 0 else 100 - 100 / (1 + g / p)
    return r


def sinal_rapido(v5):
    """RSI3 nas velas de 5 min FECHADAS: < 15 compra e > 85 vende (sem filtro de tendência desde 01/12 14:45); stop 1,5 ATR(14), alvo 2× o stop.
    v5 = [[abertura, máxima, mínima, fechamento, volume], ...] (a última vela, ainda aberta, é descartada)."""
    v = v5[:-1]
    if len(v) < 110:
        return None
    c = [x[3] for x in v]
    r, m100 = _rsi(c[-60:], 3), sum(c[-100:]) / 100
    tr = [max(v[i][1] - v[i][2], abs(v[i][1] - v[i - 1][3]), abs(v[i][2] - v[i - 1][3])) for i in range(len(v) - 14, len(v))]
    a, px = sum(tr) / 14, c[-1]
    sinal_rapido.ultimo = {"rsi3": round(r, 1) if r is not None else None, "preco": px, "t": time.time()}   # 01/12: o painel mostra
    # 01/12 14:45 (dono: "o ouro subiu e não houve compra"): o filtro da MMA100 barrou a compra com RSI3 em 4,9 abaixo da média.
    # Ordem do dono: sem filtro de tendência, limites 15/85 (mais sinais). Continua experimento declarado, com a trava de −US$ 1.
    lado = "compra" if r is not None and r < EXP_RSI_BAIXO else "venda" if r is not None and r > EXP_RSI_ALTO else None
    if not lado or not (a > 0 and px > 0):
        return None
    stop = EXP_STOP_ATR * a / px
    return {"lado": lado, "rsi3": round(r, 1), "mma100": m100, "stop": stop, "alvo": EXP_ALVO_X * stop, "vela": len(v5)}


def raciocinio(ver, v2):
    """01/12 (dono: "melhorias no pensamento e na tomada de decisão"): a regra principal, condição por condição, para COMPRA e VENDA,
    com o número de cada uma e o que falta para entrar. Não muda a decisão (é a MESMA regra de analisar); só a torna explícita."""
    out = {}
    for l in ("compra", "venda"):
        ev = [n for n, s in v2.get("eventos", []) if s == l]
        cont = v2.get("maximas_seguidas", 0) if l == "compra" else v2.get("minimas_seguidas", 0)
        bs = list(ver.get(l) or [])
        conds = [{"c": "evento do método a favor", "ok": bool(ev), "n": ", ".join(ev) or "nenhum"},
                 {"c": "num local (MMA20, MMA200 ou estreito)", "ok": bool(v2.get("local")), "n": ", ".join(v2.get("local") or []) or "longe das médias"},
                 {"c": "estado não é largo", "ok": v2.get("estado") != "largo", "n": str(v2.get("estado"))},
                 {"c": "menos de 3 barras seguidas", "ok": cont < 3, "n": f"{cont} seguidas"},
                 {"c": "nenhuma barreira da checagem", "ok": not bs, "n": "; ".join(bs) or "nenhuma"}]
        falta = [x["c"] + f" ({x['n']})" for x in conds if not x["ok"]]
        out[l] = {"condicoes": conds, "passam": sum(x["ok"] for x in conds), "total": len(conds), "falta": falta}
    return out


def votos(d, ver, v2):
    """Os 5 itens da checagem viram votos (✓/✗ com o motivo real) para o lado da entrada, ou para o lado que mais passa."""
    def para(l):
        out = []
        for nome, chaves in CATEGORIAS:
            contra = [b for b in ver.get(l, []) if any(k.lower() in b.lower() for k in chaves)]
            out.append({"nome": nome, "ok": not contra, "motivo": contra[0] if contra else "a favor"})
        return out
    lado = d.get("lado") or max(("compra", "venda"), key=lambda l: sum(v["ok"] for v in para(l)))
    vs = para(lado)
    return {"lado": lado, "itens": vs, "passaram": sum(v["ok"] for v in vs), "total": len(vs), "decisao": d.get("lado")}


def faixa(d):
    """H95 (pré-registrada): preço até 0,6 ATR do suporte (resistência) + vela de alta (baixa) recente + força não contra."""
    px, a = d.get("preco"), d.get("atr15")
    if not px or not a:
        return None, None
    rev, pv, fc = d.get("rev") or [], d.get("pavios") or [], float(d.get("forca") or 1)
    if d.get("sup") and d.get("res") and 0 <= px - d["sup"] <= 0.6 * a and fc >= 0.67:
        alta = [n for n, s in rev if s == "compra"] + (["pavio inferior"] if "inferior" in pv else [])
        if alta:
            return "compra", f"faixa: {alta[0]} no suporte {d['sup']:g}"
    if d.get("sup") and d.get("res") and 0 <= d["res"] - px <= 0.6 * a and fc <= 1.5:
        baixa = [n for n, s in rev if s == "venda"] + (["pavio superior"] if "superior" in pv else [])
        if baixa:
            return "venda", f"faixa: {baixa[0]} na resistência {d['res']:g}"
    return None, None


# ---------------------------------------------------------------- 🛡️ Risco
CORRELATOS = ({"BTC", "ETH", "SOL"}, MEMES, {"NCFXEUR2USD", "NCFXGBP2USD"})   # andam juntos (red team 02/12)


def lado_contrario_correlato(moeda, lado, abertas):
    """Base de uma posição aberta, do mesmo grupo que anda junto, no lado oposto; ou None."""
    for g in CORRELATOS:
        if moeda in g:
            for par, p in (abertas or {}).items():
                base = par[:-4] if par.endswith("USDT") else par
                if base != moeda and base in g and (p or {}).get("lado") not in (None, lado):
                    return base
    return None


def risco(d, abertas, protecoes):
    """Aprova com stop/alvo da estrutura ou veta com o motivo em números."""
    px, a, lado = d["preco"], d["atr15"], d["lado"]
    par = d["moeda"] + "USDT"
    smin = STOP_MIN.get(segmento(d["moeda"]) or "cripto", 0.005)
    if not SEM_REGRAS and not protecoes.get("pode_operar", True):
        return None, "proteção: " + "; ".join(t["motivo"] for t in protecoes.get("travas", []))
    if par in abertas:
        return None, "já há posição neste ativo"
    if len(abertas) >= MAX_POS:
        return None, f"{len(abertas)} posições abertas (máximo {MAX_POS})"
    contra = lado_contrario_correlato(d["moeda"], lado, abertas)
    if contra:                                                     # 02/12 (red team): BTC vendido + ETH comprado = taxa dobrada, risco ~zero
        return None, f"lado oposto a {contra}, que anda junto (a posição anularia a outra)"
    fin =lambda x: isinstance(x, (int, float)) and math.isfinite(x)
    if not (fin(a) and fin(px) and a > 0 and px > 0):           # 30/11 (ataque aleatório, livro ML High-Risk cap. 3): dado quebrado = veto
        return None, "sem ATR ou preço válido"
    parado = ((d.get("fluxo") or {}).get("ultimo_negocio_s"))     # incidente previsível: mercado fechado/sem negócio (forex no fim de semana)
    if fin(parado) and parado > PARADO_S:
        return None, f"mercado parado: último negócio há {parado / 60:.0f} min"
    d = {**d, "sup": d.get("sup") if fin(d.get("sup")) and d["sup"] > 0 else None,
         "res": d.get("res") if fin(d.get("res")) and d["res"] > 0 else None}
    if d.get("plano_fixo"):                                      # H106: plano fixo da regra rápida (stop 1,5 ATR de 5 min, alvo 2×)
        stop = max(smin, float(d["plano_fixo"]["stop"]))
        alvo = max(EXP_ALVO_X * stop, float(d["plano_fixo"]["alvo"]))
        if stop > STOP_MAX:
            return None, f"stop {stop:.2%} > {STOP_MAX:.0%}"
        alvo = max(alvo, ALVO_MIN.get(segmento(d["moeda"]) or "cripto", 0.02))     # 02/12: nada de alvo pequeno
        return {"stop": round(stop, 4), "alvo": round(alvo, 4), "prazo_min": d["plano_fixo"].get("prazo_min", 240)}, None
    if lado == "compra":
        base_stop = d["sup"] - 0.25 * a if d.get("sup") and 0 < px - d["sup"] <= 2 * a else px - 1.2 * a
        stop = max(smin, (px - base_stop) / px)
        nivel = d.get("res")
        espaco = (nivel - px) / px if nivel and nivel > px else None
    else:
        base_stop = d["res"] + 0.25 * a if d.get("res") and 0 < d["res"] - px <= 2 * a else px + 1.2 * a
        stop = max(smin, (base_stop - px) / px)
        nivel = d.get("sup")
        espaco = (px - nivel) / px if nivel and nivel < px else None
    if stop > STOP_MAX:
        return None, f"stop da estrutura {stop:.2%} > {STOP_MAX:.0%}"
    if not SEM_REGRAS and espaco is not None and espaco < 1.5 * stop:
        return None, f"pouco espaço até o próximo nível: {espaco:.2%} para stop de {stop:.2%}"
    alvo = max(2 * stop, espaco or 0) if espaco is None or espaco >= 2 * stop else espaco
    if SEM_REGRAS and alvo < 2 * stop:                          # 01/12: sem a regra do espaço, o alvo nunca fica abaixo de 2× o stop
        alvo = 2 * stop
    if not (fin(stop) and fin(alvo) and 0 < stop <= STOP_MAX and alvo >= stop):
        return None, f"plano inválido (stop {stop}, alvo {alvo})"
    alvo = max(alvo, ALVO_MIN.get(segmento(d["moeda"]) or "cripto", 0.02))     # 02/12 (dono: "proibido centavinho"): alvo mínimo
    return {"stop": round(stop, 4), "alvo": round(alvo, 4)}, None


# ---------------------------------------------------------------- 🩺 Operador
def executar(d, plano, agora):
    """Grava a ordem para o motor da corretora (mesmo formato do ordem_bingx.py); o motor executa em até 30 s e põe stop e alvo."""
    m = d["moeda"] + "USDT"
    tese = (f"[{d.get('modo')}] {d['evento']} ({d['lado']}) no 15m, {', '.join((d.get('v2') or {}).get('15m', {}).get('local', []))}; "
            f"suporte {d.get('sup')} / resistência {d.get('res')}; força {d['forca']:.2f}×; livro {d['livro']:.2f}×")
    o = {"id": uuid.uuid4().hex[:8], "t": agora, "tipo": "abrir", "moeda": m, "lado": d["lado"], "preco_ref": d["preco"], "stop_pct": plano["stop"],
         "alvo_pct": plano["alvo"], "prazo_min": plano.get("prazo_min", 240), "movel_arma": None, "movel_guarda": 0.6, "risco_pct": RISCO, "teto": 0.003, "validade_min": 3,
         "conf": d.get("conf_tag") or ("faixa" if d.get("modo") == "faixa" else "experimento" if d.get("modo") == "experimento" else "média"), "por": "mesa", "tese": tese[:300], "avisos": [], "ciente": "", "cetico": False}
    import fcntl
    with open(ORDENS.with_suffix(".lock"), "w") as t:
        fcntl.flock(t, fcntl.LOCK_EX)
        linhas = ORDENS.read_text().splitlines()[-300:] if ORDENS.exists() else []
        linhas.append(json.dumps(o, ensure_ascii=False))
        ORDENS.write_text("\n".join(linhas) + "\n")
    return o


def pendentes(agora):
    """Ordens da mesa gravadas e ainda não resolvidas pelo motor (dentro da validade): contam no limite de posições."""
    est = _json(ORDENS_EST, {}) or {}
    out = {}
    try:
        linhas = [json.loads(l) for l in ORDENS.read_text().splitlines()[-60:] if l.strip()]
    except (OSError, ValueError):
        return out
    for o in linhas:
        if o.get("por") != "mesa" or agora - float(o.get("t") or 0) > float(o.get("validade_min") or 3) * 60 + 60:
            continue
        if est.get(o["id"], {}).get("estado") in ("expirou", "cancelada", "falhou"):
            continue
        out[o["moeda"]] = {"lado": o["lado"], "pendente": True}
    return out


def sair(par, motivo):
    r = subprocess.run([sys.executable, "-I", str(SHARED / "operar" / "motor.py"), "sair", par, "laboratorio", motivo[:200]],
                       capture_output=True, text=True, timeout=30, env={**os.environ, "BALEIAS_EXECUTOR": "mesa"})  # 01/12: só a mesa passa na trava
    return (r.stdout or r.stderr).strip()[:200]


# ---------------------------------------------------------------- 👁️ Vigia
def vigiar(chk, abertas, ultimo_vigia, agora):
    """Para cada posição aberta: lê a checagem e manda sair no nível oposto com vela de reversão contra (lição da DYM)."""
    saidas, leituras, checados, olhares = [], [], [], []
    for par, p in abertas.items():
        base = par[:-4]
        if agora - ultimo_vigia.get(par, 0) < VIGIA_S:
            continue
        ultimo_vigia[par] = agora
        checados.append(base)
        try:
            d = {}
            chk.checar(base, d)
        except Exception as ex:
            leituras.append(f"{nome_curto(base)}: leitura falhou ({type(ex).__name__})")
            continue
        px, a, lado = d["preco"], d["atr15"], p.get("lado")
        olhares.append((base, f"preço da posição {px:g}", px))
        alvo_nivel = d.get("res") if lado == "compra" else d.get("sup")
        if alvo_nivel:
            olhares.append((base, f"nível oposto {alvo_nivel:g}", alvo_nivel))
        contra = d["veredito"].get("venda" if lado == "compra" else "compra") == []
        perto = (d.get("res") and lado == "compra" and (d["res"] - px) <= 0.5 * a) or (d.get("sup") and lado == "venda" and (px - d["sup"]) <= 0.5 * a)
        rev = [b for b in d["veredito"].get(lado, []) if "reversão" in b]
        res_ab = p.get("resultado_aberto")
        leituras.append(f"{nome_curto(base)} {lado}: preço {px:g}, aberto {res_ab:+.4f} US$" if isinstance(res_ab, (int, float))
                        else f"{nome_curto(base)} {lado}: preço {px:g}")
        if perto and (rev or contra) and not SEM_REGRAS:       # 01/12: sem regras, a posição sai só no stop, no alvo ou no prazo
            motivo = f"Vigia: chegou ao nível oposto ({'resistência ' + str(d['res']) if lado == 'compra' else 'suporte ' + str(d['sup'])}) com {rev[0] if rev else 'o lado oposto liberado'}"
            saidas.append((par, motivo, sair(par, motivo)))
    vigiar.olhares = olhares                                     # 01/12: para onde o Vigia olhou (o painel leva a seta até lá)
    return saidas, leituras, checados


# ---------------------------------------------------------------- ⚖️ Juiz
CONF_TOL = 0.0008     # 0,08%: escorregão aceito entre o preço do plano e o da execução (ouro anda ~0,02% por tique)


def conferir(f):
    """01/12 (post do AI Pirate, "no fill, no done"): o plano (entrada, stop, alvo) ao lado do que a corretora executou.
    Veredito: "conforme: stop" | "conforme: alvo" | "saída da regra" (Vigia/prazo/mesa) | "divergente" | "sem dado"."""
    e, sa, sp, ap = f.get("entrada"), f.get("saida"), f.get("stop_pct"), f.get("alvo_pct")
    if not all(isinstance(x, (int, float)) and x > 0 for x in (e, sa)):
        return {"veredito": "sem dado"}
    ret = (sa / e - 1) * (1 if f.get("lado") == "compra" else -1)
    out = {"ret_pct": round(100 * ret, 3), "stop_pct": round(100 * sp, 3) if sp else None, "alvo_pct": round(100 * ap, 3) if ap else None}
    mot = str(f.get("motivo_saida") or "").lower()
    if sp and abs(ret + sp) <= CONF_TOL:
        out["veredito"] = "conforme: stop"
        if "recus" in mot:                              # o caso de 01/12: o rótulo dizia "recusado", mas foi o stop executado
            out["nota"] = "rótulo antigo dizia 'stop recusado'; pelos preços foi o stop"
    elif ap and abs(ret - ap) <= CONF_TOL:
        out["veredito"] = "conforme: alvo"
    elif any(k in mot for k in ("vigia", "prazo", "pedido de laboratorio", "dono", "mesa")):
        out["veredito"] = "saída da regra"
    elif sp and ret < -(sp + CONF_TOL):
        out["veredito"] = "divergente"
        out["nota"] = f"perdeu {100 * ret:.2f}%, mais que o stop de {100 * sp:.2f}%"
    else:
        out["veredito"] = "divergente"
    return out


def placar(fechadas, desde):
    """01/12 (bug: zerava a cada "ligar"): conta pelas operações FECHADAS desde `desde` (hora da saída), não pela hora da entrada."""
    out = {}
    for f in fechadas:
        if float(f.get("saida_t") or 0) < desde or f.get("por") != "mesa":
            continue
        seg = (segmento(f["moeda"][:-4]) or "outros") + (" · faixa" if f.get("conf") == "faixa" else " · experimento" if str(f.get("conf") or "").startswith("exp") else "")
        s = out.setdefault(seg, {"n": 0, "ganhas": 0, "resultado": 0.0})
        r = float(f.get("resultado_usd") or 0)
        s["n"] += 1
        s["ganhas"] += r > 0
        s["resultado"] = round(s["resultado"] + r, 4)
    return out


# ---------------------------------------------------------------- estado / comando
SECO = os.environ.get("MESA_SECO") == "1"                     # teste: lê e decide de verdade, mas não manda ordem nem grava no livro-razão


def ler_cmd():
    if SECO:
        return {"ligada": True}
    return _json(CMD, {"ligada": False}) or {"ligada": False}


def comando(acao):
    agora = time.time()
    if acao == "ligar":
        CMD.write_text(json.dumps({"ligada": True, "t": agora, "conta": "demo (BingX VST)"}, ensure_ascii=False))
        subprocess.run(["systemctl", "--user", "start", "baleias-motor", "baleias-mesa"], timeout=30)
        subprocess.run([sys.executable, "-I", str(SHARED / "foco.py"), "definir", "bingx", "dono: mesa cirúrgica ligada"], timeout=30)
        print("MESA LIGADA (conta demo BingX VST): o motor da corretora e a mesa estão rodando.")
    elif acao == "desligar":
        CMD.write_text(json.dumps({"ligada": False, "t": agora}, ensure_ascii=False))
        subprocess.run([sys.executable, "-I", str(SHARED / "foco.py"), "definir", "parado", "dono: mesa cirúrgica desligada"], timeout=30)
        print("MESA DESLIGADA: nenhuma entrada nova. Posições abertas seguem com stop e alvo na corretora.")
    else:
        e = _json(ESTADO, {}) or {}
        print(f"mesa {'LIGADA' if ler_cmd().get('ligada') else 'DESLIGADA'} | atualizado há {agora - float(e.get('t') or 0):.0f} s")
        for p in e.get("papeis", []):
            print(f"  {p['avatar']} {p['nome']:9s} {p.get('agora', '')}")


def main():
    chk = _mod("checagem_m", SHARED / "checagem.py")
    prot = _mod("protecoes_m", SHARED / "wealth" / "protecoes.py")
    livro = _mod("livro_m", SHARED / "wealth" / "livro_razao.py")
    sombra = _mod("sombra_m", SHARED / "cirurgia" / "sombra.py")   # H97: avaliação em sombra com referência
    ult_sombra = [0.0]
    if SECO:
        livro.registrar = lambda *a, **k: None
    st = {"papeis": {p["id"]: {**p, "agora": "parada", "t": 0} for p in PAPEIS}, "feed": [], "analises": {}, "voltas": 0, "inicio": time.time()}
    analisados, ultimo_vigia, n_fech = {}, {}, None
    radar_ant = set()                                            # 01/12: ação do Radar só quando a lista muda
    ant = _json(ESTADO, {}) or {}                                # 30/11: reinício não apaga leituras, decisões e placar do painel
    if not SECO and ant:
        st["feed"] = (ant.get("feed") or [])[:80]
        st["analises"] = {a["base"]: a for a in ant.get("analises") or [] if a.get("base")}
        st["inicio"] = float(ant.get("inicio") or st["inicio"])
        for p in ant.get("papeis") or []:
            if p.get("id") in st["papeis"]:
                st["papeis"][p["id"]].update({"agora": p.get("agora", ""), "t": p.get("t", 0)})
    st["funil"] = {k: int((ant.get("funil") or {}).get(k, 0)) for k in ("escolhidos", "lidos", "achados", "vetos", "aprovados", "ordens", "fechadas")}
    st["funil_desde"] = float((ant.get("funil_desde")) or time.time())
    st["exp_desde"] = float(ant.get("exp_desde") or time.time())                 # H106: início do experimento (para a trava de −US$ 1)
    if ant.get("exp_parado"):                                                     # 01/12 (furo 3 achado pelo Risco): a trava sobrevive ao reinício
        st["exp_parado"] = ant["exp_parado"]  # 01/12 (painel estilo Grok Bot): contadores reais do funil

    def papel(pid, texto, agora=None):
        st["papeis"][pid].update({"agora": texto, "t": agora or time.time()})

    st["conversa"] = (ant.get("conversa") or [])[-120:] if ant and not SECO else []

    def msg(de, para, texto, dados=None):
        """01/12 (dono: "melhorias no fluxo e na comunicação entre os agentes"): cada passagem de trabalho vira uma mensagem
        endereçada (de → para) com os dados que o próximo agente usa. É o registro do que um agente entregou ao outro."""
        st["conversa"].append({"t": time.time(), "de": de, "para": para, "texto": texto[:300], "dados": dados or {}})
        del st["conversa"][:-120]

    st["acoes"], seq = (ant.get("acoes") or [])[-60:] if ant and not SECO else [], [int(((ant or {}).get("acoes") or [{}])[-1].get("seq", 0)) if ant and (ant.get("acoes")) else 0]

    def acao(pid, tipo, texto, base=None, preco=None, lado=None):
        """30/11 (dono: "as setas têm de ser movidas pelos próprios agentes"): cada ação REAL de um agente vira um evento de cursor.
        O painel só move a seta de um agente quando chega uma ação nova dele; sem ação, a seta fica parada."""
        seq[0] += 1
        st["acoes"].append({"seq": seq[0], "t": time.time(), "papel": pid, "tipo": tipo, "texto": texto[:120], "base": base, "preco": preco, "lado": lado})
        del st["acoes"][:-60]

    def evento(pid, texto, tipo="info"):
        st["feed"].insert(0, {"t": time.time(), "papel": pid, "texto": texto, "tipo": tipo})
        del st["feed"][80:]

    import threading
    trava = threading.Lock()

    def salvar(ligada):
        with trava:
            try:
                _salvar(ligada)
            except RuntimeError:                                 # dicionário mudou no meio da gravação: a próxima (2 s) grava
                pass

    def _salvar(ligada):
        an = [a for a in st["analises"].values() if not SO_FIXOS or a.get("base") in FIXOS]   # 01/12: só ouro → o scanner não mostra ativos velhos
        out = {**st, "papeis": list(st["papeis"].values()), "analises": sorted(an, key=lambda x: (x.get("base") not in FIXOS, -x["t"]))[:30],
               "ligada": ligada, "t": time.time(), "conta": "demo (BingX VST)", "modo": ("só " + ", ".join(nome_curto(b) for b in FIXOS) + (" · lendo só o presente (última hora)" if PRESENTE else "")) if SO_FIXOS else f"ouro + BTC/ETH/SOL + forex + memecoins · até {MAX_POS} posições · piso US$ {PISO_SALDO:.2f}", "sem_regras": SEM_REGRAS}
        tmp = (ESTADO.with_name("mesa_estado_teste.json") if SECO else ESTADO).with_suffix(".tmp")
        tmp.write_text(json.dumps(out, ensure_ascii=False))
        tmp.replace(ESTADO.with_name("mesa_estado_teste.json") if SECO else ESTADO)

    vivo = {"ligada": False}

    def batimento():                                             # grava o estado a cada 2 s mesmo durante leituras longas
        while True:
            time.sleep(2)
            try:
                salvar(vivo["ligada"])
            except Exception:
                pass
    threading.Thread(target=batimento, daemon=True).start()

    while True:
        agora = time.time()
        cmd = ler_cmd()
        vivo["ligada"] = bool(cmd.get("ligada"))
        if cmd.get("ligada") and cmd.get("t"):                   # placar conta desde que o DONO ligou, não desde o último reinício
            st["inicio"] = float(cmd["t"])
        conta = _json(CONTA, {}) or {}
        abertas, fechadas = conta.get("abertas") or {}, conta.get("fechadas") or []
        st["carteira"] = {"patrimonio": conta.get("patrimonio"), "capital": conta.get("capital_inicial"), "caixa": conta.get("caixa"),
                          "abertas": [{"par": k, "base": k[:-4], "nome": nome_curto(k[:-4]), "lado": v.get("lado"), "entrada": v.get("entrada"),
                                       "stop": (v.get("stop") or {}).get("preco"), "alvo": (v.get("alvo") or {}).get("preco"),
                                       "resultado": v.get("resultado_aberto"), "preco": v.get("preco_corretora")} for k, v in abertas.items()]}
        pat_ = conta.get("patrimonio")
        if cmd.get("ligada") and isinstance(pat_, (int, float)) and 0 < pat_ < PISO_SALDO and not SECO:   # 02/12: limite do dono
            CMD.write_text(json.dumps({"ligada": False, "t": agora, "motivo": f"piso de saldo: US$ {pat_:.2f} < US$ {PISO_SALDO:.2f}"}, ensure_ascii=False))
            evento("juiz", f"MESA DESLIGADA SOZINHA: saldo US$ {pat_:.2f} abaixo do piso US$ {PISO_SALDO:.2f} (limite de perda do dono)", "saida")
            livro.registrar("recusa", f"mesa desligada pelo piso de saldo ({pat_:.2f} < {PISO_SALDO:.2f})")
            cmd = {"ligada": False}
            vivo["ligada"] = False
        st["placar"] = placar(fechadas, st["funil_desde"])              # 01/12: desde um início FIXO (não zera ao religar)
        st["placar_hoje"] = placar(fechadas, agora - agora % 86400)     # e o do dia (UTC)
        st["placar_desde"] = st["funil_desde"]
        st["saude"] = _json(EQUIPE / "saude.json", {}) or {}            # vigia de saúde (timer baleias-vigia, sem IA)
        st["corretora"] = _json(EQUIPE / "corretora_status.json", {}) or {}   # 04/12: BingX conectada ou o motivo da recusa (motor.py)
        eq0 = float(conta.get("capital_inicial") or 10) + sum(float(f.get("resultado_usd") or 0) for f in fechadas
                                                              if float(f.get("saida_t") or 0) < st["funil_desde"])
        eq, curva = eq0, []                                             # 01/12: a curva parte do saldo REAL no início fixo
        for f in sorted((f for f in fechadas if float(f.get("saida_t") or 0) >= st["funil_desde"]), key=lambda f: f["saida_t"]):
            eq += float(f.get("resultado_usd") or 0)
            curva.append([f["saida_t"], round(eq, 4)])
        st["curva"] = [[st["funil_desde"], round(eq0, 4)]] + curva + [[agora, float(conta.get("patrimonio") or eq)]]
        st["diario"] = [{"t": f.get("saida_t"), "nome": nome_curto(f["moeda"][:-4]), "lado": f["lado"], "resultado": f.get("resultado_usd"),
                         "motivo": f.get("motivo_saida"), "tese": str(f.get("motivo") or "")[:140], "entrada": f.get("entrada"), "saida": f.get("saida"),
                         "conf": f.get("conf"), "conferencia": conferir(f), "via": f.get("entrada_via"),
                         "taxas": round(float(f.get("taxa_entrada") or 0) + float(f.get("taxa_saida") or 0), 4) if f.get("taxa_entrada") is not None else None}
                        for f in sorted(fechadas, key=lambda f: -float(f.get("saida_t") or 0)) if f.get("por") == "mesa"][:30]   # 01/12: o diário mostra a história; o placar conta desde o "ligar"
        if n_fech is None:
            n_fech = len(fechadas)
        for f in fechadas[n_fech:]:                                  # ⚖️ Juiz: cada saída nova
            r = float(f.get("resultado_usd") or 0)
            txt = f"{nome_curto(f['moeda'][:-4])} {f['lado']} fechou {r:+.4f} US$ ({str(f.get('motivo_saida'))[:60]})"
            livro.registrar("saida", txt)
            papel("juiz", txt)
            acao("juiz", "registrar", txt, f["moeda"][:-4])
            evento("juiz", txt, "saida")
            st["funil"]["fechadas"] += 1
            msg("juiz", "todos", txt, {"resultado_usd": r})
        n_fech = len(fechadas)
        if not cmd.get("ligada"):
            for p in st["papeis"].values():
                p["agora"] = "mesa desligada"
            salvar(False)
            time.sleep(PAUSA_S)
            continue
        try:
            st["voltas"] += 1
            tick = _get("/v2/quote/ticker") or []
            cands, tam = radar(tick, analisados, agora)
            if SO_FIXOS:                                           # 01/12: só o ouro — o texto antigo ("115 ativos") confundia o painel
                papel("radar", "modo só ouro: " + (", ".join(c["nome"] for c in cands) + " escolhido" if cands else f"esperando {LEITURA_FIXO_S} s desde a última leitura"))
            else:
                papel("radar", f"{sum(tam.values())} ativos ao vivo ({tam['cripto']} cripto, {tam['memecoins']} memecoins, {tam['forex']} forex); "
                               f"lendo agora: {', '.join(c['nome'] for c in cands) or 'nenhum novo'}")
            novos = [c for c in cands if c["base"] not in radar_ant]  # 01/12 (dono: setas repetitivas): UMA ação por volta, só se a lista mudou
            if novos:
                acao("radar", "escolher", f"escolheu {len(novos)}: " + ", ".join(c["nome"] for c in novos), novos[0]["base"], novos[0]["preco"])
            st["funil"]["escolhidos"] += len(cands)
            for c in cands:
                acao("radar", "olhar", f"olhando o preço de {c['nome']} {c['preco']:g}", c["base"], c["preco"])
            for c in cands:
                msg("radar", "analista", f"leia {c['nome']} ({c['seg']}, {c['var24h']:+.2f}% em 24 h)", {"base": c["base"], "preco": c["preco"]})
            radar_ant.clear()
            radar_ant.update(c["base"] for c in cands)
            prt = prot.avaliar(fechadas, float(conta.get("capital_inicial") or 10))
            abertas = {**abertas, **pendentes(agora)}                  # 30/11: ordem a caminho conta como posição (passou de 3 com 4)
            if cands:                                              # 01/12: sem ativo na volta, não sobrescreve com "lendo em paralelo:" vazio
                papel("analista", f"lendo em paralelo: {', '.join(c['nome'] for c in cands)}")
            st["lendo"] = [{"base": c["base"], "nome": c["nome"]} for c in cands]
            if cands:
                st["foco"] = {"t": time.time(), "base": cands[0]["base"], "nome": cands[0]["nome"], "acao": "Lendo " + cands[0]["nome"]}
            salvar(True)
            from concurrent.futures import ThreadPoolExecutor

            def _ler(c):
                try:
                    if PRESENTE and c["base"] in FIXOS:
                        return c, PR.analisar(c["base"]), None
                    return c, analisar(chk, c["base"]), None
                except Exception as ex:
                    return c, None, ex
            with ThreadPoolExecutor(PARALELO) as ex_:
                lidos = list(ex_.map(_ler, cands))
            for c, d, erro in lidos:
                if not ler_cmd().get("ligada"):
                    break
                analisados[c["base"]] = time.time()
                if erro or not d:
                    papel("analista", f"{c['nome']}: leitura falhou ({type(erro).__name__})")
                    continue
                v2 = (d.get("v2") or {}).get("15m") or {}
                resumo = (f"{c['nome']} {d['preco']:g}: " + (f"{d['lado'].upper()} com {d['evento']}" if d["lado"] else "sem entrada") +
                          f" | estado {v2.get('estado', '?')}, força {d['forca']:.2f}×, livro {d['livro']:.2f}×")
                st["analises"][c["base"]] = {"t": time.time(), "base": c["base"], "nome": c["nome"], "seg": c["seg"], "preco": d["preco"], "var24h": c["var24h"],
                                             "raciocinio": d.get("raciocinio"), "votos": d.get("votos"), "v4_p": d.get("v4_p"),
                                             "lado": d["lado"], "evento": d.get("evento"), "modo": d.get("modo"), "estado": v2.get("estado"), "local": v2.get("local"),
                                             "forca": round(d["forca"], 2), "livro": round(d["livro"], 2), "sup": d.get("sup"), "res": d.get("res"),
                                             "barreiras": d["barreiras"], "atr15": d.get("atr15")}
                papel("analista", resumo)
                if not SECO:
                    vt = d.get("votos") or {}
                    fl = next((i for i in vt.get("itens", []) if i.get("nome") == "Fluxo"), {})
                    try:
                        sombra.registrar({"t": time.time(), "base": c["base"], "seg": c["seg"], "preco": d["preco"], "atr15": d.get("atr15"),
                                          "var24h": c["var24h"], "lado": d["lado"], "modo": d.get("modo"), "estado": v2.get("estado"),
                                          "votos": vt.get("passaram"), "v4_p": d.get("v4_p"),
                                          "forca": round(d["forca"], 3), "livro": round(d["livro"], 3),  # 01/12 (H100): medir as barreiras sem histórico
                                          "barreiras": {k: list(v) for k, v in (d.get("veredito") or {}).items()}, "fluxo_ok": fl.get("ok") if fl and "sem dados" not in str(fl.get("motivo")) else None})
                    except OSError:
                        pass
                st["funil"]["lidos"] += 1
                acao("analista", "ler", resumo, c["base"], d["preco"], d["lado"])   # cada leitura real (moedas mudam a cada volta)
                a15, lmm = d.get("atr15"), v2.get("longe_mma20_atr")             # 01/12 (dono: "a seta vai para onde o agente olhar"):
                for rot, px in (("resistência", d.get("res")), ("suporte", d.get("sup")),   # os níveis que o Analista calculou NESTA leitura
                                ("MMA20", d["preco"] - lmm * a15 if isinstance(lmm, (int, float)) and isinstance(a15, (int, float)) else None),
                                ("preço", d["preco"])):
                    if isinstance(px, (int, float)) and px > 0:
                        acao("analista", "olhar", f"olhando {rot} {px:g}", c["base"], px)
                rc = d.get("raciocinio") or {}
                if d["lado"]:
                    msg("analista", "risco", f"{c['nome']}: {d['lado'].upper()} com {d.get('evento')} — {rc.get(d['lado'], {}).get('passam')}/5 condições; avalie stop e alvo",
                        {"base": c["base"], "lado": d["lado"], "preco": d["preco"], "sup": d.get("sup"), "res": d.get("res"), "atr15": d.get("atr15")})
                else:
                    melhor = max(("compra", "venda"), key=lambda l: rc.get(l, {}).get("passam", 0))
                    falta = (rc.get(melhor) or {}).get("falta") or []
                    msg("analista", "juiz", f"{c['nome']}: sem entrada. Mais perto: {melhor} ({(rc.get(melhor) or {}).get('passam', 0)}/5); falta: "
                        + ("; ".join(falta[:2]) or "—") + ". Guarde na sombra.", {"base": c["base"], "compra": (rc.get("compra") or {}).get("passam"),
                                                                              "venda": (rc.get("venda") or {}).get("passam")})
                st["candidato"] = {"t": time.time(), "base": c["base"], "nome": c["nome"], "seg": c["seg"], "preco": d["preco"],
                                   "votos": d.get("votos"), "evento": d.get("evento"), "modo": d.get("modo")}
                st["foco"] = {"t": time.time(), "base": c["base"], "nome": c["nome"],
                              "acao": (("Comprando " if d["lado"] == "compra" else "Vendendo ") if d["lado"] else "Lendo ") + c["nome"]}
                if not d["lado"] and EXPERIMENTO and not PRESENTE and c["base"] in FIXOS:
                    # 01/12 (dono: "aplique e teste na prática" + "apague todas as regras"): RSI3 + estratégias do catálogo ao vivo, demo.
                    def res_de(nome):
                        tags = ("exp:" + nome,) + (("experimento",) if nome == EXP_NOME else ())
                        fs = [f for f in fechadas if f.get("por") == "mesa" and f.get("conf") in tags and float(f.get("entrada_t") or 0) >= st["exp_desde"]]
                        return len(fs), round(sum(float(f.get("resultado_usd") or 0) for f in fs), 4)
                    cands_exp = []
                    try:
                        v5t, v15t, v1t = velas_t(c["base"], "5m", 160), velas_t(c["base"], "15m", 120), velas_t(c["base"], "1h", 48)
                        sr = sinal_rapido([x[1:] + [0] for x in v5t] + [[0, 0, 0, 0, 0]])
                        if sr:
                            cands_exp.append((EXP_NOME, {"lado": sr["lado"], "stop": sr["stop"], "alvo": sr["alvo"], "prazo_min": 240,
                                                         "evento": f"RSI3 {sr['rsi3']} em 5 min", "chave": f"rsi:{int(time.time() // 300)}"}))
                        cands_exp += EV.sinais(v5t, v15t, v1t, time.time())
                    except Exception as ex_r:
                        papel("analista", f"estratégias ao vivo: velas falharam ({type(ex_r).__name__})")
                    feitos = st.setdefault("exp_chaves", [])
                    tab = st.setdefault("estrategias", {})
                    for nome in (EXP_NOME,) + EV.NOMES:
                        n_, r_ = res_de(nome)
                        tab[nome] = {**tab.get(nome, {}), "fechadas": n_, "resultado": r_, "ligada": True}
                    st["exp_resultado"] = sum(x["resultado"] for x in tab.values())
                    st["exp_info"] = {**(getattr(sinal_rapido, "ultimo", None) or {}), "nome": EXP_NOME, "limite": EXP_LIMITE_USD,
                                      "baixo": EXP_RSI_BAIXO, "alto": EXP_RSI_ALTO, "fechadas": tab[EXP_NOME]["fechadas"], "resultado": tab[EXP_NOME]["resultado"]}
                    for nome, sg in cands_exp:
                        tab[nome]["ultimo"] = {"t": time.time(), "lado": sg["lado"], "evento": sg["evento"]}
                        if sg["chave"] in feitos:
                            continue
                        feitos.append(sg["chave"])
                        del feitos[:-200]
                        d.update(lado=sg["lado"], modo="experimento", evento=f"{nome}: {sg['evento']}", conf_tag="exp:" + nome,
                                 plano_fixo={"stop": sg["stop"], "alvo": sg["alvo"], "prazo_min": sg["prazo_min"]})
                        resumo = f"{c['nome']} {d['preco']:g}: {sg['lado'].upper()} por {nome} ({sg['evento']})"
                        papel("analista", resumo)
                        acao("analista", "ler", resumo, c["base"], d["preco"], d["lado"])
                        break
                if not d["lado"]:
                    continue
                evento("analista", resumo, "achado")
                st["funil"]["achados"] += 1
                plano, veto = risco(d, abertas, prt)
                if veto:
                    txt = f"VETO {c['nome']} {d['lado']}: {veto}"
                    papel("risco", txt)
                    acao("risco", "vetar", txt, c["base"], d.get("sup") if d["lado"] == "compra" else d.get("res"), d["lado"])
                    evento("risco", txt, "veto")
                    st["funil"]["vetos"] += 1
                    msg("risco", "analista", txt, {"base": c["base"], "lado": d["lado"]})
                    livro.registrar("recusa", txt)
                    continue
                txt = f"APROVA {c['nome']} {d['lado']}: stop {plano['stop']:.2%}, alvo {plano['alvo']:.2%}, risco {RISCO:.0%} da carteira"
                papel("risco", txt)
                acao("risco", "aprovar", txt, c["base"], d.get("sup") if d["lado"] == "compra" else d.get("res"), d["lado"])
                evento("risco", txt, "aprova")
                st["funil"]["aprovados"] += 1
                msg("risco", "operador", txt + " — pode clicar", {"base": c["base"], "lado": d["lado"], **plano})
                if SECO:
                    papel("operador", f"(teste) mandaria {d['lado']} {c['nome']} ao motor; nada enviado")
                    evento("operador", f"(teste) ordem NÃO enviada: {d['lado']} {c['nome']}", "ordem")
                    continue
                o = executar(d, plano, time.time())
                txt = f"ORDEM {o['id']}: {d['lado']} {c['nome']} perto de {d['preco']:g} → motor da corretora (stop {plano['stop']:.2%}, alvo {plano['alvo']:.2%})"
                papel("operador", txt)
                acao("operador", "clicar", txt, c["base"], d["preco"], d["lado"])
                evento("operador", txt, "ordem")
                st["funil"]["ordens"] += 1
                msg("operador", "vigia", f"ordem {o['id']} enviada: {d['lado']} {c['nome']} — vigie stop {plano['stop']:.2%} e alvo {plano['alvo']:.2%}", {"ordem": o["id"], "base": c["base"]})
                livro.registrar("ordem", txt, {"ordem": o["id"], "par": o["moeda"]})
                abertas = {**abertas, o["moeda"]: {"lado": d["lado"]}}       # não abre duas no mesmo ativo nesta volta
            est = _json(ORDENS_EST, {}) or {}
            ult = sorted(((k, v) for k, v in est.items()), key=lambda kv: -float(kv[1].get("t") or 0))[:1]
            if ult and agora - float(ult[0][1].get("t") or 0) < 600:
                papel("operador", f"ordem {ult[0][0]}: {ult[0][1].get('estado')} {str(ult[0][1].get('texto') or '')[:80]}")
            if PRESENTE:                                           # 04/12: o Vigia da checagem lia dias de velas; a posição sai no stop, alvo ou prazo
                saidas, leituras, checados = [], [f"{nome_curto(k[:-4])}: stop, alvo e prazo vigiados na corretora"
                                                  for k in (conta.get("abertas") or {})], []
                vigiar.olhares = []
            else:
                saidas, leituras, checados = vigiar(chk, conta.get("abertas") or {}, ultimo_vigia, agora)
            for b in checados:
                acao("vigia", "checar", f"conferiu {nome_curto(b)}", b)
            for b, rot, px in getattr(vigiar, "olhares", []):
                acao("vigia", "olhar", f"olhando {rot}", b, px)
            papel("vigia", " | ".join(leituras) if leituras else (f"{len(abertas)} posição(ões) aberta(s)" if abertas else "nenhuma posição aberta"))
            for par, motivo, out in saidas:
                evento("vigia", f"SAIR {nome_curto(par[:-4])}: {motivo}", "saida")
                msg("vigia", "juiz", f"mandei sair de {nome_curto(par[:-4])}: {motivo}", {"par": par})
                acao("vigia", "sair", f"mandou sair de {nome_curto(par[:-4])}", par[:-4])
                livro.registrar("saida", f"pedido de saída {par}: {motivo}")
            if not st["papeis"]["juiz"]["t"] or agora - st["papeis"]["juiz"]["t"] > 120:
                tot = lambda pl: (sum(v["n"] for v in pl.values()), sum(v["ganhas"] for v in pl.values()), sum(v["resultado"] for v in pl.values()))
                n_, g_, r_ = tot(st["placar"])
                nh, gh, rh = tot(st.get("placar_hoje") or {})
                papel("juiz", f"placar desde {time.strftime('%d/%m %H:%M', time.gmtime(st['funil_desde']))} UTC: {n_} op, {g_} ganhas, {r_:+.4f} US$"
                              f" · hoje: {nh} op, {gh} ganhas, {rh:+.4f} US$")
            if not SECO and agora - ult_sombra[0] > 60:              # ⚖️ Juiz: rotula casos vencidos e refaz o placar da sombra
                ult_sombra[0] = agora
                try:
                    n_rot = sombra.rotular(max_n=12)
                    st["sombra"] = sombra.relatorio()
                    if n_rot:
                        rs = st["sombra"]
                        acao("juiz", "registrar", f"rotulou {n_rot} casos da sombra ({rs['rotulados']} no total)")
                except Exception as ex_s:
                    print(f"sombra: {type(ex_s).__name__}: {ex_s}", flush=True)
        except Exception as ex:
            evento("radar", f"erro na volta: {type(ex).__name__}: {str(ex)[:120]}", "erro")
            if isinstance(ex, REDE):                             # rede fora do ar: uma linha, sem traceback (a volta seguinte tenta de novo)
                print(f"rede: {type(ex).__name__}: {str(ex)[:120]}", flush=True)
            else:
                traceback.print_exc()
        salvar(True)
        time.sleep(PAUSA_S)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] in ("ligar", "desligar", "estado"):
        comando(sys.argv[1])
    else:
        main()
