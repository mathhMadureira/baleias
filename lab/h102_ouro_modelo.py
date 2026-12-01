"""H102 (01/12/2026): LightGBM próprio para o ouro (GC=F, 15 min, Yahoo, 60 dias), walk-forward por dia. Pré-registro em
lab/PROTOCOLO_LAB.md (H102). Uso: .venv-ml/bin/python -m lab.h102_ouro_modelo → dados/lab/h102_ouro_modelo.json"""
import json
import math
import urllib.request
from collections import defaultdict
from pathlib import Path

import lightgbm as lgb
import numpy as np

RAIZ = Path(__file__).resolve().parent.parent
SAIDA = RAIZ / "dados" / "lab" / "h102_ouro_modelo.json"
URL = "https://query1.finance.yahoo.com/v8/finance/chart/GC%3DF?interval=15m&range=60d"
CUSTO, PRAZO, SEPARA = 0.0012, 4, 4
P_COMPRA, P_VENDA = 0.55, 0.45
DIAS_TREINO_MIN = 10          # o primeiro dia previsto tem pelo menos 10 dias de treino antes


def velas():
    d = json.load(urllib.request.urlopen(urllib.request.Request(URL, headers={"User-Agent": "Mozilla/5.0"}), timeout=30))["chart"]["result"][0]
    q = d["indicators"]["quote"][0]
    v = [(t, o, h, l, c) for t, o, h, l, c in zip(d["timestamp"], q["open"], q["high"], q["low"], q["close"]) if None not in (o, h, l, c)]
    return v


def atributos(v):
    c = np.array([x[4] for x in v]); h = np.array([x[2] for x in v]); lo = np.array([x[3] for x in v])
    tr = np.maximum(h[1:] - lo[1:], np.maximum(abs(h[1:] - c[:-1]), abs(lo[1:] - c[:-1])))
    tr = np.concatenate([[h[0] - lo[0]], tr])
    X, idx = [], []
    for i in range(200, len(v) - PRAZO):
        a = tr[i - 13:i + 1].mean()
        m20, m20a, m200 = c[i - 19:i + 1].mean(), c[i - 22:i - 2].mean(), c[i - 199:i + 1].mean()
        hi, lw = h[i - 31:i + 1].max(), lo[i - 31:i + 1].min()
        X.append([c[i] / c[i - 1] - 1, c[i] / c[i - 4] - 1, c[i] / c[i - 16] - 1, c[i] / c[i - 64] - 1, a / c[i],
                  (c[i] - m20) / a, (c[i] - m200) / a, (m20 - m20a) / a, (v[i][0] // 3600) % 24, (c[i] - lw) / max(hi - lw, 1e-9)])
        idx.append(i)
    return np.array(X), idx, tr


def simular(v, i, lado, a):
    """Plano da sombra H97: entra no fechamento da vela i; stop 1,2 ATR, alvo 2×, 4 velas; stop e alvo na mesma vela = stop."""
    px = v[i][4]
    stop = 1.2 * a / px
    alvo = 2 * stop
    for k in range(i + 1, i + PRAZO + 1):
        _, o, h, l, c = v[k]
        if lado == "compra":
            if l <= px * (1 - stop):
                return -stop - CUSTO
            if h >= px * (1 + alvo):
                return alvo - CUSTO
        else:
            if h >= px * (1 + stop):
                return -stop - CUSTO
            if l <= px * (1 - alvo):
                return alvo - CUSTO
    c = v[i + PRAZO][4]
    return ((c - px) if lado == "compra" else (px - c)) / px - CUSTO


def stats(xs):
    n = len(xs)
    if n < 2:
        return {"n": n}
    m = sum(xs) / n
    dp = math.sqrt(sum((x - m) ** 2 for x in xs) / (n - 1))
    return {"n": n, "media_pct": round(m * 100, 4), "t": round(m / (dp / math.sqrt(n)), 2) if dp else None}


FIXO = dict(num_leaves=15, min_child_samples=40, learning_rate=0.03)
GRADE = [dict(num_leaves=nl, min_child_samples=mc, learning_rate=lr) for nl in (7, 15, 31) for mc in (20, 40, 80) for lr in (0.03, 0.06)]
VALID_DIAS = 5


class _modelo:
    """LightGBM pela interface nativa (o .venv-ml não tem scikit-learn); mesmos parâmetros do pré-registro."""
    def __init__(self, pr):
        self.pr = {"objective": "binary", "bagging_fraction": 0.8, "bagging_freq": 1, "feature_fraction": 0.8, "verbose": -1, "seed": 7,
                   "num_leaves": pr["num_leaves"], "min_data_in_leaf": pr["min_child_samples"], "learning_rate": pr["learning_rate"]}

    def fit(self, X, y):
        self.b = lgb.train(self.pr, lgb.Dataset(X, y), num_boost_round=200)
        return self

    def predict_proba(self, X):
        p = self.b.predict(X)
        return np.column_stack([1 - p, p])


def _logloss(y, p):
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return float(-np.mean(y * np.log(p) + (1 - y) * np.log(1 - p)))


def rodar(v, X, idx, tr, y, dia, dias, ajuste):
    sinais, ult, escolhas = [], -10**9, []
    for d in dias[DIAS_TREINO_MIN:]:
        tr_m, te_m = dia < d, dia == d
        pr = FIXO
        if ajuste:                                     # validação interna: os 5 últimos dias ANTES de d; nunca olha o dia previsto
            dias_tr = sorted(set(dia[tr_m]))
            corte = dias_tr[-VALID_DIAS]
            fit_m, val_m = dia < corte, (dia >= corte) & tr_m
            pr = min(GRADE, key=lambda g: _logloss(y[val_m], _modelo(g).fit(X[fit_m], y[fit_m]).predict_proba(X[val_m])[:, 1]))
            escolhas.append(pr)
        p = _modelo(pr).fit(X[tr_m], y[tr_m]).predict_proba(X[te_m])[:, 1]
        for k, j in enumerate(np.where(te_m)[0]):
            i = idx[j]
            if i - ult < SEPARA:
                continue
            lado = "compra" if p[k] >= P_COMPRA else "venda" if p[k] <= P_VENDA else None
            if not lado:
                continue
            a = tr[i - 13:i + 1].mean()
            sinais.append((v[i][0], simular(v, i, lado, a), (simular(v, i, "compra", a) + simular(v, i, "venda", a)) / 2))
            ult = i
    xs = [r for _, r, _ in sinais]
    h = len(xs) // 2
    pd_ = defaultdict(list)
    for t, r, _ in sinais:
        pd_[t // 86400].append(r)
    sd = stats([sum(x) / len(x) for _, x in sorted(pd_.items())])
    ao_ar = stats([a for *_, a in sinais])
    out = {"por_sinal": stats(xs), "acerto_pct": round(100 * sum(x > 0 for x in xs) / len(xs), 1) if xs else None,
           "metade1_pct": stats(xs[:h]).get("media_pct"), "metade2_pct": stats(xs[h:]).get("media_pct"), "por_dia": sd, "moeda_ao_ar": ao_ar}
    m, m1, m2 = out["por_sinal"].get("media_pct"), out["metade1_pct"], out["metade2_pct"]
    out["passa"] = bool(len(xs) >= 100 and m is not None and m > 0 and (sd.get("t") or 0) >= 2 and (m1 or -1) > 0 and (m2 or -1) > 0
                        and m > (ao_ar.get("media_pct") or 0))
    if escolhas:
        from collections import Counter
        out["parametros_escolhidos"] = Counter(json.dumps(e, sort_keys=True) for e in escolhas).most_common(3)
    return out


def main():
    v = velas()
    X, idx, tr = atributos(v)
    c = np.array([x[4] for x in v])
    y = np.array([1 if c[i + PRAZO] > c[i] else 0 for i in idx])
    dia = np.array([v[i][0] // 86400 for i in idx])
    dias = sorted(set(dia))
    out = {"velas": len(v), "dias": len(dias), "dias_previstos": len(dias) - DIAS_TREINO_MIN,
           "principal_com_ajuste_fino": rodar(v, X, idx, tr, y, dia, dias, True), "comparacao_fixo": rodar(v, X, idx, tr, y, dia, dias, False)}
    out["passa"] = out["principal_com_ajuste_fino"]["passa"]
    print(json.dumps(out, ensure_ascii=False, indent=1))
    SAIDA.parent.mkdir(parents=True, exist_ok=True)
    SAIDA.write_text(json.dumps(out, ensure_ascii=False, indent=1))

if __name__ == "__main__":
    main()
