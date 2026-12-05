"""Gera a versão final de 80 questões (2º, 5º e 9º ano) avaliada na etapa multijuiz.

A seleção foi feita por curadoria, fora do pipeline: a lista de ids em config/selecao_80.json é a fonte da verdade.
Este script copia esses itens de questoes_saeb4.jsonl, sem alterar nenhum campo, na ordem da lista, e confere:
ids únicos, todos presentes na origem, só dos anos previstos e o total declarado.

Saída: dados/geracoes/questoes_80.jsonl
"""
import json
from collections import Counter

from comum import DADOS, RAIZ, ler_jsonl

SELECAO = RAIZ / "config" / "selecao_80.json"
SAIDA = DADOS / "geracoes" / "questoes_80.jsonl"


def selecionar(registros, selecao):
    """Itens de `registros` cujos ids estão na seleção, na ordem dela. Erra se a seleção não bate com a origem."""
    ids = selecao["item_ids"]
    if len(ids) != len(set(ids)):
        raise ValueError(f"ids repetidos na seleção: {[i for i, k in Counter(ids).items() if k > 1]}")
    if len(ids) != selecao["total"]:
        raise ValueError(f"a seleção tem {len(ids)} ids, mas declara total {selecao['total']}")
    por_id = {r["item_id"]: r for r in registros}
    faltando = [i for i in ids if i not in por_id]
    if faltando:
        raise ValueError(f"ids ausentes em {selecao['origem']}: {faltando}")
    escolhidos = [por_id[i] for i in ids]
    fora = [r["item_id"] for r in escolhidos if r["ano"] not in selecao["anos"]]
    if fora:
        raise ValueError(f"itens fora dos anos {selecao['anos']}: {fora}")
    return escolhidos


def main():
    selecao = json.loads(SELECAO.read_text(encoding="utf-8"))
    escolhidos = selecionar(ler_jsonl(DADOS / "geracoes" / selecao["origem"]), selecao)
    SAIDA.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in escolhidos), encoding="utf-8")
    celulas = Counter(f"{r['ano']} {r['habilidade']}" for r in escolhidos)
    print(f"gravado {SAIDA.relative_to(RAIZ)}: {len(escolhidos)} questões de {selecao['origem']}")
    for celula, k in sorted(celulas.items()):
        print(f"  {celula}: {k}")


if __name__ == "__main__":
    main()
