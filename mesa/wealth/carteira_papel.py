"""Carteira NO PAPEL do agente pessoal de investimentos (30/11/2026: "a corretora será por último").

Enquanto o dono não escolhe a corretora, cada proposta APROVADA entra aqui com o preço real da B3 (Yahoo Finance) no momento,
para formar o histórico do agente antes do dinheiro real. Capital simulado inicial: R$ 10.000. Sem custo de corretagem;
emolumentos B3 ~0,03% por lado descontados.
Uso: python3 -I carteira_papel.py ver
     python3 -I carteira_papel.py comprar <ATIVO> <valor_R$> "<motivo>"
     python3 -I carteira_papel.py vender <ATIVO> "<motivo>"          (vende a posição inteira)
"""
import json
import sys
import time
import urllib.request
from pathlib import Path

ARQ = Path("/home/servidor-de-producao/OpenBot/Shared/baleias/wealth/carteira_papel.json")
CAPITAL, TAXA = 10_000.0, 0.0003


def preco(tk):
    u = f"https://query1.finance.yahoo.com/v8/finance/chart/{tk.upper()}.SA?range=1d&interval=1m"
    d = json.loads(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=20).read())
    return float(d["chart"]["result"][0]["meta"]["regularMarketPrice"])


def referencias(inicio):
    """BOVA11 (Ibovespa) e CDI acumulados desde o início da carteira, com dado público (Yahoo e Banco Central). Vazio se faltar dado."""
    out = {}
    try:
        u = f"https://query1.finance.yahoo.com/v8/finance/chart/BOVA11.SA?period1={int(inicio) - 86400 * 4}&period2={int(time.time())}&interval=1d"
        d = json.loads(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=20).read())["chart"]["result"][0]
        cl = [x for x, t in zip(d["indicators"]["quote"][0]["close"], d["timestamp"]) if x]
        ts = [t for x, t in zip(d["indicators"]["quote"][0]["close"], d["timestamp"]) if x]
        base = [x for x, t in zip(cl, ts) if t < inicio] or cl[:1]   # 01/12 (bug achado pelo Wealth Operator): último fechamento ANTES do início
        out["BOVA11"] = cl[-1] / base[-1] - 1
    except Exception:
        pass
    try:
        dias = max(0.0, (time.time() - inicio) / 86400)
        cdi = json.loads(urllib.request.urlopen(urllib.request.Request(
            "https://api.bcb.gov.br/dados/serie/bcdata.sgs.4389/dados/ultimos/1?formato=json", headers={"User-Agent": "Mozilla/5.0"}), timeout=20).read())
        out["CDI"] = (1 + float(cdi[0]["valor"]) / 100) ** (dias / 365) - 1
    except Exception:
        pass
    return out


def ler(arq=None):
    arq = arq or ARQ
    try:
        return json.loads(arq.read_text())
    except (OSError, ValueError):
        return {"inicio": time.time(), "capital": CAPITAL, "caixa": CAPITAL, "posicoes": {}, "historico": []}


def salvar(c, arq=None):
    arq = arq or ARQ
    arq.parent.mkdir(parents=True, exist_ok=True)
    arq.write_text(json.dumps(c, ensure_ascii=False, indent=1))


def comprar(c, tk, valor, motivo, px):
    tk = tk.upper()
    if valor <= 0 or valor > c["caixa"]:
        raise ValueError(f"valor {valor:.2f} fora do caixa ({c['caixa']:.2f})")
    qtd = valor * (1 - TAXA) / px
    p = c["posicoes"].get(tk, {"qtd": 0.0, "custo": 0.0})
    p["qtd"] += qtd
    p["custo"] += valor
    c["posicoes"][tk] = p
    c["caixa"] -= valor
    c["historico"].append({"t": time.time(), "op": "compra", "ativo": tk, "valor": round(valor, 2), "preco": px, "motivo": motivo})
    return qtd


def vender(c, tk, motivo, px):
    tk = tk.upper()
    p = c["posicoes"].pop(tk, None)
    if not p:
        raise ValueError(f"sem posição em {tk}")
    bruto = p["qtd"] * px * (1 - TAXA)
    c["caixa"] += bruto
    c["historico"].append({"t": time.time(), "op": "venda", "ativo": tk, "valor": round(bruto, 2), "preco": px,
                           "resultado": round(bruto - p["custo"], 2), "motivo": motivo})
    return bruto - p["custo"]


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    c = ler()
    if not ARQ.exists():                                    # 01/12 (bug achado pelo Wealth Operator): sem isto o início renascia a cada "ver"
        salvar(c)
    if argv[1] == "comprar":
        px = preco(argv[2])
        q = comprar(c, argv[2], float(argv[3]), argv[4] if len(argv) > 4 else "", px)
        salvar(c)
        print(f"COMPRA no papel: {q:.4f} {argv[2].upper()} a R$ {px:.2f} (R$ {float(argv[3]):.2f}); caixa R$ {c['caixa']:.2f}")
        return 0
    if argv[1] == "vender":
        px = preco(argv[2])
        r = vender(c, argv[2], argv[3] if len(argv) > 3 else "", px)
        salvar(c)
        print(f"VENDA no papel: {argv[2].upper()} a R$ {px:.2f}, resultado R$ {r:+.2f}; caixa R$ {c['caixa']:.2f}")
        return 0
    if argv[1] == "ver":
        total = c["caixa"]
        print(f"CARTEIRA NO PAPEL (capital R$ {c['capital']:.2f}) | caixa R$ {c['caixa']:.2f}")
        for tk, p in c["posicoes"].items():
            try:
                v = p["qtd"] * preco(tk)
            except Exception:
                v = p["custo"]
            total += v
            print(f"  {tk:7s} custo R$ {p['custo']:.2f} | agora R$ {v:.2f} ({v / p['custo'] - 1:+.1%})")
        print(f"PATRIMÔNIO R$ {total:.2f} ({total / c['capital'] - 1:+.2%} desde o início)")
        ref = referencias(c["inicio"])                       # 30/11 (livro ML High-Risk, cap. 3): sempre contra uma referência simples
        if ref:
            print("REFERÊNCIAS no mesmo período: " + " | ".join(f"{k} {v:+.2%}" for k, v in ref.items())
                  + f" | carteira − BOVA11 {total / c['capital'] - 1 - ref.get('BOVA11', 0):+.2%}")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
