"""Vigia de saúde SEM IA (27/11; refeito 30/11 para a mesa cirúrgica). A cada 2 min (timer baleias-vigia) confere o que roda de verdade e grava
equipe/saude.json; o painel mostra uma faixa vermelha com cada problema. Não acorda agente de IA (dono: um único executor, sem rotinas).
Livro ML for High-Risk Applications, cap. 3/5: monitorar em tempo real e alertar humanos; 'metamonitoramento' (o próprio sistema funcionando)."""
import json
import subprocess
import time
from pathlib import Path

S = Path("/home/servidor-de-producao/OpenBot/Shared/baleias")
SAIDA = S / "equipe" / "saude.json"


def _idade(p, campo):
    try:
        return time.time() - float(json.loads(Path(p).read_text()).get(campo) or 0)
    except (OSError, ValueError):
        return 1e9


def _ativo(svc):
    return subprocess.run(["systemctl", "--user", "is-active", "--quiet", svc]).returncode == 0


def checar():
    problemas = []
    try:
        ligada = bool(json.loads((S / "equipe" / "mesa_cmd.json").read_text()).get("ligada"))
    except (OSError, ValueError):
        ligada = False
    for svc in ("baleias-mesa", "baleias-painel") + (("baleias-motor",) if ligada else ()):
        if not _ativo(svc):
            problemas.append(f"serviço {svc} parado")
    if ligada:
        if (i := _idade(S / "equipe" / "mesa_estado.json", "t")) > 90:
            problemas.append(f"mesa sem gravar há {i:.0f} s")
        if (i := _idade(S / "equipe" / "briefing.json", "t")) > 300:
            problemas.append(f"motor da corretora sem briefing há {i:.0f} s")
    try:
        for t in sorted((Path.home() / ".config/systemd/user").glob("baleias-*.timer")):
            if t.stem in ("baleias-h79", "baleias-backup") and not _ativo(t.name):
                problemas.append(f"agendamento {t.stem} desligado")
    except OSError:
        pass
    bk = sorted((Path.home() / "backups" / "baleias").glob("estado_*.tar.gz"))
    if not bk or time.time() - bk[-1].stat().st_mtime > 2 * 86400:
        problemas.append("cópia diária do estado com mais de 2 dias")
    return {"t": time.time(), "mesa_ligada": ligada, "problemas": problemas}


def main():
    r = checar()
    tmp = SAIDA.with_suffix(".tmp")
    tmp.write_text(json.dumps(r, ensure_ascii=False))
    tmp.replace(SAIDA)
    print("; ".join(r["problemas"]) or "tudo certo")


if __name__ == "__main__":
    main()
