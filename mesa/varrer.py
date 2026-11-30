"""Varre as moedas mais negociadas da BingX com a checagem (28/11) e lista só as que PASSAM, com o estado 20/200 do 1 h.
Uso: python3 -I varrer.py [N=45]  → imprime a lista; a última linha é 'NENHUMA' quando nada passa."""
import json
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import checagem as K  # noqa: E402


def main(n=45):
    u = "https://open-api.bingx.com/openApi/swap/v2/quote/ticker"
    t = json.load(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=20))["data"]
    t = [x for x in t if x["symbol"].endswith("-USDT") and not (x["symbol"].startswith("NC") and "2USD" in x["symbol"])]
    t.sort(key=lambda x: -float(x["quoteVolume"]))
    achou = 0
    for x in t[:n]:
        m = x["symbol"][:-5]
        try:
            txt, v = K.checar(m)
        except Exception as ex:
            print(f"{m}: erro {str(ex)[:60]}")
            continue
        ok = [lado for lado, b in v.items() if not b]
        if ok:
            achou += 1
            print(f"=== PASSA {m} {ok} (24h {x['priceChangePercent']}%, vol {float(x['quoteVolume']) / 1e6:.1f} mi)\n{txt}\n")
        time.sleep(0.3)
    if not achou:
        print("NENHUMA")


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 45)
