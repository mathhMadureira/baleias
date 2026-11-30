"""Scanner de oportunidades do agente pessoal de investimentos (WEALTH OPERATOR, 30/11/2026).

Fontes públicas e gratuitas: Banco Central (SGS: Selic meta 432, CDI anual 4389, IPCA 12 meses 13522), Tesouro Transparente
(preços e taxas oficiais do Tesouro Direto) e Yahoo Finance (velas diárias de ações, ETFs e FIIs da B3).
Para cada ativo da B3: momento 12-1 meses (retorno de 12 meses sem o último mês), retorno de 3 meses, distância da média de 200 dias,
volatilidade anual e queda máxima em 12 meses. A ordem do ranking é a do momento 12-1 (fator medido na literatura; H94 testa na B3).
Isto NÃO é recomendação automática: o agente lê, pensa no perfil do dono e propõe com cartão de aprovação.
Uso: python3 -I oportunidades.py [--top 10] → imprime e grava Shared/baleias/wealth/oportunidades.json
"""
import csv
import io
import json
import math
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

SAIDA = Path("/home/servidor-de-producao/OpenBot/Shared/baleias/wealth/oportunidades.json")
UA = {"User-Agent": "Mozilla/5.0"}
TD_CSV = ("https://www.tesourotransparente.gov.br/ckan/dataset/df56aa42-484a-4a59-8184-7676580c81e3/resource/"
          "796d2059-14e9-44e3-80c9-2d9e30b405c1/download/PrecoTaxaTesouroDireto.csv")
ACOES = ["PETR4", "VALE3", "ITUB4", "BBDC4", "BBAS3", "B3SA3", "ABEV3", "WEGE3", "RENT3", "SUZB3", "ELET3", "EQTL3", "PRIO3", "RADL3",
         "RAIL3", "GGBR4", "CSAN3", "VIVT3", "TOTS3", "LREN3", "EMBR3", "BPAC11", "SBSP3", "CMIG4", "JBSS3", "KLBN11", "HAPV3", "ITSA4",
         "CPLE6", "ENEV3", "TIMS3", "CXSE3", "BBSE3", "MULT3", "CYRE3", "VBBR3", "UGPA3", "BRFS3", "CSNA3", "AZZA3"]
ETFS = ["BOVA11", "SMAL11", "IVVB11", "DIVO11", "HASH11", "GOLD11"]
FIIS = ["HGLG11", "KNRI11", "XPML11", "MXRF11", "VISC11", "BTLG11", "KNCR11", "HGRU11", "CPTS11", "XPLG11"]


def _get(url, timeout=20):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
        return r.read()


def macro():
    out = {}
    for nome, cod in (("selic_meta", 432), ("cdi_anual", 4389), ("ipca_12m", 13522)):
        try:
            d = json.loads(_get(f"https://api.bcb.gov.br/dados/serie/bcdata.sgs.{cod}/dados/ultimos/1?formato=json"))[0]
            out[nome] = {"valor": float(d["valor"]), "data": d["data"]}
        except Exception as ex:
            out[nome] = {"erro": str(ex)[:60]}
    return out


def tesouro():
    txt = _get(TD_CSV, timeout=90).decode("latin-1")
    linhas = list(csv.DictReader(io.StringIO(txt), delimiter=";"))
    dt = lambda s: datetime.strptime(s, "%d/%m/%Y")
    ult = max(dt(x["Data Base"]) for x in linhas)
    out = []
    for x in linhas:
        if dt(x["Data Base"]) != ult or not x["Taxa Compra Manha"].strip():
            continue
        taxa = float(x["Taxa Compra Manha"].replace(",", "."))
        if taxa <= 0:
            continue
        out.append({"titulo": x["Tipo Titulo"], "vencimento": x["Data Vencimento"], "taxa_compra": taxa,
                    "preco": float(x["PU Compra Manha"].replace(",", ".") or 0)})
    return ult.strftime("%d/%m/%Y"), sorted(out, key=lambda r: (r["titulo"], dt(r["vencimento"])))


def velas(tk):
    try:
        d = json.loads(_get(f"https://query1.finance.yahoo.com/v8/finance/chart/{tk}.SA?range=2y&interval=1d"))["chart"]["result"][0]
        cl = [c for c in d["indicators"]["quote"][0]["close"] if c]
        return tk, cl
    except Exception:
        return tk, None


def medir(tk, cl, classe):
    if not cl or len(cl) < 260:
        return None
    px = cl[-1]
    mom = cl[-22] / cl[-253] - 1                               # 12-1 meses
    r3 = px / cl[-64] - 1
    mm200 = sum(cl[-200:]) / 200
    rets = [cl[i] / cl[i - 1] - 1 for i in range(len(cl) - 252, len(cl))]
    m = sum(rets) / len(rets)
    vol = math.sqrt(sum((r - m) ** 2 for r in rets) / (len(rets) - 1)) * math.sqrt(252)
    pico, dd = cl[-252], 0.0
    for c in cl[-252:]:
        pico = max(pico, c)
        dd = max(dd, 1 - c / pico)
    return {"ativo": tk, "classe": classe, "preco": round(px, 2), "momento_12_1": round(mom, 4), "ret_3m": round(r3, 4),
            "dist_mm200": round(px / mm200 - 1, 4), "vol_anual": round(vol, 4), "queda_max_12m": round(dd, 4),
            "tendencia": "alta" if px > mm200 else "baixa"}


def main(argv):
    top = int(argv[argv.index("--top") + 1]) if "--top" in argv else 10
    t0 = time.time()
    mc = macro()
    try:
        td_data, td = tesouro()
    except Exception as ex:
        td_data, td = None, [{"erro": str(ex)[:80]}]
    classes = {**{a: "ação" for a in ACOES}, **{a: "ETF" for a in ETFS}, **{a: "FII" for a in FIIS}}
    with ThreadPoolExecutor(8) as ex:
        res = [medir(tk, cl, classes[tk]) for tk, cl in ex.map(velas, classes)]
    res = [r for r in res if r]
    rank = sorted(res, key=lambda r: -r["momento_12_1"])
    ipca = mc.get("ipca_12m", {}).get("valor")
    out = {"t": time.time(), "segundos": round(time.time() - t0, 1), "macro": mc, "tesouro_data": td_data, "tesouro": td,
           "b3_ranking_momento": rank, "lidos": len(res), "pedidos": len(classes)}
    SAIDA.parent.mkdir(parents=True, exist_ok=True)
    SAIDA.write_text(json.dumps(out, ensure_ascii=False, indent=1))
    print(f"MACRO: Selic {mc.get('selic_meta', {}).get('valor')}% | CDI {mc.get('cdi_anual', {}).get('valor')}% a.a. | IPCA 12m {ipca}%")
    chave = ("Tesouro Selic", "Tesouro Prefixado", "Tesouro IPCA+")                  # só os títulos principais (sem juros semestrais)
    print(f"TESOURO DIRETO ({td_data}): " + " | ".join(f"{r['titulo']} {r['vencimento'][-4:]}: {r['taxa_compra']:.2f}%"
                                                    for r in td if r.get("titulo") in chave))
    print("  (Selic = CDI + taxa; IPCA+ = inflação + taxa; Prefixado = taxa fixa ao ano. Régua mínima: CDI.)")
    print("H94 (momento 12-1 na B3, 2014–2026): top 5 rendeu 23,5% a.a. contra 16,7% (pesos iguais) e 10,8% (BOVA11), mas caiu até 42%"
          " e na 2ª metade rendeu 8,4% a.a., abaixo do CDI. É UM critério, não garantia.")
    print(f"B3 — {len(res)} de {len(classes)} ativos lidos; maiores momentos 12-1 (tendência = preço vs média de 200 dias):")
    for r in rank[:top]:
        print(f"  {r['ativo']:7s} {r['classe']:4s} R$ {r['preco']:>8.2f} | 12-1 {r['momento_12_1']:+.1%} | 3m {r['ret_3m']:+.1%} | "
              f"{r['tendencia']} ({r['dist_mm200']:+.1%} da MM200) | vol {r['vol_anual']:.0%} | queda máx. {r['queda_max_12m']:.0%}")
    print("  ... piores: " + ", ".join(f"{r['ativo']} {r['momento_12_1']:+.0%}" for r in rank[-3:]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
