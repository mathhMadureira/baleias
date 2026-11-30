"""H98 (30/11/2026): os candidatos H86 e H91 com erros agrupados no tempo (média por dia UTC e por hora).
Pré-registro em lab/PROTOCOLO_LAB.md (H98). Mesmas moedas e regras; as velas são as de hoje (janela ~3 dias depois da H86), por isso
o t "por sinal" é recalculado nos MESMOS dados para comparar com o t agrupado.
Uso: python3 -m lab.h98_independencia → dados/lab/h98_independencia.json"""
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "mesa"))
sys.path.insert(0, str(RAIZ))
import padroes as P  # noqa: E402
from lab import h91_velez as H91  # noqa: E402
from lab.h85_padroes import velas as velas85  # noqa: E402

SAIDA = RAIZ / "dados" / "lab" / "h98_independencia.json"


def stats(xs):
    n = len(xs)
    if n < 2:
        return {"n": n}
    m = sum(xs) / n
    dp = math.sqrt(sum((x - m) ** 2 for x in xs) / (n - 1))
    return {"n": n, "media_pct": round(m * 100, 4), "t": round(m / (dp / math.sqrt(n)), 2) if dp else None}


def agrupado(pares, seg):
    g = defaultdict(list)
    for t, x in pares:
        g[int(t // seg)].append(x)
    chaves = sorted(g)
    medias = [sum(g[k]) / len(g[k]) for k in chaves]
    h = len(medias) // 2
    return {**stats(medias), "metade1_pct": stats(medias[:h]).get("media_pct"), "metade2_pct": stats(medias[h:]).get("media_pct")}


def candidato_h86():
    moedas = json.loads((RAIZ / "dados" / "lab" / "h86_livro.json").read_text())["moedas"]
    pares = []
    for m in moedas:
        try:
            v = velas85(m, "1h")
        except Exception as ex:
            print(m, "sem velas", ex)
            continue
        for s in P.sinais_livro(v):
            if s["padrao"] == "Estrela da tarde" and s["lado"] == "venda" and s["contexto"] == "contra":
                r = P.simular(v, s)
                if r:
                    pares.append((s["t"], r["liq"]))
    return pares


def candidato_h91():
    moedas = json.loads((RAIZ / "dados" / "lab" / "h90_velez.json").read_text())["moedas"]
    pares = []
    for m in moedas:
        try:
            v = H91.velas(m, "1h")
        except Exception as ex:
            print(m, "sem velas", ex)
            continue
        for s in H91.sinais(v):
            if s["setup"].startswith("Lei 4") and s["lado"] == "venda":
                r = H91.simular(v, s, "G2")
                if r is not None:
                    pares.append((v[s["i"]][0], r))
    return pares


def main():
    out = {}
    for nome, f in (("H86 estrela da tarde venda contra 1h", candidato_h86), ("H91 Lei 4 venda 1h G2", candidato_h91)):
        pares = sorted(f())
        xs = [x for _, x in pares]
        h = len(xs) // 2
        out[nome] = {"por_sinal": {**stats(xs), "metade1_pct": stats(xs[:h]).get("media_pct"), "metade2_pct": stats(xs[h:]).get("media_pct")},
                     "por_hora": agrupado(pares, 3600), "por_dia": agrupado(pares, 86400)}
        d = out[nome]["por_dia"]
        out[nome]["continua_candidato"] = bool((d.get("t") or 0) >= 2 and (d.get("metade1_pct") or -1) > 0 and (d.get("metade2_pct") or -1) > 0)
        print(nome, json.dumps(out[nome], ensure_ascii=False), flush=True)
    SAIDA.parent.mkdir(parents=True, exist_ok=True)
    SAIDA.write_text(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
