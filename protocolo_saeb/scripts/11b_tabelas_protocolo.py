"""Regenera as tabelas da etapa multijuiz no PROTOCOLO.md (§10) a partir dos dados, para um juiz novo não exigir edição à mão.

Reescreve só o que está entre os marcadores `<!-- gerado:NOME -->` e `<!-- /gerado:NOME -->`:
- juizes: a lista de config/juizes_multijuiz.json;
- sondas: o resultado das sondas de sanidade de cada juiz (multijuiz_sanidade.jsonl).
O texto em volta (interpretação das sondas, limitações) continua escrito à mão: revise-o quando os números mudarem.
Avisa se houver juiz nos dados que não está no config, ou juiz do config ainda sem sondas.

  python 11b_tabelas_protocolo.py [--conferir]   # --conferir: só diz se o PROTOCOLO.md está desatualizado (sai com 1)
"""
import argparse
import json
import re
import sys

from comum import DADOS, RAIZ, ler_jsonl

PROTOCOLO = RAIZ / "PROTOCOLO.md"
JUIZES = RAIZ / "config" / "juizes_multijuiz.json"
SANIDADE = DADOS / "avaliacao_auto" / "multijuiz_sanidade.jsonl"
GRUPO = {"generico": "genérico", "brasileiro": "brasileiro"}


def tabela_juizes(juizes):
    linhas = ["| Rótulo | Modelo no Ollama | Camada | Grupo | Par (base) | Família |", "|---|---|---|---|---|---|"]
    for j in juizes:
        modelo = f"`{j['modelo']}`" + (f" (criado por `make {j['preparo']}`)" if j.get("preparo") else "")
        linhas.append(f"| {j['rotulo']} | {modelo} | {j['camada']} | {GRUPO[j['grupo']]} | {j['par'] or '—'} | {j['familia']} |")
    return linhas


def tabela_sondas(juizes, sanidade):
    colunas = list(dict.fromkeys((r["sonda"], r["criterio"]) for r in sanidade))
    por_juiz = {}
    for r in sanidade:
        por_juiz.setdefault(r["rotulo"], {})[(r["sonda"], r["criterio"])] = r
    cabecalho = [f"{s} / {c}" for s, c in colunas]
    linhas = ["| Juiz | " + " | ".join(cabecalho) + " | Passou |", "|---|" + "---|" * (len(colunas) + 1)]
    for j in juizes:
        res = por_juiz.get(j["rotulo"], {})
        celulas = [f"{res[k]['nota_1a5']} {'✓' if res[k]['passou'] else '✗'}" if k in res else "—" for k in colunas]
        passou = f"{sum(r['passou'] for r in res.values())}/{len(res)}" if res else "ainda não rodou"
        linhas.append(f"| {j['rotulo']} | " + " | ".join(celulas) + f" | {passou} |")
    return linhas


def substituir(texto, nome, linhas):
    padrao = re.compile(rf"(<!-- gerado:{nome} -->\n).*?(<!-- /gerado:{nome} -->)", re.S)
    if not padrao.search(texto):
        raise SystemExit(f"marcadores <!-- gerado:{nome} --> não encontrados em {PROTOCOLO.name}")
    return padrao.sub(lambda m: m.group(1) + "\n".join(linhas) + "\n" + m.group(2), texto)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--conferir", action="store_true")
    a = ap.parse_args()

    juizes = json.loads(JUIZES.read_text(encoding="utf-8"))["juizes"]
    sanidade = ler_jsonl(SANIDADE)
    rotulos = {j["rotulo"] for j in juizes}
    nos_dados = {r["rotulo"] for r in [*sanidade, *ler_jsonl(DADOS / "avaliacao_auto" / "multijuiz.jsonl")]}
    for r in sorted(nos_dados - rotulos):
        print(f"AVISO: {r} tem resultados, mas não está em {JUIZES.name}")
    for r in sorted(rotulos - {s["rotulo"] for s in sanidade}):
        print(f"AVISO: {r} ainda não passou pelas sondas")

    antes = PROTOCOLO.read_text(encoding="utf-8")
    depois = substituir(substituir(antes, "juizes", tabela_juizes(juizes)), "sondas", tabela_sondas(juizes, sanidade))
    if a.conferir:
        print("PROTOCOLO.md em dia" if antes == depois else "PROTOCOLO.md DESATUALIZADO: rode 11b_tabelas_protocolo.py")
        sys.exit(0 if antes == depois else 1)
    if antes != depois:
        PROTOCOLO.write_text(depois, encoding="utf-8")
        print("tabelas do §10 atualizadas em PROTOCOLO.md: revise o texto em volta (sondas e limitações)")
    else:
        print("tabelas do §10 já estavam em dia")


if __name__ == "__main__":
    main()
