"""Red team da mesa (02/12/2026, dono: "seja team red"). Ataca a mesa com os dados reais e devolve JSON.
Cada ataque tenta DERRUBAR uma crença ("os agentes têm habilidade", "o problema são as regras", "dá para crescer"),
com o número que derruba ou confirma. Não muda nada na mesa; só lê mesa_estado.json e livro_razao.jsonl.
Uso: python3 red_team.py [caminho de mesa_estado.json]"""
import json
import math
import random
import sys
from pathlib import Path

EQUIPE = Path("/home/servidor-de-producao/OpenBot/Shared/baleias/equipe")
PISO = 6.91
GRUPOS = ({"BTC", "ETH", "SOL"}, {"NCFXEUR2USD", "NCFXGBP2USD"})          # andam juntos: lados opostos se anulam


def _fechadas(e):
    return [x for x in (e.get("diario") or []) if isinstance(x.get("resultado"), (int, float))]


def habilidade(fech):
    """Entrada ao acaso com stop s e alvo a bate o alvo antes do stop com chance ≈ s/(s+a) (preço sem tendência).
    Se a mesa acerta o alvo tanto quanto o acaso, a entrada não carrega informação."""
    res = [x for x in fech if (x.get("conferencia") or {}).get("veredito") in ("conforme: stop", "conforme: alvo")]
    if not res:
        return None
    p = [x["conferencia"]["stop_pct"] / (x["conferencia"]["stop_pct"] + x["conferencia"]["alvo_pct"]) for x in res]
    esperado, obs = sum(p), sum(x["conferencia"]["veredito"] == "conforme: alvo" for x in res)
    dp = math.sqrt(sum(q * (1 - q) for q in p)) or 1
    z = (obs - esperado) / dp
    return {"ataque": "Os agentes acertam mais que o acaso?", "n": len(res), "alvos_batidos": obs, "alvos_do_acaso": round(esperado, 2), "z": round(z, 2),
            "veredito": "NÃO: acerta igual a entrada aleatória" if abs(z) < 1.5 else ("SIM, acima do acaso" if z > 0 else "PIOR que o acaso"),
            "gravidade": "alta" if z < 1.5 else "ok"}


def ruina(fech, patrimonio, sims=4000, semente=7):
    """Sorteia as operações reais com reposição: chance de bater o piso antes de ganhar a mesma distância."""
    r = [x["resultado"] for x in fech]
    if len(r) < 5 or not patrimonio:
        return None
    folga = patrimonio - PISO
    rnd, piso, ops = random.Random(semente), 0, []
    for _ in range(sims):
        s, k = 0.0, 0
        while -folga < s < folga and k < 2000:
            s += rnd.choice(r)
            k += 1
        piso += s <= -folga
        ops.append(k)
    media = sum(r) / len(r)
    return {"ataque": "Quanto falta para o piso desligar a mesa?", "folga_usd": round(folga, 2), "media_por_operacao": round(media, 4),
            "operacoes_ate_o_piso": round(folga / -media) if media < 0 else None, "chance_piso_antes_de_ganhar_igual": round(piso / sims, 2),
            "veredito": f"no ritmo atual a mesa bate o piso em ~{round(folga / -media)} operações" if media < 0 else "expectativa positiva",
            "gravidade": "alta" if media < 0 else "ok"}


def anuladas(e):
    ab = (e.get("carteira") or {}).get("abertas") or []
    pares = []
    for g in GRUPOS:
        lados = {x["base"]: x["lado"] for x in ab if x.get("base") in g}
        if len(set(lados.values())) > 1:
            pares.append(lados)
    return {"ataque": "Há posições que se anulam?", "pares": pares,
            "veredito": f"SIM: {pares} — ativos que andam juntos em lados opostos; paga taxa dos dois e o risco quase se cancela" if pares else "não",
            "gravidade": "media" if pares else "ok"}


def saidas(fech):
    g = {}
    for x in fech:
        v = (x.get("conferencia") or {}).get("veredito") or "?"
        a = g.setdefault(v, {"n": 0, "usd": 0.0, "ganhas": 0})
        a["n"] += 1
        a["usd"] = round(a["usd"] + x["resultado"], 4)
        a["ganhas"] += x["resultado"] > 0
    ant = g.get("saída da regra", {"n": 0, "usd": 0, "ganhas": 0})
    return {"ataque": "As saídas antecipadas salvam ou cortam lucro?", "por_saida": g,
            "veredito": f"saídas antecipadas: {ant['n']} operações, {ant['ganhas']} ganhas, {ant['usd']:+.2f} US$",
            "gravidade": "media" if ant["n"] and ant["usd"] < 0 else "ok"}


def tamanho(e, risco=0.05):
    pat = (e.get("carteira") or {}).get("patrimonio") or 0
    return {"ataque": "Dá para sair do 'centavinho' com esta conta?", "patrimonio": round(pat, 2), "risco_por_operacao_usd": round(pat * risco, 2),
            "ganho_tipico_alvo_2x_usd": round(2 * pat * risco, 2),
            "veredito": f"com US$ {pat:.2f} e 5% de risco, o ganho típico de um alvo é US$ {2 * pat * risco:.2f}; o tamanho do ganho vem do capital "
                        "e da vantagem, não do raciocínio",
            "gravidade": "info"}


def vetos(livro=EQUIPE / "livro_razao.jsonl"):
    try:
        regs = [json.loads(l) for l in livro.read_text().splitlines() if l.strip()]
    except (OSError, ValueError):
        return None
    tipos = [x.get("tipo") for x in regs]
    lot = sum(x.get("tipo") == "recusa" and ("posições abertas" in (x.get("texto") or "") or "já há posição" in (x.get("texto") or "")) for x in regs)
    n = len(tipos) or 1
    rec = sum(t == "recusa" for t in tipos)
    return {"ataque": "O problema são as regras barrando?", "registros": len(tipos), "recusas": rec, "ordens": sum(t == "ordem" for t in tipos),
            "lotacao": lot, "veredito": f"{100 * rec / n:.0f}% dos registros são recusas, e {lot} delas são lotação (máximo de posições ou já há posição "
                        "no ativo), não regra de entrada",
            "gravidade": "info"}


def atacar(e, livro=EQUIPE / "livro_razao.jsonl"):
    fech = _fechadas(e)
    pat = (e.get("carteira") or {}).get("patrimonio")
    res = [a for a in (habilidade(fech), ruina(fech, pat), anuladas(e), saidas(fech), tamanho(e), vetos(livro)) if a]
    soma = round(sum(x["resultado"] for x in fech), 4)
    return {"fechadas": len(fech), "resultado_usd": soma, "ataques": res,
            "conclusao": "A entrada não tem vantagem medida: mais raciocínio na mesma entrada não muda o resultado. "
                         "O que muda: achar vantagem fora do gráfico (custo, fluxo, eventos) e medir contra o acaso antes de arriscar."}


if __name__ == "__main__":
    caminho = Path(sys.argv[1]) if len(sys.argv) > 1 else EQUIPE / "mesa_estado.json"
    print(json.dumps(atacar(json.loads(caminho.read_text())), ensure_ascii=False, indent=1))
