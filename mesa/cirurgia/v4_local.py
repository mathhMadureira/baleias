"""Cérebro v4 local (H99, 30/11/2026): roda o MESMO prever() do executor/cerebro_v4_nuvem.py (modelo fixo lab/modelos/lgbm_v4.txt) a cada vela
de 15 min fechada, nas 33 moedas do treino, e grava equipe/v4_previsoes.json para o Analista da mesa mostrar como voto informativo.
Sem IA, sem ordem. Serviço baleias-v4 (laço contínuo). Uso: .venv-ml/bin/python -m mesa.cirurgia.v4_local  (na raiz ~/baleias)"""
import json
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ))
from executor import cerebro_v4_nuvem as V4  # noqa: E402
from lab import tartaruga as T  # noqa: E402

SAIDA = Path("/home/servidor-de-producao/OpenBot/Shared/baleias/equipe/v4_previsoes.json")
CACHE = Path("/tmp/v4_local_cache.json")


def rodada(cache):
    for p in T.MOEDAS_ROBO:
        try:
            cache[p] = V4.baixar(p, cache.get(p))
        except Exception as ex:
            print(p, "sem velas", type(ex).__name__, flush=True)
    prev = V4.prever({p: k for p, k in cache.items() if k})
    out = {"t": time.time(), "vela": max((v[0] for v in prev.values()), default=0) // 1000, "limiar": [0.47, 0.53],
           "previsoes": {p[:-4]: {"p_sobe": round(v[2], 4), "preco": v[1]} for p, v in prev.items()}}
    tmp = SAIDA.with_suffix(".tmp")
    tmp.write_text(json.dumps(out, ensure_ascii=False))
    tmp.replace(SAIDA)
    return out


def main():
    try:
        cache = json.loads(CACHE.read_text())
    except (OSError, ValueError):
        cache = {}
    while True:
        t0 = time.time()
        try:
            out = rodada(cache)
            CACHE.write_text(json.dumps(cache))
            fortes = {k: v["p_sobe"] for k, v in out["previsoes"].items() if not 0.47 < v["p_sobe"] < 0.53}
            print(time.strftime("%H:%M:%S"), f"{len(out['previsoes'])} previsões; fortes: {fortes}", flush=True)
        except Exception as ex:
            print("rodada falhou:", type(ex).__name__, str(ex)[:150], flush=True)
        prox = (int(time.time() // 900) + 1) * 900 + 20             # 20 s depois do fechamento da próxima vela de 15 min
        time.sleep(max(30, prox - time.time()))
        if time.time() - t0 > 3600:
            cache = {k: v[-V4.VELAS:] for k, v in cache.items()}


if __name__ == "__main__":
    main()
