"""H92 (30/11/2026): o Kronos-small prevê a direção da próxima hora (4 velas de 15 min) no ouro e no BTC? Pré-registro em
lab/PROTOCOLO_LAB.md (H92). Uso: KRONOS_REPO=/caminho/do/clone .venv-ml/bin/python -m lab.h92_kronos → dados/lab/h92_kronos.json
O código do Kronos (MIT) é importado do clone indicado em KRONOS_REPO; os pesos vêm do Hugging Face (NeoQuasar)."""
import json
import math
import os
import sys
import time
import urllib.request
from pathlib import Path

import pandas as pd
import torch

RAIZ = Path(__file__).resolve().parent.parent
SAIDA = RAIZ / "dados" / "lab" / "h92_kronos.json"
URL = "https://open-api.bingx.com/openApi/swap/v3/quote/klines?symbol={s}-USDT&interval=15m&limit=1000"
ATIVOS = ["NCCOGOLD2USD", "BTC"]
CTX, PRED, PONTOS, AMOSTRAS, CUSTO = 400, 4, 150, 5, 0.0012


def velas(sym, paginas=3):
    out, fim = {}, None
    for _ in range(paginas):
        u = URL.format(s=sym) + (f"&endTime={fim}" if fim else "")
        d = json.load(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=20)).get("data") or []
        if not d:
            break
        for x in d:
            out[int(x["time"])] = x
        fim = min(int(x["time"]) for x in d) - 1
    ks = sorted(out)[:-1]
    df = pd.DataFrame([{"open": float(out[k]["open"]), "high": float(out[k]["high"]), "low": float(out[k]["low"]),
                        "close": float(out[k]["close"]), "volume": float(out[k]["volume"])} for k in ks])
    df["amount"] = df["volume"] * df["close"]
    return df, pd.Series(pd.to_datetime(ks, unit="ms"))


def binom_p(k, n):
    """p unilateral de acertar ≥ k em n com chance 1/2."""
    return sum(math.comb(n, i) for i in range(k, n + 1)) / 2 ** n


def main():
    sys.path.insert(0, os.environ["KRONOS_REPO"])
    from model import Kronos, KronosTokenizer, KronosPredictor  # noqa: E402
    torch.manual_seed(0)
    tok = KronosTokenizer.from_pretrained("NeoQuasar/Kronos-Tokenizer-base")
    mod = Kronos.from_pretrained("NeoQuasar/Kronos-small")
    pred = KronosPredictor(mod, tok, device="cpu", max_context=512)
    res = {}
    for a in ATIVOS:
        df, ts = velas(a)
        n = len(df)
        cortes = [CTX + int(i * (n - CTX - PRED - 1) / (PONTOS - 1)) for i in range(PONTOS)]
        linhas = []
        t0 = time.time()
        for c in cortes:
            x, xt = df.iloc[c - CTX:c].reset_index(drop=True), ts.iloc[c - CTX:c].reset_index(drop=True)
            yt = ts.iloc[c:c + PRED].reset_index(drop=True)
            p = pred.predict(df=x, x_timestamp=xt, y_timestamp=yt, pred_len=PRED, T=1.0, top_p=0.9, sample_count=AMOSTRAS, verbose=False)
            ult, prev, real = df["close"].iloc[c - 1], float(p["close"].iloc[-1]), df["close"].iloc[c + PRED - 1]
            mom = df["close"].iloc[c - 1] - df["close"].iloc[c - 5]
            linhas.append({"sinal": 1 if prev > ult else -1, "real": 1 if real > ult else -1, "ret": real / ult - 1, "mom": 1 if mom > 0 else -1})
        dur = time.time() - t0
        k = sum(1 for x in linhas if x["sinal"] == x["real"])
        km = sum(1 for x in linhas if x["mom"] == x["real"])
        liq = [x["sinal"] * x["ret"] - CUSTO for x in linhas]
        res[a] = {"n": len(linhas), "acerto": round(k / len(linhas), 3), "p": round(binom_p(k, len(linhas)), 4),
                  "acerto_momento": round(km / len(linhas), 3), "ret_liq_medio_pct": round(sum(liq) / len(liq) * 100, 4),
                  "ret_bruto_medio_pct": round(sum(x["sinal"] * x["ret"] for x in linhas) / len(linhas) * 100, 4),
                  "segundos": round(dur), "velas": n}
        print(a, res[a], flush=True)
    tudo = [x for a in ATIVOS for x in [res[a]]]
    n = sum(x["n"] for x in tudo)
    k = sum(round(x["acerto"] * x["n"]) for x in tudo)
    liq = sum(x["ret_liq_medio_pct"] * x["n"] for x in tudo) / n
    res["juntos"] = {"n": n, "acerto": round(k / n, 3), "p": round(binom_p(k, n), 4), "ret_liq_medio_pct": round(liq, 4),
                     "passa": k / n >= 0.55 and binom_p(k, n) < 0.05 and liq > 0}
    print("juntos", res["juntos"])
    SAIDA.parent.mkdir(parents=True, exist_ok=True)
    SAIDA.write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
