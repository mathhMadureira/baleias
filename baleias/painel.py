"""Painel local, só de leitura, no estilo terminal (ideia do OpenTerminal: widgets densos, tema escuro, atualização contínua).

Escuta só em 127.0.0.1. O banco é aberto em modo somente leitura.
"""
import json
import subprocess
import os
import time
import sqlite3
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import banco, config
from .aprendizado import Modelo, media_ic

FONTE = "ao_vivo"
HTML = Path(__file__).with_name("painel.html")
HTML_AO_VIVO = Path(__file__).with_name("ao_vivo.html")
HTML_TERMINAL = Path(__file__).with_name("terminal.html")
HTML_MESA = Path(__file__).with_name("cirurgia.html")       # 30/11: mesa cirúrgica de day trade (página principal)
ESTADO_MESA = Path("/home/servidor-de-producao/OpenBot/Shared/baleias/equipe/mesa_estado.json")


def abrir_leitura(caminho=None):
    caminho = caminho or config.BANCO
    c = sqlite3.connect(f"file:{caminho}?mode=ro", uri=True, check_same_thread=False)
    c.row_factory = sqlite3.Row
    return c


def _ic(valores):
    r = media_ic(valores)
    return r and {k: round(v, 4) if isinstance(v, float) else v for k, v in r.items()}


def estado(c, fonte=FONTE):
    linhas = c.execute(
        "SELECT s.id, s.carteira, s.moeda, s.lado, s.tipo, s.nocional, s.t_sinal_ms, s.px_entrada, s.previsto, s.desvio, s.aprovado, s.alertado, "
        "r.liquido, r.controle_liquido, r.classe, r.px_saida FROM sinais s LEFT JOIN resultados r ON r.sinal_id=s.id WHERE s.fonte=? ORDER BY s.t_sinal_ms",
        (fonte,)).fetchall()
    resolvidos = [x for x in linhas if x["liquido"] is not None]
    aprovados = [x for x in resolvidos if x["aprovado"]]
    metade = len(resolvidos) // 2
    pct = lambda ls, k: [x[k] * 100 for x in ls]
    erros = [abs(x["previsto"] - x["liquido"] * 100) for x in resolvidos]
    classes = {}
    for x in resolvidos:
        classes[x["classe"]] = classes.get(x["classe"], 0) + 1
    r = c.execute("SELECT estado FROM modelo WHERE fonte=?", (fonte,)).fetchone()
    modelo = Modelo.de_json(r["estado"]) if r else Modelo()
    carteiras = []
    for w in c.execute("SELECT * FROM carteiras ORDER BY ativa DESC, nota DESC"):
        meus = [x for x in linhas if x["carteira"] == w["carteira"]]
        feitos = [x["liquido"] * 100 for x in meus if x["liquido"] is not None]
        p = modelo.peso(f"carteira:{w['carteira']}")
        carteiras.append({"carteira": w["carteira"], "ativa": bool(w["ativa"]), "conta": w["conta"], "sinais": len(meus),
                          "resolvidos": len(feitos), "media": round(sum(feitos) / len(feitos), 4) if feitos else None,
                          "peso": p and [round(p[0], 4), round(p[1], 4)], "motivo_saida": w["motivo_saida"]})
    licoes = [dict(l) for l in c.execute("SELECT caracteristica, efeito, n, media, baixo, alto FROM licoes WHERE fonte=? ORDER BY ABS(media) DESC", (fonte,))]
    noticias = [dict(n) for n in c.execute(
        "SELECT n.moeda, n.titulo, n.fonte, n.link, n.t_ms, n.sinal_id FROM noticias n JOIN sinais s ON s.id=n.sinal_id WHERE s.fonte=? "
        "ORDER BY n.t_ms DESC LIMIT 25", (fonte,))]
    rastros = [dict(r) for r in c.execute(
        "SELECT r.sinal_id, r.evento, r.t_ms, s.moeda, s.lado, s.carteira FROM rastros r JOIN sinais s ON s.id=r.sinal_id WHERE s.fonte=? "
        "ORDER BY r.t_ms DESC LIMIT 25", (fonte,))]
    ins = [dict(x) for x in c.execute(
        "SELECT s.acesso, s.data, s.ticker, s.cargo, s.valor, s.preco, s.previsto, s.desvio, s.aprovado, r.excesso, r.bruto, r.spy "
        "FROM insider_sinais s LEFT JOIN insider_resultados r ON r.acesso=s.acesso ORDER BY s.t_ms DESC LIMIT 40")]
    feitos = [x["excesso"] * 100 for x in c.execute("SELECT excesso FROM insider_resultados")]
    from . import previsao_vivo
    try:
        ops = [dict(x) for x in c.execute("SELECT modo, COALESCE(lado,'compra') lado, prob, t_compra, px_compra, t_venda, px_venda, resultado_usdt FROM robo_operacoes ORDER BY id DESC LIMIT 30")]
        tot = {m: c.execute("SELECT COUNT(*), COALESCE(SUM(resultado_usdt),0), SUM(resultado_usdt>0) FROM robo_operacoes WHERE modo=? AND t_venda IS NOT NULL", (m,)).fetchone()
               for m in ("simulado", "real")}
        est = c.execute("SELECT t_ms, msg FROM robo_estado WHERE id=1").fetchone() if c.execute("SELECT 1 FROM sqlite_master WHERE name='robo_estado'").fetchone() else None
        try:
            from executor import adaptativo
            versoes = adaptativo.painel(c)
        except Exception:
            versoes = []
        robo = {"versoes": versoes, "estado": dict(est) if est else None, "operacoes": ops, "totais": {m: {"n": t[0], "usdt": round(t[1], 4), "ganhos": t[2] or 0} for m, t in tot.items()}}
    except sqlite3.OperationalError:
        robo = {"operacoes": [], "totais": {}}
    from lab import ao_vivo
    try:
        fr = c.execute("SELECT estado FROM lab_funding WHERE id=1").fetchone()
        funding = json.loads(fr["estado"]) if fr else None
    except sqlite3.OperationalError:
        funding = None
    from lab import generativa
    from . import saude
    return {
        "servicos": saude.estado(c),
        "generativa": generativa.resumo(c),
        "generativa_v2": generativa.resumo(c, "llm_previsoes_v2"),
        "funding": funding,
        "tendencia": ao_vivo.resumo(c),
        "robo": robo,
        "previsao": previsao_vivo.resumo(c),
        "insider": {"compras": ins, "total": c.execute("SELECT COUNT(*) FROM insider_sinais").fetchone()[0],
                    "resolvidas": len(feitos), "excesso": _ic(feitos)},
        "noticias": noticias,
        "rastros": rastros,
        "resumo": {"sinais": len(linhas), "resolvidos": len(resolvidos), "aprovados_resolvidos": len(aprovados),
                   "aprendidos": modelo.n, "todos": _ic(pct(resolvidos, "liquido")), "controle": _ic(pct(resolvidos, "controle_liquido")),
                   "aprovados": _ic(pct(aprovados, "liquido")), "primeira_metade": _ic(pct(resolvidos[:metade], "liquido")),
                   "segunda_metade": _ic(pct(resolvidos[metade:], "liquido"))},
        "protocolo": {"para_alertar": [len(resolvidos), config.SINAIS_PARA_ALERTAR], "aprovados_para_testar": [len(aprovados), 100],
                      "para_decidir": [len(resolvidos), 300]},
        "curva_erro": [round(e, 4) for e in erros],
        "curva_resultado": [round(x["liquido"] * 100, 4) for x in resolvidos],
        "classes": classes,
        "licoes": licoes,
        "carteiras": carteiras,
        "sinais": [{k: x[k] for k in x.keys()} | {"liquido": x["liquido"] and round(x["liquido"] * 100, 4)} for x in linhas[-60:][::-1]],
    }


_VELAS_CACHE = {}


def _velas(caminho):
    """GET /api/candles?par=BTCUSDT&int=5m → [[t, abertura, máxima, mínima, fechamento], ...] da BingX (cache de 15 s)."""
    import re
    import time as _t
    import urllib.parse
    import urllib.request
    q = urllib.parse.parse_qs(urllib.parse.urlparse(caminho).query)
    par = re.sub(r"[^A-Z0-9]", "", (q.get("par") or ["BTCUSDT"])[0].upper())
    par = par if par.endswith("USDT") else par + "USDT"
    iv = (q.get("int") or ["5m"])[0]
    iv = iv if iv in ("1m", "5m", "15m", "1h", "4h") else "5m"
    chave = (par, iv)
    if chave in _VELAS_CACHE and _t.time() - _VELAS_CACHE[chave][0] < (5 if iv == "1m" else 15):   # 01/12: 1 min ao vivo
        return _VELAS_CACHE[chave][1]
    url = f"https://open-api.bingx.com/openApi/swap/v3/quote/klines?symbol={par[:-4]}-USDT&interval={iv}&limit=300"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=10) as r:
            d = json.load(r).get("data") or []
        out = sorted([[int(x["time"]) // 1000, float(x["open"]), float(x["high"]), float(x["low"]), float(x["close"])] for x in d])
    except Exception as ex:
        return {"erro": str(ex)[:120]}
    _VELAS_CACHE[chave] = (_t.time(), out)
    return out


_TIQUE = {"precos": {}, "pedidos": {}, "trava": None, "laco": False, "mercado": {}}
TIQUE_S = 1.0          # 1 busca por segundo na BingX, não importa quantos navegadores abram o painel
TIQUE_INATIVO_S = 60   # par que ninguém pede há 60 s sai do laço
TIQUE_TIMEOUT_S = 3    # a BingX responde em ~0,3–1,5 s daqui; 3 s cobre a lentidão sem travar o laço


def _tique_buscar(par):
    import urllib.request
    url = f"https://open-api.bingx.com/openApi/swap/v2/quote/price?symbol={par[:-4]}-USDT"
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=TIQUE_TIMEOUT_S) as r:
        d = json.load(r).get("data") or {}
    return {"par": par, "preco": float(d["price"]), "t": int(d.get("time") or time.time() * 1000) // 1000, "t_busca": time.time()}


def _mercado_buscar(par):
    """Livro (20 níveis) e últimos 40 negócios do par, dados públicos da BingX."""
    import urllib.request
    s = par[:-4] + "-USDT"

    def get(caminho):
        with urllib.request.urlopen(urllib.request.Request(f"https://open-api.bingx.com/openApi/swap/v2/quote/{caminho}",
                                                           headers={"User-Agent": "Mozilla/5.0"}), timeout=TIQUE_TIMEOUT_S) as r:
            return json.load(r).get("data")
    d = get(f"depth?symbol={s}&limit=20") or {}
    t = get(f"trades?symbol={s}&limit=40") or []
    return {"livro": {"compra": [[float(p), float(q)] for p, q in (d.get("bids") or [])[:12]],
                      "venda": sorted([[float(p), float(q)] for p, q in (d.get("asks") or [])], key=lambda x: x[0])[:12]},
            "negocios": [{"t": int(x["time"]) // 1000, "p": float(x["price"]), "q": float(x["qty"]), "usd": float(x.get("quoteQty") or 0),
                          "lado": "venda" if x.get("isBuyerMaker") else "compra"} for x in t][-40:],
            "t_busca": time.time()}


def _tique_laco():
    """01/12 (dono: "o painel não parece em tempo real"; REA mostrou 10 de 32 pedidos de preço sem resposta): UM laço de fundo busca o
    preço de cada par pedido a cada 1 s; a rota só lê a memória. Antes cada navegador batia na BingX por pedido e eles se acumulavam."""
    while True:
        t0 = time.time()
        with _TIQUE["trava"]:
            pares = [p for p, t in _TIQUE["pedidos"].items() if t0 - t < TIQUE_INATIVO_S]
        for par in pares:
            try:
                out = _tique_buscar(par)
                with _TIQUE["trava"]:
                    _TIQUE["precos"][par] = out
            except Exception:
                pass                                      # mantém o último preço; a idade do dado mostra ao painel que está velho
        time.sleep(max(0.05, TIQUE_S - (time.time() - t0)))


def _mercado_laco():
    """Laço separado do preço (livro + negócios fazem 2 pedidos; no mesmo laço atrasavam o preço para ~10 s)."""
    while True:
        t0 = time.time()
        with _TIQUE["trava"]:
            pares = [p for p, t in _TIQUE["pedidos"].items() if t0 - t < TIQUE_INATIVO_S]
        for par in pares:
            try:
                m = _mercado_buscar(par)
                with _TIQUE["trava"]:
                    _TIQUE["mercado"][par] = m
            except Exception:
                pass
        time.sleep(max(0.05, TIQUE_S - (time.time() - t0)))


def _tique(caminho):
    """GET /api/tique?par=NCCOGOLD2USDUSDT → {"preco", "t", "idade_s"} da memória (responde na hora)."""
    import re
    import threading
    import urllib.parse
    q = urllib.parse.parse_qs(urllib.parse.urlparse(caminho).query)
    par = re.sub(r"[^A-Z0-9]", "", (q.get("par") or ["NCCOGOLD2USDUSDT"])[0].upper())[:40]
    par = par if par.endswith("USDT") else par + "USDT"
    if _TIQUE["trava"] is None:
        _TIQUE["trava"] = threading.Lock()
    with _TIQUE["trava"]:
        _TIQUE["pedidos"][par] = time.time()
        if not _TIQUE["laco"]:
            _TIQUE["laco"] = True
            threading.Thread(target=_tique_laco, daemon=True, name="tique").start()
            threading.Thread(target=_mercado_laco, daemon=True, name="mercado").start()
        ult = _TIQUE["precos"].get(par)
    if ult is None:                                       # primeiro pedido deste par: busca uma vez agora
        try:
            ult = _tique_buscar(par)
            with _TIQUE["trava"]:
                _TIQUE["precos"][par] = ult
        except Exception as ex:
            return {"par": par, "erro": type(ex).__name__}
    return {**{k: v for k, v in ult.items() if k != "t_busca"}, "idade_s": round(time.time() - ult["t_busca"], 1)}


_MUD = {"t": 0.0, "dados": []}


_RT = {"t": 0.0, "dados": {"erro": "red team ainda não rodou"}}


def _red_team():
    """Ataques do red team sobre mesa_estado.json, em cache por 60 s."""
    if time.time() - _RT["t"] > 60:
        try:
            import importlib.util
            spec = importlib.util.spec_from_file_location("red_team", Path(__file__).resolve().parent.parent / "mesa" / "ferramentas" / "red_team.py")
            rt = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(rt)
            _RT["dados"] = rt.atacar(json.loads(ESTADO_MESA.read_text()))
        except Exception as ex:                       # noqa: BLE001 — o painel não cai por causa do red team
            _RT["dados"] = {"erro": f"red team falhou: {type(ex).__name__}"}
        _RT["t"] = time.time()
    return _RT["dados"]


def _mudancas():
    """Últimas 8 mudanças do repositório (hash, hora, título), em cache por 30 s; só leitura local do git."""
    if time.time() - _MUD["t"] > 30:
        try:
            r = subprocess.run(["git", "-C", str(Path(__file__).resolve().parent.parent), "log", "-8", "--format=%h%x1f%ct%x1f%s"],
                               capture_output=True, text=True, timeout=5)
            _MUD["dados"] = [{"id": h, "t": int(t), "titulo": m[:160]} for h, t, m in (l.split("\x1f", 2) for l in r.stdout.splitlines() if l.count("\x1f") == 2)]
        except (OSError, subprocess.SubprocessError, ValueError):
            pass
        _MUD["t"] = time.time()
    return _MUD["dados"]


def _mercado(caminho):
    """GET /api/mercado?par=… → preço + livro + negócios da memória (o laço de fundo renova a cada ~1 s)."""
    pr = _tique(caminho)
    par = pr.get("par")
    with _TIQUE["trava"]:
        m = dict(_TIQUE["mercado"].get(par) or {})
    if m:
        m["idade_s"] = round(time.time() - m.pop("t_busca"), 1)
    return {"preco": pr, **m}


INICIO = time.time()


class Manipulador(BaseHTTPRequestHandler):
    conexao = None
    motor = None

    def _enviar(self, codigo, corpo, tipo):
        self.send_response(codigo)
        self.send_header("Content-Type", tipo)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'")
        self.end_headers()
        try:
            self.wfile.write(corpo)
        except (BrokenPipeError, ConnectionResetError):   # o navegador fechou a aba ou desistiu do pedido: nada a fazer
            pass

    def do_GET(self):
        if self.path == "/api/estado":
            self._enviar(200, json.dumps(estado(self.conexao)).encode(), "application/json")
        elif self.path.startswith("/api/ao-vivo"):
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            num = lambda k: int(q.get(k, ["0"])[0] or 0)
            corpo = self.motor.instantaneo(num("desde"), num("calor")) if self.motor else {"erro": "motor desligado"}
            self._enviar(200, json.dumps(corpo).encode(), "application/json")
        elif self.path == "/ao-vivo":
            self._enviar(200, HTML_AO_VIVO.read_bytes(), "text/html; charset=utf-8")
        elif self.path.startswith("/api/robo"):
            from . import terminal_api
            vivos = {}
            if self.motor:
                with self.motor.trava:
                    vivos = {k: v["p"] for k, v in self.motor.mercado.items()}
            self._enviar(200, json.dumps(terminal_api.robo(vivos)).encode(), "application/json")
        elif self.path.startswith("/api/velas?"):
            from . import terminal_api
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            self._enviar(200, json.dumps(terminal_api.velas(q.get("m", ["BTC"])[0][:12])).encode(), "application/json")
        elif self.path.startswith("/api/backtest"):
            from . import terminal_api
            self._enviar(200, json.dumps(terminal_api.backtest()).encode(), "application/json")
        elif self.path.startswith("/api/velas-rapidas"):
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            iv = q.get("iv", ["1h"])[0]
            iv = iv if iv in ("1m", "5m", "15m", "1h", "4h", "1d") else "5m"
            try:
                corpo = self.motor.velas_ao_vivo(q.get("m", ["BTC"])[0], iv) if self.motor else {"erro": "motor desligado"}
            except Exception as e:
                corpo = {"erro": type(e).__name__}
            self._enviar(200, json.dumps(corpo).encode(), "application/json")
        elif self.path.startswith("/api/rapido"):
            if self.motor and self.motor.rapido:
                corpo = self.motor.rapido
            elif os.environ.get("BALEIAS_ROBOS_LOCAIS") != "1":     # 01/12 (bugfix): antes respondia "carregando" para sempre
                corpo = {"desligado": True, "motivo": "robô desligado: só a mesa cirúrgica opera (docs/INVENTARIO.md)"}
            else:
                corpo = {"carregando": True}
            self._enviar(200, json.dumps(corpo).encode(), "application/json")
        elif self.path.startswith("/api/replay"):
            from . import terminal_api
            self._enviar(200, json.dumps(terminal_api.replay()).encode(), "application/json")
        elif self.path.startswith("/api/scalper"):
            if self.motor and self.motor.scalper:
                corpo = self.motor.scalper
            elif os.environ.get("BALEIAS_ROBOS_LOCAIS") != "1":     # 01/12 (bugfix): antes respondia "carregando" para sempre
                corpo = {"desligado": True, "motivo": "robô desligado: só a mesa cirúrgica opera (docs/INVENTARIO.md)"}
            else:
                corpo = {"carregando": True}
            self._enviar(200, json.dumps(corpo).encode(), "application/json")
        elif self.path.startswith("/api/varredura"):
            if self.motor:
                with self.motor.trava:
                    corpo = {"moedas": list(self.motor.varredura["moedas"].values()), "log": list(self.motor.varredura["log"])[:25],
                             "voltas": self.motor.varredura["voltas"], "agora": time.time()}
            else:
                corpo = {"moedas": [], "log": []}
            self._enviar(200, json.dumps(corpo).encode(), "application/json")
        elif self.path.startswith("/api/cirurgia/stream"):    # 30/11: eventos do servidor (SSE; livro FastAPI cap. 6) — empurra cada gravação
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "keep-alive")
            self.end_headers()
            visto, ini, ult_env = 0.0, time.time(), time.time()
            self.wfile.write(b"retry: 3000\n\n")                 # livro FastAPI cap. 6: o servidor sugere o intervalo de reconexão
            try:
                while time.time() - ini < 600:                    # 10 min por conexão; o navegador reconecta sozinho
                    try:
                        m = ESTADO_MESA.stat().st_mtime
                    except OSError:
                        m = 0.0
                    if m != visto:
                        visto = m
                        try:
                            corpo = ESTADO_MESA.read_text()
                            json.loads(corpo)                     # só envia JSON completo (gravação atômica, mas confere)
                            self.wfile.write(b"data: " + corpo.replace("\n", " ").encode("utf-8") + b"\n\n")
                            self.wfile.flush()
                            ult_env = time.time()
                        except (OSError, ValueError):
                            pass
                    elif time.time() - ult_env > 15:
                        self.wfile.write(b": batimento\n\n")
                        self.wfile.flush()
                        ult_env = time.time()
                    time.sleep(0.4)
            except (BrokenPipeError, ConnectionResetError):
                pass
        elif self.path.startswith("/api/cirurgia"):
            try:
                corpo = json.loads(ESTADO_MESA.read_text())
            except (OSError, ValueError):
                corpo = {"erro": "a mesa ainda não gravou estado (serviço baleias-mesa parado?)"}
            self._enviar(200, json.dumps(corpo, ensure_ascii=False).encode("utf-8"), "application/json")
        elif self.path.startswith("/api/mesa"):
            from . import mesa
            try:
                corpo = mesa.mesa()
            except Exception as e:                         # rede/git fora do ar: responde o erro em vez de derrubar a conexão
                corpo = {"erro": type(e).__name__}
            self._enviar(200, json.dumps(corpo).encode(), "application/json")
        elif self.path.startswith("/api/versao"):
            import hashlib
            self._enviar(200, json.dumps({"versao": hashlib.sha1(HTML_TERMINAL.read_bytes()).hexdigest()[:12],
                                          "mesa": hashlib.sha1(HTML_MESA.read_bytes()).hexdigest()[:12]}).encode(), "application/json")
        elif self.path.startswith("/static/"):           # 27/11: painel de terminal — biblioteca de gráficos guardada aqui (sem CDN)
            nome = self.path.split("?")[0].rsplit("/", 1)[-1]
            arq = Path(__file__).with_name("static") / nome
            if nome in ("lightweight-charts-5.0.8.js", "lightweight-charts-LICENSE.txt") and arq.exists():
                self._enviar(200, arq.read_bytes(), "application/javascript" if nome.endswith(".js") else "text/plain; charset=utf-8")
            else:
                self._enviar(404, b"", "text/plain")
        elif self.path.startswith("/api/redteam"):       # 02/12: red team ataca a mesa com os dados reais (mesa/ferramentas/red_team.py)
            self._enviar(200, json.dumps(_red_team(), ensure_ascii=False, default=str).encode("utf-8"), "application/json")
        elif self.path.startswith("/api/pump"):          # 02/12: memecoins novas da Solana no PAPEL (motor_pump.py)
            try:
                arq = "estado_dex.json" if "dex" in self.path else "estado.json"      # 02/12: ?dex = motor da DexScreener (motor_dex.py)
                e = json.loads((Path("/home/servidor-de-producao/OpenBot/Shared/baleias/pump") / arq).read_text())
                corpo = {k: e.get(k) for k in ("capital", "caixa", "patrimonio", "atualizado", "sol", "lidas")}
                corpo["abertas"] = [{"mint": m, "nome": (p.get("symbol") or p.get("nome") or p.get("simbolo") or m[:6]), **{k: p.get(k) for k in ("entrada", "preco", "resultado", "t", "motivo", "url")}}
                                    for m, p in (e.get("abertas") or {}).items()]
                corpo["fechadas"] = [{k: f.get(k) for k in ("symbol", "nome", "resultado_usd", "motivo", "saida_t", "ret", "url")} for f in (e.get("fechadas") or [])[-10:]][::-1]
                corpo["conhecidas"] = len(e.get("conhecidas") or {})
                corpo["eventos"] = (e.get("eventos") or [])[-6:][::-1]
            except (OSError, ValueError):
                corpo = {"erro": "motor de memecoins sem estado"}
            self._enviar(200, json.dumps(corpo, ensure_ascii=False, default=str).encode("utf-8"), "application/json")
        elif self.path.startswith("/api/estrategias"):   # 01/12: catálogo de estratégias de day trade e o que já foi medido
            try:
                corpo = json.loads((ESTADO_MESA.parent / "estrategias.json").read_text())
            except (OSError, ValueError):
                corpo = []
            self._enviar(200, json.dumps(corpo, ensure_ascii=False).encode("utf-8"), "application/json")
        elif self.path.startswith("/api/mudancas"):      # 01/12 (dono: "toda mudança no back aparece também no painel"): últimos commits
            self._enviar(200, json.dumps(_mudancas(), ensure_ascii=False).encode("utf-8"), "application/json")
        elif self.path.startswith("/api/equipe-ia"):     # 01/12: o que cada agente de IA do OpenBot está fazendo (ferramentas/registrar.py)
            try:
                corpo = json.loads((ESTADO_MESA.parent / "agentes_ia.json").read_text())
            except (OSError, ValueError):
                corpo = {}
            self._enviar(200, json.dumps(corpo, ensure_ascii=False).encode("utf-8"), "application/json")
        elif self.path.startswith("/api/mercado"):
            self._enviar(200, json.dumps(_mercado(self.path)).encode("utf-8"), "application/json")
        elif self.path.startswith("/api/tique"):
            self._enviar(200, json.dumps(_tique(self.path)).encode("utf-8"), "application/json")
        elif self.path.startswith("/api/candles"):        # velas da BingX (dado público) para o gráfico da posição
            self._enviar(200, json.dumps(_velas(self.path), ensure_ascii=False).encode("utf-8"), "application/json")
        elif self.path == "/favicon.ico":
            self._enviar(204, b"", "image/x-icon")
        elif self.path.startswith("/api/nuvem"):
            from . import mesa
            try:
                corpo = mesa.nuvem()
            except Exception as ex:
                corpo = {"erro": f"{type(ex).__name__}: {ex}"}
            self._enviar(200, json.dumps(corpo, ensure_ascii=False).encode("utf-8"), "application/json")
        elif self.path.startswith("/api/painel-mesa"):
            from . import mesa
            try:
                corpo = mesa.painel_mesa()
            except Exception as ex:
                corpo = {"erro": f"{type(ex).__name__}: {ex}"}
            self._enviar(200, json.dumps(corpo, ensure_ascii=False).encode("utf-8"), "application/json")
        elif self.path.startswith("/api/vivo"):
            from . import vivo
            try:
                corpo = vivo.vivo()
            except Exception as ex:
                corpo = {"erro": f"{type(ex).__name__}: {ex}"}
            self._enviar(200, json.dumps(corpo, ensure_ascii=False).encode("utf-8"), "application/json")
        elif self.path.startswith("/api/placar"):
            from . import mesa
            try:
                corpo = mesa.placar_painel()
            except Exception as ex:
                corpo = {"erro": f"{type(ex).__name__}: {ex}"}
            self._enviar(200, json.dumps(corpo, ensure_ascii=False).encode("utf-8"), "application/json")
        elif self.path.startswith("/api/sala"):
            from . import mesa
            try:
                corpo = mesa.sala_painel(forcar="forcar" in self.path)
            except Exception as ex:
                corpo = {"erro": f"{type(ex).__name__}: {ex}"}
            self._enviar(200, json.dumps(corpo, ensure_ascii=False).encode("utf-8"), "application/json")
        elif self.path.startswith("/api/licoes"):
            from . import mesa
            try:
                texto = mesa.licoes()
            except Exception as ex:
                texto = f"Erro ao ler o diário: {ex}"
            self._enviar(200, texto.encode("utf-8"), "text/markdown; charset=utf-8")
        elif self.path.startswith("/api/realizados"):
            from . import mesa
            try:
                corpo = mesa.realizados()
            except Exception as e:                         # rede/git fora do ar: responde o erro em vez de derrubar a conexão
                corpo = {"erro": type(e).__name__}
            self._enviar(200, json.dumps(corpo).encode(), "application/json")
        elif self.path.startswith("/api/moedas-cerebros"):
            from . import mesa
            try:
                corpo = mesa.cerebros_por_moeda()
            except Exception as e:                         # rede/git fora do ar: responde o erro em vez de derrubar a conexão
                corpo = {"erro": type(e).__name__}
            self._enviar(200, json.dumps(corpo).encode(), "application/json")
        elif self.path.startswith("/api/cerebro"):
            if self.motor and self.motor.cerebro:
                corpo = self.motor.cerebro
            elif time.time() - INICIO > 180:                         # 01/12 (bugfix): a nuvem do cérebro está desligada; o v4 roda local
                corpo = {"desligado": True, "motivo": "cérebro da nuvem desligado; o v4 roda nesta máquina (baleias-v4, equipe/v4_previsoes.json)"}
            else:
                corpo = {"carregando": True}
            self._enviar(200, json.dumps(corpo).encode(), "application/json")
        elif self.path.startswith("/api/vortice"):
            corpo = self.motor.vortice if self.motor and self.motor.vortice else {"carregando": True}
            self._enviar(200, json.dumps(corpo).encode(), "application/json")
        elif self.path.startswith("/api/mapa"):
            corpo = self.motor.mapa if self.motor and self.motor.mapa else {"carregando": True}
            self._enviar(200, json.dumps(corpo).encode(), "application/json")
        elif self.path.startswith("/api/funding"):
            from . import terminal_api
            self._enviar(200, json.dumps(terminal_api.funding()).encode(), "application/json")
        elif self.path.startswith("/api/lab"):
            from . import terminal_api
            self._enviar(200, json.dumps(terminal_api.lab()).encode(), "application/json")
        elif self.path in ("/", "/index.html"):
            self._enviar(200, HTML_MESA.read_bytes(), "text/html; charset=utf-8")
        elif self.path == "/sala":
            self._enviar(200, HTML_TERMINAL.read_bytes(), "text/html; charset=utf-8")
        elif self.path == "/baleias":
            self._enviar(200, HTML.read_bytes(), "text/html; charset=utf-8")
        else:
            self._enviar(404, b"{}", "application/json")

    def do_POST(self):
        """Única escrita do painel: o dono manda mensagem para a sala da mesa (/api/sala). Só aceita pedido da própria página."""
        origem = self.headers.get("Origin", "")
        if self.path != "/api/sala" or origem not in ("http://127.0.0.1:8787", "http://localhost:8787"):
            self._enviar(403, b'{"erro": "proibido"}', "application/json")
            return
        try:
            n = min(int(self.headers.get("Content-Length", 0)), 8000)
            pedido = json.loads(self.rfile.read(n) or b"{}")
            from . import mesa
            corpo = mesa.enviar_ao_chefe(pedido.get("texto", ""), para=str(pedido.get("para", "claude")))
        except Exception as ex:
            corpo = {"erro": f"{type(ex).__name__}: {ex}"}
        self._enviar(200 if corpo.get("ok") else 400, json.dumps(corpo, ensure_ascii=False).encode("utf-8"), "application/json")

    def do_HEAD(self):
        """01/12 (bugfix): HEAD respondia 501; monitores e proxies usam HEAD para saber se o painel está de pé."""
        conhecidas = ("/", "/index.html", "/sala", "/baleias", "/ao-vivo")
        self.send_response(200 if self.path.split("?")[0] in conhecidas or self.path.startswith("/api/") else 404)
        self.send_header("Content-Type", "text/html; charset=utf-8" if not self.path.startswith("/api/") else "application/json")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()

    def log_message(self, *a):
        pass


def servir(porta=8787):
    banco.abrir().close()  # garante que o esquema existe antes de abrir só leitura
    Manipulador.conexao = abrir_leitura()
    if os.environ.get("BALEIAS_SEM_TEMPO_REAL") != "1":
        from .tempo_real import Motor
        Manipulador.motor = Motor(abrir=abrir_leitura).iniciar()
    ThreadingHTTPServer(("127.0.0.1", porta), Manipulador).serve_forever()
