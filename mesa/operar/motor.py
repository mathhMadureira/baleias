"""Motor da equipe (25/11, dono: "volume e agilidade"): o laço rápido em CÓDIGO; os agentes de IA comandam pelo motor.json.

Arquitetura (Anthropic "Building effective agents"; TiMi; IBKR "cognitive latency"): a IA decide a estratégia devagar, o código executa rápido.
A cada CICLO_S segundos:
  1. lê equipe/motor.json (comando do Operador): ligado, max_pos, lados, bloqueadas, preferidas, sair_agora, nota_min;
  2. a cada RADAR_S roda o radar rápido (BingX inteira em ~6–10 s);
  3. monta a lista: as abertas ficam (menos as de sair_agora e a que o Risco mandou SAIR em equipe/risco.json); as vagas livres recebem
     as melhores do radar (preferidas primeiro), fora as bloqueadas, as do lado proibido e as que saíram há menos de ESFRIA_S;
  4. executa pela Conta do corretora.py (mercado, stop e alvo guardados na corretora, stop móvel, prazo, chave de foco) e anota no quadro.
Uso: python3 -u motor.py            (laço; o serviço baleias-motor roda isto)
     python3 -I motor.py uma         (uma volta só, para teste)
     python3 -I motor.py ver                                   → comando atual, estado e posições
     python3 -I motor.py set <chave> '<valor JSON>' <agente> "<motivo>"   (max_pos, lados, nota_min, ligado, bloqueadas, preferidas)
     python3 -I motor.py sair <MOEDA> <agente> "<motivo>"      → fecha na próxima volta (≤ 30 s)
     python3 -I motor.py bloquear <MOEDA> <agente> "<motivo>"
"""
import fcntl
import json
import os
import re
import sys
import time
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import corretora as C  # noqa: E402

SHARED = Path("/home/servidor-de-producao/OpenBot/Shared/baleias")
EQUIPE = SHARED / "equipe"
AGENTE = "laboratorio"
CICLO_S, RADAR_S, ESFRIA_S = 30, 60, 30 * 60
VIGIA_S, PICO_MIN = 3, 0.0005
TRAVA_CARTEIRA, TRAVA_FRACAO = 0.06, 0.5   # dono (26/11): lucro aberto do conjunto ≥ 6% da carteira → cada posição no lucro trava metade do que ganhou             # dono (26/11): vigiar a cada 3 s; só mexe no stop quando o pico sobe 0,05% ou mais
ORDENS = EQUIPE / "ordens_bingx.jsonl"            # 27/11 (dono: "o foco tem que ser nos agentes"): ordens do Operador
ORDENS_EST = EQUIPE / "ordens_bingx_estado.json"
CETICO = EQUIPE / "cetico.json"                    # 27/11 (H88): aprovar/vetar do cético antes de executar
ESPERA_CETICO_S = 150
PADRAO = {"modo": "agente", "ligado": True, "estilo": "posição", "risco_pct": 0.05, "prazo_min": 90, "stop_min_pct": 0.0, "max_pos": 3, "alav": 20, "margem_pct": 0.30, "alvo_min_pct": 0.05, "lados": "ambos", "nota_min": 0.0, "bloqueadas": [], "preferidas": [], "sair_agora": [],
          "atualizado_por": "padrão", "motivo": ""}


STATUS = EQUIPE / "corretora_status.json"


def status_corretora(ok, erro=None, agora=None):
    """04/12 (dono: "não vejo o painel conectado à minha corretora"): grava se a BingX respondeu nesta volta e, se não,
    o motivo em português. Antes só o log sabia; o painel mostrava saldo e posições congelados sem avisar."""
    agora = agora or time.time()
    ant = _json(STATUS, {}) or {}
    s = {"t": agora, "ok": bool(ok), "ultimo_ok": agora if ok else ant.get("ultimo_ok"), "desde": None, "motivo": None, "erro": None}
    if not ok:
        txt = str(erro or "")
        s["desde"] = ant.get("desde") if ant.get("ok") is False and ant.get("desde") else agora
        s["erro"] = txt[:300]
        ip = re.search(r"request IP is ([0-9a-fA-F.:]+)", txt)
        if "100419" in txt:
            s["motivo"] = (f"a BingX recusou o IP {ip.group(1) if ip else '?'}: falta liberar este IP na chave da API "
                           "(bingx.com → Gestão de API → editar a chave → IPs)")
        else:
            s["motivo"] = txt[:200] or "erro sem mensagem"
    try:
        tmp = STATUS.with_suffix(".tmp")
        tmp.write_text(json.dumps(s, ensure_ascii=False))
        tmp.replace(STATUS)
    except OSError:
        pass
    return s


def _json(p, padrao=None):
    try:
        return json.loads(Path(p).read_text())
    except (OSError, ValueError):
        return padrao


def comando():
    c = {**PADRAO, **(_json(EQUIPE / "motor.json", {}) or {})}
    c["max_pos"] = max(0, min(int(c.get("max_pos") or 0), C.MAX_POS))
    c["bloqueadas"] = {str(x).upper() if str(x).upper().endswith("USDT") else str(x).upper() + "USDT" for x in c.get("bloqueadas") or []}
    c["preferidas"] = [str(x).upper() if str(x).upper().endswith("USDT") else str(x).upper() + "USDT" for x in c.get("preferidas") or []]
    c["sair_agora"] = {str(x).upper() if str(x).upper().endswith("USDT") else str(x).upper() + "USDT" for x in c.get("sair_agora") or []}
    return c


def falar(para, tipo, texto):
    """O motor fala no canal da equipe (25/11, dono: "agentes conversando o tempo todo, como se tivessem vida própria")."""
    try:
        import importlib.util
        spec = importlib.util.spec_from_file_location("canal_m", SHARED / "canal.py")
        k = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(k)
        k.falar("motor", para, tipo, texto)
    except BaseException:
        pass


ACORDAR_LIGADO = False                               # só o serviço (main) acorda agentes; testes nunca


def acordar(agente, motivo, chave=None):
    """27/11 (dono: "por evento"): acorda o agente certo quando algo acontece, em vez de rotina de relógio."""
    if not ACORDAR_LIGADO:
        return False
    try:                                                  # 30/11 (dono: "um único agente operando"): com a mesa cirúrgica ligada,
        if json.loads((EQUIPE / "mesa_cmd.json").read_text()).get("ligada"):   # quem cuida das posições é o Vigia da mesa;
            return False                                  # não acorda agentes de IA de fora (o Risco fechou a JTO sozinho)
    except (OSError, ValueError):
        pass
    try:
        import importlib.util
        spec = importlib.util.spec_from_file_location("acordar_m", SHARED / "acordar.py")
        k = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(k)
        return k.acordar(agente, motivo, chave)
    except BaseException as ex:
        print(f"acordar {agente} falhou: {ex}", flush=True)
        return False


def quadro(texto, descarte=None):
    try:
        import importlib.util
        spec = importlib.util.spec_from_file_location("quadro_m", SHARED / "quadro.py")
        q = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(q)
        if descarte:
            q.descarte(AGENTE, descarte[0], descarte[1])
        else:
            q.registrar(AGENTE, "⚙ motor: " + texto)
    except Exception:
        pass


_radar = {"t": 0, "dado": None}


def ler_radar(agora):
    if agora - _radar["t"] >= RADAR_S or not _radar["dado"]:
        try:
            import importlib.util
            spec = importlib.util.spec_from_file_location("radar_m", SHARED / "radar_rapido.py")
            r = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(r)
            _radar["dado"], _radar["t"] = r.radar(15), agora
        except Exception as ex:
            print(f"radar falhou: {type(ex).__name__}: {ex}", flush=True)
    return _radar["dado"]


def tese_quebrada(p, agora):
    """Evento de saída verificado por CÓDIGO a cada volta (antes o Risco olhava a cada 3 min): posição aberta há 15+ min cujas
    3 últimas velas FECHADAS de 5 min foram contra ela com volume crescente. Devolve o motivo ou None."""
    if agora - p["entrada_t"] < 15 * 60:
        return None
    try:                                                     # 25/11 (dono): nunca cortar um ganho pequeno — a tese só "quebra" no prejuízo
        import urllib.request as _u
        with _u.urlopen(f"https://open-api-vst.bingx.com/openApi/swap/v2/quote/price?symbol={p['moeda'][:-4]}-USDT", timeout=8) as r:
            agora_px = float(json.load(r)["data"]["price"])
        if (agora_px - p["entrada"]) * (1 if p["lado"] == "compra" else -1) >= 0:
            return None
    except Exception:
        return None
    try:
        import urllib.request
        sym = p["moeda"][:-4] + "-USDT" if p.get("moeda") else None
        with urllib.request.urlopen(f"https://open-api-vst.bingx.com/openApi/swap/v3/quote/klines?symbol={sym}&interval=5m&limit=5", timeout=10) as r:
            k = sorted(json.load(r)["data"], key=lambda x: x["time"])[:-1][-3:]       # só velas fechadas
    except Exception:
        return None
    if len(k) < 3:
        return None
    s = 1 if p["lado"] == "compra" else -1
    contra = all((float(x["close"]) - float(x["open"])) * s < 0 for x in k)
    vol = [float(x["volume"]) for x in k]
    if contra and vol[0] < vol[1] < vol[2]:
        return f"3 velas de 5 min contra com volume crescente ({vol[0]:.0f} → {vol[2]:.0f})"
    return None


def _ordens_est():
    return _json(ORDENS_EST, {}) or {}


def ordens_para_lista(e, cmd, radar, agora, ocupadas):
    """Modo agente (27/11): o motor NÃO escolhe moeda. Cada ordem válida do Operador vira uma entrada com o plano DELE
    (stop, alvo, prazo, stop móvel opcional). O código só confere: validade, preço não fugiu do teto, moeda não aberta."""
    est = _ordens_est()
    try:
        linhas = [json.loads(l) for l in ORDENS.read_text().splitlines() if l.strip()]
    except (OSError, ValueError):
        linhas = []
    precos = {x["moeda"]: x.get("preco") for x in ((radar or {}).get("entradas") or []) + ((radar or {}).get("descartes") or [])}
    abertas = e.get("abertas") or {}
    out = []
    for o in linhas:
        oid, m = o.get("id"), o.get("moeda")
        if o.get("tipo") != "abrir" or est.get(oid, {}).get("estado") in ("executada", "expirou", "cancelada", "falhou"):
            continue
        if agora - float(o.get("t") or 0) > float(o.get("validade_min") or 10) * 60:
            est[oid] = {"estado": "expirou", "t": agora, "texto": "validade acabou sem executar"}
            continue
        if m in abertas:
            if abertas[m].get("ordem") == oid:
                est[oid] = {"estado": "executada", "t": agora, "texto": f"entrou a {abertas[m]['entrada']:.6g}"}
            else:
                est[oid] = {"estado": "cancelada", "t": agora, "texto": "já havia posição nessa moeda"}
            continue
        if o.get("cetico"):                                     # H88: espera o cético (no máximo ESPERA_CETICO_S)
            c = (_json(CETICO, {}) or {}).get(oid) or {}
            if c.get("decisao") == "vetada":
                est[oid] = {"estado": "cancelada", "t": agora, "texto": f"vetada pelo cético: {str(c.get('motivo'))[:150]}"}
                continue
            if c.get("decisao") != "aprovada" and agora - float(o.get("t") or 0) < ESPERA_CETICO_S:
                est[oid] = {"estado": "aguardando o cético", "t": agora, "tentativas": est.get(oid, {}).get("tentativas", 0)}
                continue
        px, ref = precos.get(m), float(o.get("preco_ref") or 0)
        if px and ref:
            mov = (px / ref - 1) * (1 if o["lado"] == "compra" else -1)
            if mov > float(o.get("teto") or 0.01):
                est[oid] = {"estado": "cancelada", "t": agora, "texto": f"preço andou {mov:+.2%} a favor antes de entrar (teto {float(o.get('teto') or 0.01):.1%}): não persegue"}
                continue
        if ocupadas + len(out) >= cmd["max_pos"]:
            continue                                            # espera vaga dentro da validade
        tent = est.get(oid, {}).get("tentativas", 0)
        if tent >= 3:
            est[oid] = {"estado": "falhou", "t": agora, "texto": "3 tentativas sem entrar (veja eventos da corretora)"}
            continue
        est[oid] = {"estado": "pendente", "t": agora, "tentativas": tent + 1}
        stop = float(o["stop_pct"])
        patr = float(e.get("patrimonio") or 10)
        alav = max(1, min(50, int(cmd.get("alav") or 20)))
        margem = max(0.05, min(0.5, float(cmd.get("margem_pct") or 0.3)))
        risco = max(0.005, min(0.10, float(o.get("risco_pct") or cmd.get("risco_pct") or 0.05)))
        out.append({"moeda": m, "lado": o["lado"], "stop_pct": stop, "alvo_pct": o.get("alvo_pct"), "max_min": int(o.get("prazo_min") or 240),
                    "nocional_usd": round(min(patr * margem * alav, patr * risco / stop), 2), "alav": alav,
                    "plano_agente": True, "movel_arma": o.get("movel_arma"), "movel_guarda": o.get("movel_guarda"),
                    "ordem": oid, "conf": o.get("conf"), "por": o.get("por"),
                    "motivo": f"[Operador {o.get('conf')}] {str(o.get('tese'))[:200]}"})
    ORDENS_EST.write_text(json.dumps({k: v for k, v in est.items() if agora - float(v.get("t") or 0) < 3 * 86400}, ensure_ascii=False))
    return out


def montar(e, cmd, radar, risco, agora):
    """Lista COMPLETA de posições desejadas (formato da decisão do corretora.py)."""
    abertas = e.get("abertas") or {}
    sair = {m: f"pedido de {cmd.get('atualizado_por') or 'agente'}: {str(cmd.get('motivo') or '')[:60]}" for m in cmd["sair_agora"]}
    if risco and risco.get("acao") == "SAIR" and agora - float(risco.get("t") or 0) < 600:
        sair[str(risco.get("moeda", "")).upper()] = f"Risco mandou sair: {str(risco.get('motivo') or '')[:60]}"
    for par, p in abertas.items():
        if par not in sair and not p.get("plano_agente"):        # plano do agente: só o agente decide sair
            motivo = tese_quebrada({**p, "moeda": par}, agora)
            if motivo:
                sair[par] = f"tese quebrou: {motivo}"
                quadro(f"tese quebrou em {par[:-4]}: {motivo}; saio")
    lista = [{"moeda": par, "lado": p["lado"], "motivo": p.get("motivo", ""), "stop_pct": p.get("stop_pct"), "alvo_pct": p.get("alvo_pct"),
              "max_min": p.get("max_min")} for par, p in abertas.items() if par not in sair]
    if not cmd["ligado"]:
        return lista, sair
    if cmd.get("modo") == "agente":
        return lista + ordens_para_lista(e, cmd, radar, agora, len(lista)), sair
    if not radar:
        return lista, sair
    recentes = {x.get("moeda") for x in e.get("fechadas") or []
                if agora - max(float(x.get("saida_t") or 0), float(x.get("registrada_t") or 0)) < ESFRIA_S}
    cands = list(radar.get("entradas") or [])
    cands.sort(key=lambda r: (r["moeda"] not in cmd["preferidas"], -r["nota"]))
    for r in cands:
        if len(lista) >= cmd["max_pos"]:
            break
        m = r["moeda"]
        if m in abertas or m in sair or m in recentes or m in cmd["bloqueadas"] or r["nota"] < cmd["nota_min"]:
            continue
        if cmd["lados"] in ("compra", "venda") and r["lado"] != cmd["lados"]:
            continue
        # 26/11 (placar do Juiz): entradas "scalper" do radar comum somaram −1,73 em 17; as de tendência de 4 h (posição) e as
        # preferidas do Radar pagaram tudo (OPG +2,47). Só entra posição ou preferida, salvo comando estilo = "todos".
        # 27/11 (dono: "menos e maiores", H83): só tendência de 4 h — a preferida do Radar também precisa estar nela
        if cmd.get("estilo", "posição") == "posição" and r.get("estilo") != "posição":
            continue
        alav = max(1, min(50, int(cmd.get("alav") or 20)))
        margem = max(0.05, min(0.5, float(cmd.get("margem_pct") or 0.3)))
        stop = max(r["stop_pct"] / 100, float(cmd.get("stop_min_pct") or 0))   # 27/11: stop curto demais = ruído; o tamanho cai junto (risco fixo)
        alvo = max(r["alvo_pct"] / 100, float(cmd.get("alvo_min_pct") or 0), 3 * stop)
        patr = float(e.get("patrimonio") or 10)
        risco = max(0.005, min(0.15, float(cmd.get("risco_pct") or 0.05)))
        noc = round(min(patr * margem * alav, patr * risco / stop), 2)   # dono (26/11): o stop custa no máximo risco_pct da carteira
        lista.append({"moeda": m, "lado": r["lado"], "stop_pct": stop, "alvo_pct": round(alvo, 4), "max_min": int(cmd.get("prazo_min") or 90),   # dono (26/11): 4 h é tempo demais
                      "nocional_usd": noc, "alav": alav,
                      "motivo": f"[{'preferida do Radar' if m in cmd['preferidas'] else 'radar'}] {r['estilo']}: 15m {r['v15']:+.2f}%, 1h {r['v1h']:+.2f}%, 4h {r['v4h']:+.2f}%, vol {r['vol_rel']}x, nota {r['nota']}"})
    return lista, sair


def briefing(e, cmd, radar, vivos, agora):
    """Quadro único da equipe (blackboard): escrito pelo motor DEPOIS de cada volta completa, com o que o CÓDIGO verificou.
    Todos os agentes leem isto primeiro: a mesma realidade, sem cada um reler a corretora no meio de uma troca."""
    pos = []
    for par, p in (e.get("abertas") or {}).items():
        ids = set(vivos or {})
        pos.append({"moeda": par, "lado": p["lado"], "entrada": p["entrada"], "ha_min": round((agora - p["entrada_t"]) / 60),
                    "nocional": round(p.get("nocional") or 0, 2), "alav": p.get("alav"),
                    "stop": (p.get("stop") or {}).get("preco"), "alvo": (p.get("alvo") or {}).get("preco"),
                    "stop_ok": None if vivos is None else bool(p.get("stop") and p["stop"]["id"] in ids),
                    "alvo_ok": None if vivos is None else bool(p.get("alvo") and p["alvo"]["id"] in ids),
                    "origem": "preferida do Radar" if "preferida do Radar" in str(p.get("motivo")) else "radar"})
    fe = (e.get("fechadas") or [])[-15:]
    b = {"t": agora, "verificado_pelo_codigo": vivos is not None, "patrimonio": e.get("patrimonio"), "capital": e.get("capital_inicial"),
         "posicoes": pos, "comando": {k: (sorted(v) if isinstance(v, set) else v) for k, v in cmd.items()},
         "ultimas_fechadas": [{"moeda": x.get("moeda"), "lado": x.get("lado"), "resultado": x.get("resultado_usd"),
                               "min": round((float(x.get("saida_t") or 0) - float(x.get("entrada_t") or 0)) / 60),
                               "saida": str(x.get("motivo_saida") or "")[:50],
                               "origem": "preferida do Radar" if "preferida do Radar" in str(x.get("motivo")) else "radar"} for x in fe],
         "radar_top": [{k: r[k] for k in ("moeda", "lado", "v1h", "nota")} for r in (radar or {}).get("entradas", [])[:6]]}
    tmp = EQUIPE / "briefing.tmp"
    tmp.write_text(json.dumps(b, ensure_ascii=False, indent=1))
    tmp.replace(EQUIPE / "briefing.json")


def volta(agora=None):
    agora = agora or time.time()
    cmd = comando()
    radar = ler_radar(agora)
    risco = _json(EQUIPE / "risco.json")
    c = C.conectar(AGENTE)
    with open(C.PASTA / f"{AGENTE}.lock", "w") as trava:
        fcntl.flock(trava, fcntl.LOCK_EX)
        conta = C.Conta(AGENTE, c)
        antes_ab, antes_fe = set(conta.e.get("abertas") or {}), len(conta.e.get("fechadas") or [])
        pz = int(cmd.get("prazo_min") or 90)
        for p_ in (conta.e.get("abertas") or {}).values():
            if float(p_.get("max_min") or 0) > pz and not p_.get("plano_agente"):
                p_["max_min"] = pz
        lista, sair = montar(conta.e, cmd, radar, risco, agora)
        for par, motivo in sair.items():                     # a saída leva o motivo real (quem pediu e por quê), não "fora da lista"
            if par in conta.e.get("abertas", {}):
                try:
                    conta.fechar(par, motivo)
                except Exception as ex:
                    print(f"falha ao fechar {par}: {ex}", flush=True)
        conta.rodada({"t": agora, "posicoes": lista})
        e = conta.e
        try:
            vivos = c.gatilhos_abertos()
        except Exception:
            vivos = None
    briefing(e, cmd, radar, vivos, agora)
    if cmd["sair_agora"] and not (cmd["sair_agora"] & set(e["abertas"])):
        try:
            c2 = _json(EQUIPE / "motor.json", {}) or {}
            c2["sair_agora"] = []
            (EQUIPE / "motor.json").write_text(json.dumps(c2, ensure_ascii=False))
        except OSError:
            pass
    novas = set(e["abertas"]) - antes_ab
    for par in novas:
        p = e["abertas"][par]
        quadro(f"entrou {par[:-4]} {p['lado']} a {p['entrada']:.6g}, stop {(p.get('stop') or {}).get('preco')}, alvo {(p.get('alvo') or {}).get('preco')}")
        falar("todos", "info", f"Entrei {'comprado' if p['lado'] == 'compra' else 'vendido'} em {par[:-4]} a {p['entrada']:.6g} "
              f"(US$ {p.get('nocional', 0):.0f}, {p.get('alav')}×). Stop {(p.get('stop') or {}).get('preco')}, alvo {(p.get('alvo') or {}).get('preco')}. {str(p.get('motivo'))[:90]}")
    for x in (e.get("fechadas") or [])[antes_fe:]:
        quadro(f"saiu {x['moeda'][:-4]} {x['lado']} a {x.get('saida'):.6g}: {x.get('resultado_usd', 0):+.3f} ({str(x.get('motivo_saida'))[:40]})")
        r = x.get("resultado_usd") or 0
        falar("todos", "info", f"{'Lucro' if r > 0 else 'Perda'} em {x['moeda'][:-4]}: {r:+.2f} US$ ({str(x.get('motivo_saida'))[:50]}). Patrimônio {e.get('patrimonio', 0):.2f}.")
        acordar("treinador", f"BingX fechou {x['moeda'][:-4]} {x['lado']} ({x.get('conf') or 'regra antiga'}) com {r:+.3f} US$ por '{str(x.get('motivo_saida'))[:50]}'. Escreva a lição em equipe/licoes_operador.md.",
                chave=f"fechou {x['moeda']} {x.get('saida_t')}")
    for par, p in (e.get("abertas") or {}).items():           # posição sofrendo: o motor pede opinião ao Risco, uma vez por posição
        if (p.get("resultado_aberto") or 0) < -0.01 * (p.get("nocional") or 0) * 0.5 and not p.get("perguntou_risco"):
            p["perguntou_risco"] = True
            acordar("guardiao", f"{par[:-4]} {p['lado']} está em {p.get('resultado_aberto', 0):+.2f} US$ (entrada {p['entrada']:.6g}, stop {(p.get('stop') or {}).get('preco')}). Mantém ou sai? (ordem_bingx.py sair / motor.py sair)",
                    chave=f"perdendo {par} {p.get('entrada_t')}")
    for x in (b_ := (_json(EQUIPE / "briefing.json", {}) or {})).get("posicoes", []):
        if x.get("stop_ok") is False:
            acordar("guardiao", f"{x['moeda'][:-4]}: stop NÃO está na corretora (briefing verificado pelo código).", chave=f"semstop {x['moeda']} {int(agora // 600)}")
            acordar("engenheiro", f"{x['moeda'][:-4]}: stop ausente na corretora; veja o log do baleias-motor.", chave=f"semstop {x['moeda']} {int(agora // 1800)}")
    for x in ((radar or {}).get("entradas") or [])[:10]:     # oportunidade rara: tendência de 4 h, volume ≥ 2×, sem descarte
        if x.get("estilo") == "posição" and not x.get("descarte") and float(x.get("vol_rel") or 0) >= 2 and x["moeda"] not in e["abertas"]:
            acordar("cacador", f"{x['moeda'][:-4]} {x['lado']}: 15m {x['v15']:+.2f}% 1h {x['v1h']:+.2f}% 4h {x['v4h']:+.2f}%, volume {x['vol_rel']}x. Vale ideia ao Operador?",
                    chave=f"radar {x['moeda']} {int(agora // 3600)}")
            break
    try:
        conta.salvar()
    except Exception:
        pass
    estado = {"t": agora, "ciclo_s": CICLO_S, "radar_t": _radar["t"], "lidas": (radar or {}).get("lidas"), "abertas": len(e["abertas"]),
              "max_pos": cmd["max_pos"], "ligado": cmd["ligado"], "patrimonio": e.get("patrimonio"), "novas": sorted(novas)}
    (EQUIPE / "motor_estado.json").write_text(json.dumps(estado, ensure_ascii=False))
    print(time.strftime("%H:%M:%S"), json.dumps(estado, ensure_ascii=False), flush=True)
    return estado


CHAVES = {"modo", "stop_min_pct", "prazo_min", "risco_pct", "estilo", "max_pos", "lados", "nota_min", "ligado", "bloqueadas", "preferidas", "sair_agora", "alav", "margem_pct", "alvo_min_pct"}


DONOS = {                                                     # 25/11: cada decisão tem UM dono; os outros propõem no canal (canal.py)
    "lados": {"laboratorio", "baleias"}, "nota_min": {"laboratorio", "baleias"}, "estilo": {"laboratorio", "baleias"}, "ligado": {"laboratorio", "baleias"},
    "preferidas": {"cacador", "baleias"}, "bloqueadas": {"cacador", "laboratorio", "baleias"},
    "sair_agora": {"guardiao", "laboratorio", "baleias"},
    "modo": {"baleias"}, "max_pos": {"baleias"}, "alav": {"baleias"}, "risco_pct": {"baleias"}, "prazo_min": {"baleias"}, "stop_min_pct": {"baleias"}, "margem_pct": {"baleias"}, "alvo_min_pct": {"baleias"},
}


def mudar(chave, valor, por, motivo):
    if chave not in CHAVES:
        raise SystemExit(f"chave inválida: {chave}; use {sorted(CHAVES)}")
    if por not in DONOS.get(chave, set()):
        raise SystemExit(f"RECUSADO: '{chave}' é decisão de {sorted(DONOS.get(chave, set()))}, não de {por}. "
                         f"Proponha no canal: python3 -I /home/servidor-de-producao/OpenBot/Shared/baleias/canal.py falar {por} "
                         f"{sorted(DONOS.get(chave, {'baleias'}))[0]} proposta \"<o que e por quê, com números>\"")
    arq = EQUIPE / "motor.json"
    with open(EQUIPE / "motor.lock", "w") as t:
        fcntl.flock(t, fcntl.LOCK_EX)
        c = {**PADRAO, **(_json(arq, {}) or {})}
        if chave in ("sair_agora", "bloqueadas") and isinstance(valor, str):
            m = valor.upper() if valor.upper().endswith("USDT") else valor.upper() + "USDT"
            c[chave] = sorted(set(c.get(chave) or []) | {m})
        else:
            c[chave] = valor
        c["atualizado_por"], c["motivo"], c["t"] = por, motivo, time.time()
        tmp = arq.with_suffix(".tmp")
        tmp.write_text(json.dumps(c, ensure_ascii=False))
        tmp.replace(arq)
    quadro_ag(por, f"motor: {chave} = {json.dumps(valor, ensure_ascii=False)} ({motivo})")
    return c


def quadro_ag(agente, texto):
    try:
        import importlib.util
        spec = importlib.util.spec_from_file_location("quadro_m2", SHARED / "quadro.py")
        q = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(q)
        q.registrar(agente, texto)
    except BaseException:
        pass


def vigia():
    """A cada VIGIA_S: preço de cada posição aberta; se fez novo pico, sobe o stop móvel / a garantia do lucro já (sem esperar a volta)."""
    e = _json(C.PASTA / f"{AGENTE}.json", {}) or {}
    if not e.get("abertas"):
        return 0
    c = C.conectar(AGENTE)
    picos = {}
    for par, p in e["abertas"].items():
        try:
            px = c.preco(par)
        except Exception:
            continue
        fav = (px / p["entrada"] - 1) if p["lado"] == "compra" else (1 - px / p["entrada"])
        if fav >= float(p.get("pico") or 0) + PICO_MIN:
            picos[par] = fav
    ganho = sum(max(0.0, f) * float(p.get("nocional") or 0) for par, p in e["abertas"].items() for f in [picos.get(par, float(p.get("pico") or 0))])
    travar = ganho >= TRAVA_CARTEIRA * float(e.get("patrimonio") or 10)
    if not picos and not travar:
        return 0
    with open(C.PASTA / f"{AGENTE}.lock", "w") as trava:
        fcntl.flock(trava, fcntl.LOCK_EX)
        conta = C.Conta(AGENTE, c)
        for par, fav in picos.items():
            if par in conta.e["abertas"]:
                conta.e["abertas"][par]["pico"] = max(float(conta.e["abertas"][par].get("pico") or 0), fav)
        if travar:
            for par, p in conta.e["abertas"].items():
                pk = float(p.get("pico") or 0)
                if pk > 0.004:
                    p["trava"] = max(float(p.get("trava") or 0), round(TRAVA_FRACAO * pk, 5))
        conta.mover_stops()
        conta.salvar()
    return len(picos)



def mesa_ligada():
    """01/12 (guardrail em código, não só no prompt — Arize "guardrails × evals"; Anthropic "Building effective agents"):
    com a mesa cirúrgica ligada ela é o ÚNICO executor. Comandos que mudam posição só passam com BALEIAS_EXECUTOR=mesa."""
    try:
        return bool(json.loads((EQUIPE / "mesa_cmd.json").read_text()).get("ligada"))
    except (OSError, ValueError):
        return False


def recusar_se_nao_for_a_mesa(comando):
    if mesa_ligada() and os.environ.get("BALEIAS_EXECUTOR") != "mesa":
        print(json.dumps({"ok": False, "recusado": comando, "motivo": "a mesa cirúrgica está ligada e é o único executor; "
                          "agente de IA só lê (use 'ver'). Para mexer, o dono desliga a mesa: cirurgia/mesa.py desligar"}, ensure_ascii=False))
        sys.exit(2)

def main():
    a = sys.argv[1:]
    if a[:1] == ["ver"]:
        e = _json(C.PASTA / f"{AGENTE}.json", {}) or {}
        print(json.dumps({"comando": _json(EQUIPE / "motor.json"), "estado": _json(EQUIPE / "motor_estado.json"),
                          "abertas": {k: {x: v.get(x) for x in ("lado", "entrada", "entrada_t", "stop_pct", "alvo_pct")} for k, v in (e.get("abertas") or {}).items()},
                          "ultimas_fechadas": [{x: f.get(x) for x in ("moeda", "lado", "resultado_usd", "motivo_saida")} for f in (e.get("fechadas") or [])[-10:]],
                          "patrimonio": e.get("patrimonio")}, ensure_ascii=False, indent=1, default=str))
        return
    if a[:1] in (["set"], ["sair"], ["bloquear"]):
        recusar_se_nao_for_a_mesa(a[0])
    if a[:1] == ["set"] and len(a) >= 5:
        print(json.dumps(mudar(a[1], json.loads(a[2]), a[3], " ".join(a[4:])), ensure_ascii=False))
        return
    if a[:1] in (["sair"], ["bloquear"]) and len(a) >= 4:
        print(json.dumps(mudar("sair_agora" if a[0] == "sair" else "bloqueadas", a[1], a[2], " ".join(a[3:])), ensure_ascii=False))
        return
    if a[:1] == ["uma"]:
        volta()
        return
    global ACORDAR_LIGADO
    ACORDAR_LIGADO = True
    proxima, ultimo = 0.0, time.time()
    while True:
        t0 = time.time()
        if t0 - ultimo > 120:                          # 27/11: a máquina dormiu 4h09m e ninguém soube; agora o motor avisa
            msg = f"a máquina dormiu {(t0 - ultimo) / 60:.0f} min (até {time.strftime('%H:%M', time.gmtime(t0))} UTC): sem vigia nesse tempo; só os stops na corretora protegeram"
            print(msg, flush=True)
            falar("todos", "info", msg)
        ultimo = t0
        try:
            if t0 >= proxima:
                volta()
                proxima = time.time() + CICLO_S
            else:
                vigia()
            status_corretora(True)
        except SystemExit as ex:                       # PARE (foco, endereço): espera e tenta de novo
            print(f"parado: {ex}", flush=True)
            status_corretora(False, ex)
            proxima = time.time() + CICLO_S
        except Exception as ex:
            print(f"erro: {type(ex).__name__}: {ex}", flush=True)
            status_corretora(False, f"{type(ex).__name__}: {ex}")
            acordar("engenheiro", f"motor BingX: {type(ex).__name__}: {str(ex)[:200]}", chave=f"erro {type(ex).__name__} {int(time.time() // 1800)}")
        time.sleep(max(1, VIGIA_S - (time.time() - t0)))


if __name__ == "__main__":
    main()
