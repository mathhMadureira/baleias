"""Livro-razão do WEALTH OPERATOR (30/11/2026; ideia do "hash-chained ledger" do ai-hedge-fund).

Cada registro guarda o hash do anterior: apagar ou editar uma linha quebra a corrente e `verificar` acusa.
Registra decisões, aprovações do dono, ordens, travas e o botão de parada. Não guarda chave, senha nem token.
Uso: python3 -I livro_razao.py registrar <tipo> "<texto>" [--dados '<json>']
     python3 -I livro_razao.py verificar        → OK ou a primeira linha quebrada
     python3 -I livro_razao.py ultimos [n]
"""
import hashlib
import json
import sys
import time
from pathlib import Path

ARQ = Path("/home/servidor-de-producao/OpenBot/Shared/baleias/equipe/livro_razao.jsonl")
TIPOS = {"decisao", "aprovacao", "recusa", "ordem", "saida", "trava", "parada", "nota"}
ZERO = "0" * 64


def _h(reg):
    corpo = {k: reg[k] for k in ("n", "t", "tipo", "texto", "dados", "anterior")}
    return hashlib.sha256(json.dumps(corpo, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def ler(arq=ARQ):
    return [json.loads(x) for x in arq.read_text().splitlines() if x.strip()] if arq.exists() else []


def registrar(tipo, texto, dados=None, arq=ARQ, agora=None):
    if tipo not in TIPOS:
        raise ValueError(f"tipo inválido: {tipo} (use {', '.join(sorted(TIPOS))})")
    regs = ler(arq)
    reg = {"n": len(regs) + 1, "t": agora or time.time(), "tipo": tipo, "texto": str(texto), "dados": dados or {},
           "anterior": regs[-1]["hash"] if regs else ZERO}
    reg["hash"] = _h(reg)
    with open(arq, "a") as f:
        f.write(json.dumps(reg, ensure_ascii=False) + "\n")
    return reg


def verificar(arq=ARQ):
    ant = ZERO
    for i, r in enumerate(ler(arq), 1):
        if r.get("n") != i or r.get("anterior") != ant or _h(r) != r.get("hash"):
            return False, i
        ant = r["hash"]
    return True, None


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    if argv[1] == "registrar":
        dados = json.loads(argv[argv.index("--dados") + 1]) if "--dados" in argv else None
        r = registrar(argv[2], argv[3], dados)
        print(f"#{r['n']} {r['tipo']} gravado ({r['hash'][:12]})")
        return 0
    if argv[1] == "verificar":
        ok, linha = verificar()
        print("OK: corrente íntegra" if ok else f"QUEBRADO na linha {linha}: alguém editou ou apagou registro")
        return 0 if ok else 3
    if argv[1] == "ultimos":
        for r in ler()[-int(argv[2] if len(argv) > 2 else 10):]:
            print(f"#{r['n']} {time.strftime('%d/%m %H:%M', time.localtime(r['t']))} {r['tipo']}: {r['texto']}")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
