"""Estratégias do catálogo aplicadas AO VIVO no ouro, na conta demo (01/12/2026, ordem do dono: "não quero saber o que passa;
aplique e teste na prática"). Cada função recebe velas com horário [[t_s, o, h, l, c], ...] (só velas FECHADAS) e a hora atual,
e devolve None ou {"lado", "stop", "alvo", "prazo_min", "evento", "chave"}. A mesa abre no máximo 1 posição por vez no ouro;
a primeira estratégia com sinal leva. Cada estratégia tem trava própria de perda (TRAVA_USD) e o placar separa por nome.
Fontes e testes: docs/ESTRATEGIAS_DAY_TRADE.md (H105, H107, H108, H109)."""
import time

TRAVA_USD = 0.60          # cada estratégia desliga sozinha ao somar −US$ 0,60 (conta demo de ~US$ 9)
STOP_MIN = 0.0012         # o stop mínimo do ouro na mesa (STOP_MIN["forex"])
ALVO_LONGE = 0.03         # estratégias de horário saem pelo relógio; o alvo fica longe para não cortar antes
JANELA_MIN = 15           # sinal de horário só vale nos 15 min seguintes (reinício da mesa não entra atrasado)


def _utc(t):
    g = time.gmtime(t)
    return g.tm_hour * 60 + g.tm_min


def _dia(t):
    return int(t // 86400)


def _ate(agora, hora_utc):
    """Minutos de agora até a próxima hora_utc (em minutos do dia UTC)."""
    falta = (hora_utc - _utc(agora)) % 1440
    return max(5, falta)


def orb(v5, agora, abre_min, nome):
    """Rompimento da 1ª vela de 5 min da abertura (Zarattini & Aziz): a cor da 1ª vela dá o lado; stop no extremo oposto; sai 20:00 UTC."""
    if not 5 <= (_utc(agora) - abre_min) % 1440 <= JANELA_MIN:
        return None
    for t, o, h, l, c in reversed(v5):
        if _dia(t) == _dia(agora) and _utc(t) == abre_min:
            if c == o:
                return None
            lado = "compra" if c > o else "venda"
            stop = max(STOP_MIN, abs(c - (l if lado == "compra" else h)) / c)
            return {"lado": lado, "stop": stop, "alvo": ALVO_LONGE, "prazo_min": _ate(agora, 20 * 60),
                    "evento": f"{nome}: 1ª vela {'verde' if lado == 'compra' else 'vermelha'} ({o:g}→{c:g})", "chave": f"{nome}:{_dia(agora)}"}
    return None


def momento(v1h, agora):
    """Momento intradiário (Gao et al.): retorno 20:00 UTC da véspera → 14:00 UTC decide o lado às 19:00 UTC; sai em 1 h."""
    if not 0 <= _utc(agora) - 19 * 60 <= JANELA_MIN:
        return None
    hoje = _dia(agora)
    a = next((o for t, o, h, l, c in v1h if _dia(t) == hoje - 1 and _utc(t) == 20 * 60), None)
    b = next((o for t, o, h, l, c in v1h if _dia(t) == hoje and _utc(t) == 14 * 60), None)
    if not a or not b or a == b:
        return None
    lado = "compra" if b > a else "venda"
    return {"lado": lado, "stop": 0.005, "alvo": ALVO_LONGE, "prazo_min": 60,
            "evento": f"momento intradiário: {100 * (b / a - 1):+.2f}% desde 20:00 de ontem", "chave": f"momento:{hoje}"}


def noite(agora):
    """Noite × dia (J. Econ. Finance 2018): compra às 22:00 UTC, sai às 07:00 UTC."""
    if not 0 <= _utc(agora) - 22 * 60 <= JANELA_MIN:
        return None
    return {"lado": "compra", "stop": 0.005, "alvo": ALVO_LONGE, "prazo_min": _ate(agora, 7 * 60),
            "evento": "noite × dia: compra às 22:00 UTC até 07:00", "chave": f"noite:{_dia(agora)}"}


def _ema(xs, n):
    a, e, out = 2 / (n + 1), xs[0], []
    for x in xs:
        e = a * x + (1 - a) * e
        out.append(e)
    return out


def ema_cruz(v15):
    """Cruzamento EMA 13 × 55 no 15 min (a melhor da família na H105): cruzou na última vela fechada → entra; stop 1,5 ATR, alvo 2×."""
    if len(v15) < 80:
        return None
    c = [x[4] for x in v15]
    r, l = _ema(c, 13), _ema(c, 55)
    if r[-1] > l[-1] and r[-2] <= l[-2]:
        lado = "compra"
    elif r[-1] < l[-1] and r[-2] >= l[-2]:
        lado = "venda"
    else:
        return None
    tr = [max(v15[i][2] - v15[i][3], abs(v15[i][2] - v15[i - 1][4]), abs(v15[i][3] - v15[i - 1][4])) for i in range(len(v15) - 14, len(v15))]
    stop = max(STOP_MIN, 1.5 * sum(tr) / 14 / c[-1])
    return {"lado": lado, "stop": stop, "alvo": 2 * stop, "prazo_min": 240,
            "evento": f"EMA 13×55 cruzou ({'para cima' if lado == 'compra' else 'para baixo'}) no 15 min", "chave": f"ema:{v15[-1][0]}"}


NOMES = ("ORB Nova York", "ORB Londres", "Momento intradiário", "Noite × dia", "EMA 13×55")


def sinais(v5, v15, v1h, agora):
    """Todos os sinais de agora, na ordem de prioridade: [(nome, sinal), ...]."""
    out = []
    for nome, s in (("ORB Nova York", orb(v5, agora, 13 * 60 + 30, "ORB Nova York")), ("ORB Londres", orb(v5, agora, 8 * 60, "ORB Londres")),
                    ("Momento intradiário", momento(v1h, agora)), ("Noite × dia", noite(agora)), ("EMA 13×55", ema_cruz(v15))):
        if s:
            out.append((nome, s))
    return out
