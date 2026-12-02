"""Memecoins novas da Solana NO PAPEL pela DexScreener (02/12/2026, dono: "memes recém-lançadas dão muito dinheiro; sem centavinho").
O pump.fun fechou a API de lista e de consulta por moeda (404); a DexScreener é pública e dá descoberta + preço em lote.
Preços reais, dinheiro simulado. Nenhuma carteira, nenhuma chave, nenhuma transação.
  descoberta (60 s): token-profiles/latest + token-boosts/latest da Solana
  preço (10 s): /tokens/v1/solana/{até 30 endereços}
  ENTRA se: liquidez ≥ LIQ_MIN, idade entre IDADE_MIN e IDADE_MAX, compras > vendas em 5 min, +3% a +25% em 5 min,
            menos de +200% em 1 h (não persegue topo), valor de mercado ≤ FDV_MAX
  SAI por: stop −7%, alvo +15%, stop móvel (depois de +8% guarda 60% do pico), prazo 30 min, liquidez caindo 30%
  Custo simulado: 2% por lado (taxa + escorregão em pool pequeno).
Estado: Shared/baleias/pump/estado_dex.json. Uso: python3 -u motor_dex.py"""
import json
import time
import urllib.request
from pathlib import Path

PASTA = Path("/home/servidor-de-producao/OpenBot/Shared/baleias/pump")
EST = PASTA / "estado_dex.json"
DEX = "https://api.dexscreener.com"
UA = {"User-Agent": "Mozilla/5.0"}
CAPITAL, POS_USD, MAX_POS = 10.0, 2.0, 3
CUSTO_LADO = 0.02
LIQ_MIN, FDV_MAX = 20_000, 5_000_000
IDADE_MIN, IDADE_MAX = 10 * 60, 24 * 3600
SOBE_5M_MIN, SOBE_5M_MAX, SOBE_1H_MAX = 3.0, 25.0, 200.0
STOP, ALVO, ARMA, GUARDA, PRAZO_S, LIQ_QUEDA = 0.07, 0.15, 0.08, 0.60, 30 * 60, 0.30
DESCOBRE_S, PRECO_S, ESFRIA_S = 60, 10, 30 * 60


def _get(url, t=15):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=t) as r:
        return json.load(r)


def carregar():
    try:
        return json.loads(EST.read_text())
    except (OSError, ValueError):
        return {"inicio": time.time(), "capital": CAPITAL, "caixa": CAPITAL, "patrimonio": CAPITAL, "abertas": {}, "fechadas": [],
                "conhecidas": {}, "eventos": [], "vetadas": {}}


def salvar(e):
    tmp = EST.with_suffix(".tmp")
    tmp.write_text(json.dumps(e, ensure_ascii=False))
    tmp.replace(EST)


def anotar(e, texto):
    e["eventos"].append({"t": time.time(), "texto": texto})
    e["eventos"] = e["eventos"][-200:]
    print(time.strftime("%H:%M:%S"), texto, flush=True)


def descobrir(e, agora):
    novos = 0
    for caminho in ("/token-profiles/latest/v1", "/token-boosts/latest/v1"):
        try:
            for x in _get(DEX + caminho) or []:
                if x.get("chainId") == "solana" and x.get("tokenAddress") and x["tokenAddress"] not in e["conhecidas"]:
                    e["conhecidas"][x["tokenAddress"]] = {"visto": agora}
                    novos += 1
        except Exception as ex:
            print(f"descoberta {caminho} falhou: {type(ex).__name__}", flush=True)
    for m in [m for m, x in e["conhecidas"].items() if agora - x["visto"] > IDADE_MAX and m not in e["abertas"]]:
        e["conhecidas"].pop(m, None)
    return novos


def ler(mints):
    """{mint: par mais líquido} para até 30 endereços por chamada."""
    out = {}
    for i in range(0, len(mints), 30):
        for p in _get(f"{DEX}/tokens/v1/solana/{','.join(mints[i:i + 30])}") or []:
            m = (p.get("baseToken") or {}).get("address")
            liq = float((p.get("liquidity") or {}).get("usd") or 0)
            if m and (m not in out or liq > float((out[m].get("liquidity") or {}).get("usd") or 0)):
                out[m] = p
    return out


def dados(p):
    tx = (p.get("txns") or {}).get("m5") or {}
    ch = p.get("priceChange") or {}
    return {"preco": float(p.get("priceUsd") or 0), "liq": float((p.get("liquidity") or {}).get("usd") or 0), "fdv": float(p.get("fdv") or 0),
            "compras5": int(tx.get("buys") or 0), "vendas5": int(tx.get("sells") or 0), "m5": float(ch.get("m5") or 0), "h1": float(ch.get("h1") or 0),
            "criado": float(p.get("pairCreatedAt") or 0) / 1000, "simbolo": (p.get("baseToken") or {}).get("symbol"), "url": p.get("url")}


def fechar(e, m, px, motivo, agora):
    p = e["abertas"].pop(m)
    bruto = px / p["entrada"] - 1
    saida_usd = p["usd"] * (1 + bruto) * (1 - CUSTO_LADO)
    r = saida_usd - p["usd"]
    e["caixa"] += saida_usd
    e["fechadas"].append({"mint": m, "symbol": p["simbolo"], "entrada": p["entrada"], "saida": px, "ret": round(bruto, 4), "resultado_usd": round(r, 4),
                          "motivo": motivo, "entrada_t": p["t"], "saida_t": agora, "url": p.get("url")})
    e["fechadas"] = e["fechadas"][-300:]
    anotar(e, f"{'🟢' if r > 0 else '🔴'} SAIU de {p['simbolo']} ({motivo}): {bruto:+.1%}, {r:+.2f} US$ (papel)")


def passo(e, lidos, agora):
    for m, p in list(e["abertas"].items()):
        d = lidos.get(m)
        if not d or d["preco"] <= 0:
            continue
        ret = d["preco"] / p["entrada"] - 1
        p["pico"] = max(p.get("pico", 0.0), ret)
        p["preco"], p["resultado"] = d["preco"], round(p["usd"] * ret, 4)
        if ret <= -STOP:
            fechar(e, m, d["preco"], f"stop −{STOP:.0%}", agora)
        elif ret >= ALVO:
            fechar(e, m, d["preco"], f"alvo +{ALVO:.0%}", agora)
        elif p["pico"] >= ARMA and ret <= GUARDA * p["pico"]:
            fechar(e, m, d["preco"], f"stop móvel (pico {p['pico']:+.1%})", agora)
        elif agora - p["t"] >= PRAZO_S:
            fechar(e, m, d["preco"], "prazo 30 min", agora)
        elif d["liq"] < (1 - LIQ_QUEDA) * p["liq"]:
            fechar(e, m, d["preco"], "liquidez caiu 30%", agora)
    if len(e["abertas"]) >= MAX_POS or e["caixa"] < POS_USD:
        return
    recentes = {f["mint"] for f in e["fechadas"] if agora - f["saida_t"] < ESFRIA_S}
    cands = []
    for m, d in lidos.items():
        if m in e["abertas"] or m in recentes or d["preco"] <= 0:
            continue
        idade = agora - d["criado"] if d["criado"] else None
        motivo = None
        if d["liq"] < LIQ_MIN:
            motivo = f"liquidez US$ {d['liq']:,.0f}"
        elif idade is None or not IDADE_MIN <= idade <= IDADE_MAX:
            motivo = "idade fora de 10 min–24 h"
        elif d["fdv"] > FDV_MAX:
            motivo = f"valor de mercado US$ {d['fdv']:,.0f}"
        elif d["compras5"] <= d["vendas5"]:
            motivo = "vendas ≥ compras em 5 min"
        elif not SOBE_5M_MIN <= d["m5"] <= SOBE_5M_MAX:
            motivo = f"{d['m5']:+.1f}% em 5 min"
        elif d["h1"] > SOBE_1H_MAX:
            motivo = f"{d['h1']:+.0f}% em 1 h (topo)"
        if motivo:
            continue
        cands.append((d["m5"], m, d))
    for _, m, d in sorted(cands, reverse=True)[:MAX_POS - len(e["abertas"])]:
        if e["caixa"] < POS_USD:
            break
        e["caixa"] -= POS_USD
        e["abertas"][m] = {"simbolo": d["simbolo"], "entrada": d["preco"] * (1 + CUSTO_LADO), "usd": POS_USD, "t": agora, "liq": d["liq"],
                           "pico": 0.0, "url": d["url"], "motivo": f"+{d['m5']:.1f}% em 5 min, {d['compras5']} compras × {d['vendas5']} vendas, liquidez US$ {d['liq']:,.0f}"}
        anotar(e, f"🟢 ENTROU em {d['simbolo']} (papel): US$ {POS_USD:.2f}; +{d['m5']:.1f}% em 5 min, {d['compras5']}×{d['vendas5']} negócios, "
                  f"liquidez US$ {d['liq']:,.0f}, mercado US$ {d['fdv']:,.0f}")


def patrimonio(e):
    return round(e["caixa"] + sum(p["usd"] * (1 + (p.get("preco", p["entrada"]) / p["entrada"] - 1)) * (1 - CUSTO_LADO) for p in e["abertas"].values()), 4)


def main():
    e = carregar()
    ult_desc = 0.0
    while True:
        t0 = time.time()
        try:
            if t0 - ult_desc >= DESCOBRE_S:
                descobrir(e, t0)
                ult_desc = t0
            mints = sorted(set(e["conhecidas"]) | set(e["abertas"]))
            lidos = {m: dados(p) for m, p in ler(mints).items()} if mints else {}
            passo(e, lidos, t0)
            e["patrimonio"], e["atualizado"], e["lidas"] = patrimonio(e), t0, len(lidos)
            salvar(e)
        except Exception as ex:
            print(f"erro: {type(ex).__name__}: {str(ex)[:150]}", flush=True)
        time.sleep(max(1, PRECO_S - (time.time() - t0)))


if __name__ == "__main__":
    main()
