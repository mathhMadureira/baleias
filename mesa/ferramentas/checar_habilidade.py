"""Valida uma habilidade (pasta com SKILL.md) contra o checklist do guia de habilidades da Anthropic (lido com o REA em 01/12/2026).
Uso: python3 -I checar_habilidade.py <pasta> [<pasta> ...]   → JSON por pasta; sai 1 se alguma falhar.
Ciclo: rodar → corrigir o que a mensagem aponta → rodar de novo, até passar."""
import json
import re
import sys
from pathlib import Path

LINHAS_MAX = 500           # guia: "SKILL.md body is under 500 lines"
DESCRICAO_MAX = 1024       # limite do campo description no padrão Agent Skills
CENARIOS_MIN = 3           # guia: "At least three evaluations created"


def checar(pasta):
    pasta, erros = Path(pasta), []
    sk = pasta / "SKILL.md"
    if not sk.exists():
        return {"pasta": str(pasta), "ok": False, "erros": ["falta SKILL.md"]}
    t = sk.read_text()
    m = re.match(r"^---\n(.*?)\n---\n(.*)$", t, re.S)
    if not m:
        return {"pasta": str(pasta), "ok": False, "erros": ["SKILL.md sem cabeçalho --- name/description ---"]}
    cab, corpo = m.group(1), m.group(2)
    nome = re.search(r"^name:\s*(.+)$", cab, re.M)
    desc = re.search(r"^description:\s*(.+)$", cab, re.M)
    if not nome:
        erros.append("cabeçalho sem name")
    if not desc:
        erros.append("cabeçalho sem description")
    else:
        d = desc.group(1)
        if len(d) > DESCRICAO_MAX:
            erros.append(f"description com {len(d)} caracteres (máximo {DESCRICAO_MAX})")
        if not re.search(r"\bUse (quando|em|no|na|para)\b", d):
            erros.append("description não diz QUANDO usar (falta 'Use quando ...')")
    n = corpo.count("\n") + 1
    if n > LINHAS_MAX:
        erros.append(f"corpo com {n} linhas (máximo {LINHAS_MAX}); mova detalhes para arquivos de referência")
    if re.search(r"[A-Za-z]:\\\\|\\\\[A-Za-z_]+\\\\", corpo):
        erros.append("caminho no estilo Windows (use /)")
    for ref in set(re.findall(r"`(/[^`\s]+\.py)", corpo)):        # todo script citado com caminho absoluto tem de existir
        if not Path(ref).exists():
            erros.append(f"script citado não existe: {ref}")
    ev = pasta / "evals.json"
    if not ev.exists():
        erros.append(f"falta evals.json com ≥ {CENARIOS_MIN} cenários")
    else:
        try:
            cs = json.loads(ev.read_text())
            cs = cs.get("cenarios", cs) if isinstance(cs, dict) else cs
            ok = [c for c in cs if c.get("pedido") and c.get("esperado")]
            if len(ok) < CENARIOS_MIN:
                erros.append(f"evals.json com {len(ok)} cenários válidos (mínimo {CENARIOS_MIN}; cada um com 'pedido' e 'esperado')")
        except (ValueError, AttributeError) as ex:
            erros.append(f"evals.json ilegível: {type(ex).__name__}")
    return {"pasta": str(pasta), "nome": nome.group(1).strip() if nome else None, "ok": not erros, "erros": erros}


if __name__ == "__main__":
    res = [checar(p) for p in sys.argv[1:]]
    print(json.dumps(res, ensure_ascii=False, indent=1))
    sys.exit(0 if res and all(r["ok"] for r in res) else 1)
