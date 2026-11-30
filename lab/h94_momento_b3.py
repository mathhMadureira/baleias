"""H94 (30/11/2026): momento 12-1 nas 40 ações líquidas da B3 (top 5, mensal) contra pesos iguais, BOVA11 e CDI.
Pré-registro em lab/PROTOCOLO_LAB.md (H94). Uso: python3 -m lab.h94_momento_b3 → dados/lab/h94_momento_b3.json"""
import json
import math
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "mesa" / "wealth"))
from oportunidades import ACOES  # noqa: E402

SAIDA = RAIZ / "dados" / "lab" / "h94_momento_b3.json"
UA = {"User-Agent": "Mozilla/5.0"}
TOP, CUSTO = 5, 0.001


def mensal(tk):
    u = f"https://query1.finance.yahoo.com/v8/finance/chart/{tk}?period1=1388534400&period2=9999999999&interval=1mo&events=div,splits"
    d = json.loads(urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=30).read())["chart"]["result"][0]
    adj = (d["indicators"].get("adjclose") or [{}])[0].get("adjclose") or d["indicators"]["quote"][0]["close"]
    out = {}
    for t, c in zip(d["timestamp"], adj):
        if c:
            m = datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m")
            out[m] = c
    return out


def cdi_mensal():
    d = json.loads(urllib.request.urlopen(urllib.request.Request(
        "https://api.bcb.gov.br/dados/serie/bcdata.sgs.4391/dados?formato=json&dataInicial=01/01/2014", headers=UA), timeout=30).read())
    return {f"{x['data'][6:10]}-{x['data'][3:5]}": float(x["valor"]) / 100 for x in d}


def stats(rets, cdi):
    n = len(rets)
    acum = 1.0
    pico, dd = 1.0, 0.0
    for r in rets:
        acum *= 1 + r
        pico = max(pico, acum)
        dd = max(dd, 1 - acum / pico)
    anual = acum ** (12 / n) - 1
    ex = [r - c for r, c in zip(rets, cdi)]
    m = sum(ex) / n
    dp = math.sqrt(sum((x - m) ** 2 for x in ex) / (n - 1))
    return {"meses": n, "ret_anual": round(anual, 4), "acumulado": round(acum - 1, 4), "sharpe_cdi": round(m / dp * math.sqrt(12), 3), "queda_max": round(dd, 4)}


def main():
    px = {}
    for tk in ACOES:
        try:
            px[tk] = mensal(tk + ".SA")
        except Exception as ex:
            print(tk, "sem dados", ex)
    bova = mensal("BOVA11.SA")
    cdi = cdi_mensal()
    meses = sorted({m for s in px.values() for m in s})[:-1]          # tira o mês corrente (incompleto)
    cart, ew, bv, cd, ant = [], [], [], [], set()
    for k in range(13, len(meses) - 1):
        m, prox = meses[k], meses[k + 1]
        elig = [t for t in px if all(x in px[t] for x in (meses[k - 12], meses[k - 1], m, prox))]
        if len(elig) < 15 or m not in bova or prox not in bova or prox not in cdi:
            continue
        mom = {t: px[t][meses[k - 1]] / px[t][meses[k - 12]] - 1 for t in elig}
        top = sorted(elig, key=lambda t: -mom[t])[:TOP]
        giro = len(set(top) - ant) / TOP
        ant = set(top)
        r = {t: px[t][prox] / px[t][m] - 1 for t in elig}
        cart.append(sum(r[t] for t in top) / TOP - CUSTO * giro * 2)
        ew.append(sum(r.values()) / len(r))
        bv.append(bova[prox] / bova[m] - 1)
        cd.append(cdi[prox])
    h = len(cart) // 2
    res = {"carteira_top5": stats(cart, cd), "pesos_iguais_40": stats(ew, cd), "bova11": stats(bv, cd),
           "cdi": {"ret_anual": round(math.prod(1 + c for c in cd) ** (12 / len(cd)) - 1, 4)},
           "metade1": {"top5": stats(cart[:h], cd[:h])["ret_anual"], "pesos_iguais": stats(ew[:h], cd[:h])["ret_anual"]},
           "metade2": {"top5": stats(cart[h:], cd[h:])["ret_anual"], "pesos_iguais": stats(ew[h:], cd[h:])["ret_anual"]},
           "acoes_com_dados": len(px)}
    c, e, b = res["carteira_top5"], res["pesos_iguais_40"], res["bova11"]
    res["passa"] = (c["ret_anual"] > e["ret_anual"] and c["ret_anual"] > b["ret_anual"] and c["sharpe_cdi"] > e["sharpe_cdi"]
                    and res["metade1"]["top5"] > res["metade1"]["pesos_iguais"] and res["metade2"]["top5"] > res["metade2"]["pesos_iguais"])
    SAIDA.parent.mkdir(parents=True, exist_ok=True)
    SAIDA.write_text(json.dumps(res, indent=1))
    print(json.dumps(res, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
