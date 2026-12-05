"""Instantâneo estático do painel multijuiz, para publicar (GitHub Pages) sem servidor.

Gera, em painel_publico/ (não versionado na main):
  index.html  a mesma página de painel/index.html, em modo estático (window.PAINEL_ESTATICO)
  dados.json  o mesmo JSON de /api/dados, sem o fim do log nem o juiz em execução, com data e commit do instantâneo
  .nojekyll   para o GitHub Pages servir os arquivos como estão

Inclui o texto das 80 questões e as justificativas dos juízes: publicar torna isso público.

  python 12b_exportar_painel.py [--saida DIR]
Só biblioteca padrão.
"""
import argparse
import datetime
import importlib.util
import json
import subprocess
from pathlib import Path

from comum import RAIZ

MARCA = "</head>"
INJECAO = "<script>window.PAINEL_ESTATICO = true;</script>\n</head>"


def carregar_painel():
    spec = importlib.util.spec_from_file_location("painel", Path(__file__).with_name("12_painel.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def commit_atual():
    try:
        saida = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=RAIZ, capture_output=True, text=True,
                               timeout=10)
        return saida.stdout.strip() or None
    except (OSError, subprocess.TimeoutExpired):
        return None


def exportar(saida):
    painel = carregar_painel()
    dados = painel.montar()
    dados["rodando"] = None
    dados["log"] = []
    dados["gerado_em"] = datetime.datetime.now().astimezone().strftime("%d/%m/%Y %H:%M")
    dados["commit"] = commit_atual()

    pagina = painel.PAGINA.read_text(encoding="utf-8")
    if pagina.count(MARCA) != 1:
        raise SystemExit(f"{painel.PAGINA}: esperava um único {MARCA}")
    saida.mkdir(parents=True, exist_ok=True)
    (saida / "index.html").write_text(pagina.replace(MARCA, INJECAO), encoding="utf-8")
    (saida / "dados.json").write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")
    (saida / ".nojekyll").write_text("", encoding="utf-8")
    return dados


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--saida", type=Path, default=RAIZ / "painel_publico")
    a = ap.parse_args()
    d = exportar(a.saida)
    print(f"instantâneo em {a.saida}: {len(d['juizes'])} juízes, {len(d['notas'])} notas, "
          f"{len(d['questoes'])} questões, gerado {d['gerado_em']} (commit {d['commit']})")


if __name__ == "__main__":
    main()
