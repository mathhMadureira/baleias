# Cobertura de testes (o "simplecov" do Python)

Ferramenta: `coverage` 7.18, instalado só em `.venv-dev/` (ambiente com os pacotes do sistema; não mexe no Python do sistema).

```
.venv-dev/bin/python -m coverage run -m unittest tests.test_baleias
.venv-dev/bin/python -m coverage report --sort=cover
.venv-dev/bin/python -m coverage html -d htmlcov      # relatório navegável
```

Configuração em `.coveragerc` (mede o projeto inteiro; fora: testes, ambientes e a cópia do OpenBot).

## 01/12/2026 — antes × depois do bugfix de API e rotas

| Arquivo | Antes | Depois |
|---|---|---|
| Projeto inteiro | 34% | 37% |
| baleias/painel.py (rotas) | 21% | 70% |
| baleias/terminal_api.py | 0% | 81% |
| baleias/mesa.py (dados do painel) | 44% | 83% |
| mesa/operar/corretora.py | 54% | 58% |
| mesa/cirurgia/mesa.py | 27% | 29% |

Os scripts de `lab/` são experimentos de uma vez só (0% é esperado). O maior buraco que segue em produção é o laço principal da
mesa (`mesa/cirurgia/mesa.py`, função `main`) e o motor (`mesa/operar/motor.py`), que dependem da corretora ao vivo.
