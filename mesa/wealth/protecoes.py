"""Proteções do WEALTH OPERATOR (30/11/2026, inspiradas nas "protections" do freqtrade; H93 no PROTOCOLO_LAB).

Leem as operações FECHADAS da carteira do motor e dizem se a mesa pode abrir operação nova agora:
- StoplossGuard: ≥ LIMITE_STOPS saídas por stop nas últimas JANELA_STOP_H horas → trava TRAVA_STOP_H horas;
- MaxDrawdown: queda do patrimônio (em US$) desde o pico das últimas JANELA_DD_H horas ≥ MAX_DD → trava TRAVA_DD_H horas;
- Cooldown: o mesmo ativo não reabre antes de COOLDOWN_MIN minutos depois da última saída dele.
Uso: python3 -I protecoes.py [arquivo_da_carteira.json] [ATIVO] → imprime e grava equipe/protecoes.json; saída 0 = pode, 3 = travado.
"""
import json
import sys
import time
from pathlib import Path

CARTEIRA = Path("/home/servidor-de-producao/OpenBot/Shared/baleias/operar/corretoras/laboratorio.json")
SAIDA = Path("/home/servidor-de-producao/OpenBot/Shared/baleias/equipe/protecoes.json")
LIMITE_STOPS, JANELA_STOP_H, TRAVA_STOP_H = 3, 6, 4
MAX_DD, JANELA_DD_H, TRAVA_DD_H = 0.15, 48, 12
COOLDOWN_MIN = 30


def _stop(f):
    return "stop" in str(f.get("motivo_saida", "")).lower() and float(f.get("resultado_usd") or 0) < 0


def avaliar(fechadas, capital, agora=None, ativo=None):
    agora = agora or time.time()
    fs = sorted((f for f in fechadas if f.get("saida_t")), key=lambda f: f["saida_t"])
    travas = []
    stops = [f for f in fs if _stop(f) and agora - f["saida_t"] <= JANELA_STOP_H * 3600]
    if len(stops) >= LIMITE_STOPS:
        ate = stops[LIMITE_STOPS - 1]["saida_t"] + TRAVA_STOP_H * 3600 if len(stops) == LIMITE_STOPS else stops[-1]["saida_t"] + TRAVA_STOP_H * 3600
        if agora < ate:
            travas.append({"protecao": "StoplossGuard", "motivo": f"{len(stops)} stops em {JANELA_STOP_H} h", "ate": ate})
    pat, pico, dd_max, t_dd = capital, capital, 0.0, None
    for f in fs:
        pat += float(f.get("resultado_usd") or 0)
        if agora - f["saida_t"] > JANELA_DD_H * 3600:
            pico = max(pico, pat)
            continue
        pico = max(pico, pat)
        dd = (pico - pat) / pico if pico > 0 else 0
        if dd > dd_max:
            dd_max, t_dd = dd, f["saida_t"]
    if dd_max >= MAX_DD and t_dd and agora < t_dd + TRAVA_DD_H * 3600:
        travas.append({"protecao": "MaxDrawdown", "motivo": f"queda de {dd_max:.1%} desde o pico ({JANELA_DD_H} h)", "ate": t_dd + TRAVA_DD_H * 3600})
    if ativo:
        a = ativo.upper().replace("USDT", "")
        ult = [f for f in fs if f["moeda"].upper().replace("USDT", "") == a]
        if ult and agora - ult[-1]["saida_t"] < COOLDOWN_MIN * 60:
            travas.append({"protecao": "Cooldown", "motivo": f"{a} saiu há {(agora - ult[-1]['saida_t']) / 60:.0f} min",
                           "ate": ult[-1]["saida_t"] + COOLDOWN_MIN * 60})
    return {"t": agora, "pode_operar": not travas, "travas": travas, "dd_48h": round(dd_max, 4), "stops_6h": len(stops)}


def main(argv):
    arq = Path(argv[1]) if len(argv) > 1 else CARTEIRA
    e = json.loads(arq.read_text())
    r = avaliar(e.get("fechadas") or [], float(e.get("capital_inicial") or 10), ativo=argv[2] if len(argv) > 2 else None)
    try:
        SAIDA.write_text(json.dumps(r, ensure_ascii=False))
    except OSError:
        pass
    if r["pode_operar"]:
        print(f"PODE OPERAR | stops nas últimas {JANELA_STOP_H} h: {r['stops_6h']} | queda máx. em {JANELA_DD_H} h: {r['dd_48h']:.1%}")
    for x in r["travas"]:
        print(f"TRAVADO por {x['protecao']}: {x['motivo']} — até {time.strftime('%d/%m %H:%M', time.localtime(x['ate']))}")
    return 0 if r["pode_operar"] else 3


if __name__ == "__main__":
    sys.exit(main(sys.argv))
