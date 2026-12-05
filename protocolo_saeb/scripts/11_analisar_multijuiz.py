"""Análise do G-Eval com vários juízes (~4B): genéricos × brasileiros, nas 80 questões finais.

Entradas: dados/avaliacao_auto/multijuiz.jsonl e multijuiz_sanidade.jsonl (10_deepeval_multijuiz.py) e, como
referência, as notas do gpt-oss:20b em geval.jsonl (versão saeb4). Saídas: resultados/multijuiz.json e .md.

Por juiz: sondas de sanidade, cobertura, tempo, taxa de aprovação (nota >= 4) por critério com IC de Wilson.
Concordância (aprovado/reprovado), por critério: AC1 de Gwet de cada juiz com a referência e entre todos os juízes.
Pares (mesmo modelo base, genérico × brasileiro): AC1 entre os dois e diferença na taxa de aprovação, com IC
bootstrap pareado por questão e p corrigido por Holm entre os critérios.
Só biblioteca padrão.
"""
import importlib.util
import json
from collections import defaultdict
from statistics import mean

from comum import CRITERIOS, DADOS, LIMIAR, RAIZ, ler_jsonl, notas_do_juiz

_spec = importlib.util.spec_from_file_location("analisar", RAIZ / "scripts" / "05_analisar.py")
analisar = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(analisar)

ENTRADA = DADOS / "avaliacao_auto" / "multijuiz.jsonl"
SANIDADE = DADOS / "avaliacao_auto" / "multijuiz_sanidade.jsonl"
QUESTOES_80 = DADOS / "geracoes" / "questoes_80.jsonl"
REFERENCIA = "gpt-oss-20b"
SAIDA = RAIZ / "resultados"
IDS_CRITERIOS = [c["id"] for c in CRITERIOS]


def carregar():
    ids = [r["item_id"] for r in ler_jsonl(QUESTOES_80)]
    notas = defaultdict(dict)  # rotulo -> {(item, criterio): nota_1a5}
    meta = {}
    segundos = defaultdict(list)
    for r in ler_jsonl(ENTRADA):
        notas[r["rotulo"]][(r["item_id"], r["criterio"])] = r["nota_1a5"]
        meta[r["rotulo"]] = {k: r[k] for k in ("juiz", "grupo", "par", "digest")}
        segundos[r["rotulo"]].append(r["segundos"])
    conjunto = set(ids)
    for (item, criterio), r in notas_do_juiz(ler_jsonl(DADOS / "avaliacao_auto" / "geval.jsonl")).items():
        if item in conjunto and criterio in IDS_CRITERIOS:
            notas[REFERENCIA][(item, criterio)] = r["nota_1a5"]
    meta[REFERENCIA] = {"juiz": "gpt-oss:20b", "grupo": "referencia", "par": None, "digest": None}
    sanidade = defaultdict(list)
    for r in ler_jsonl(SANIDADE):
        sanidade[r["rotulo"]].append(r["passou"])
    return ids, notas, meta, segundos, sanidade


def aprovado(notas, rotulo, item, criterio):
    n = notas[rotulo].get((item, criterio))
    return None if n is None else n >= LIMIAR


def vetores(notas, a, b, ids, criterio):
    pares = [(aprovado(notas, a, i, criterio), aprovado(notas, b, i, criterio)) for i in ids]
    pares = [p for p in pares if None not in p]
    return [p[0] for p in pares], [p[1] for p in pares]


def main():
    ids, notas, meta, segundos, sanidade = carregar()
    juizes = sorted((r for r in notas if r != REFERENCIA), key=lambda r: (meta[r]["par"] or "~", meta[r]["grupo"], r))
    out = {"n_questoes": len(ids), "limiar_aprovacao": LIMIAR, "referencia": REFERENCIA, "juizes": {}, "pares": {},
           "concordancia_todos": {}}

    for rot in juizes + [REFERENCIA]:
        por_criterio = {}
        for c in IDS_CRITERIOS:
            votos = [aprovado(notas, rot, i, c) for i in ids]
            votos = [v for v in votos if v is not None]
            sim = sum(votos)
            ref = vetores(notas, rot, REFERENCIA, ids, c) if rot != REFERENCIA else None
            por_criterio[c] = {
                "n": len(votos), "aprovacao": round(sim / len(votos), 3) if votos else None,
                "ic95": analisar.wilson(sim, len(votos)) if votos else None,
                "nota_media": round(mean(n for (i, cc), n in notas[rot].items() if cc == c), 2) if votos else None,
                "ac1_com_referencia": (analisar.concordancia_binaria(*ref) or {}).get("ac1") if ref else None}
        out["juizes"][rot] = {**meta[rot], "pares_avaliados": len(notas[rot]),
                              "sondas_passou": f"{sum(sanidade[rot])}/{len(sanidade[rot])}" if sanidade[rot] else None,
                              "segundos_medio": round(mean(segundos[rot]), 1) if segundos[rot] else None,
                              "criterios": por_criterio}

    for c in IDS_CRITERIOS:
        itens = [[v for v in (aprovado(notas, r, i, c) for r in juizes) if v is not None] for i in ids]
        out["concordancia_todos"][c] = analisar.ac1_multi(itens)

    grupos = defaultdict(dict)
    for r in juizes:
        if meta[r]["par"]:
            grupos[meta[r]["par"]][meta[r]["grupo"]] = r
    for par, g in sorted(grupos.items()):
        if not {"generico", "brasileiro"} <= set(g):
            continue
        gen, br = g["generico"], g["brasileiro"]
        res, pvals = {}, {}
        for c in IDS_CRITERIOS:
            comuns = [i for i in ids if aprovado(notas, gen, i, c) is not None and aprovado(notas, br, i, c) is not None]
            if not comuns:
                continue

            def dif(amostra, c=c):
                return (sum(aprovado(notas, br, i, c) for i in amostra) - sum(aprovado(notas, gen, i, c) for i in amostra)) / len(amostra)

            valores, ic = analisar.bootstrap(comuns, dif)
            pvals[c] = analisar.p_bootstrap(valores)
            res[c] = {"n": len(comuns), "ac1_entre_par": (analisar.concordancia_binaria(*vetores(notas, gen, br, comuns, c)) or {}).get("ac1"),
                      "dif_aprovacao_br_menos_gen": round(dif(comuns), 3), "ic95": ic, "p": pvals[c]}
        for c, p in analisar.holm({c: p for c, p in pvals.items() if p is not None}).items():
            res[c]["p_holm"] = p
        out["pares"][par] = {"generico": gen, "brasileiro": br, "criterios": res}

    SAIDA.mkdir(exist_ok=True)
    (SAIDA / "multijuiz.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    (SAIDA / "multijuiz.md").write_text(relatorio(out), encoding="utf-8")
    print(relatorio(out))


def pct(x):
    return "—" if x is None else f"{100 * x:.0f}%"


def relatorio(o):
    linhas = [f"# G-Eval com vários juízes ({o['n_questoes']} questões)", "",
              f"Aprovado = nota ≥ {o['limiar_aprovacao']}. Referência: {o['referencia']} (juiz do protocolo, não é de ~4B).", "",
              "## Juízes", "", "| Juiz | Grupo | Par | Sondas | Pares avaliados | s/chamada |", "|---|---|---|---|---|---|"]
    for r, j in o["juizes"].items():
        linhas.append(f"| {r} | {j['grupo']} | {j['par'] or '—'} | {j['sondas_passou'] or '—'} | {j['pares_avaliados']} | {j['segundos_medio'] or '—'} |")
    linhas += ["", "## Taxa de aprovação por critério", "",
               "| Juiz | " + " | ".join(IDS_CRITERIOS) + " |", "|---|" + "---|" * len(IDS_CRITERIOS)]
    for r, j in o["juizes"].items():
        linhas.append(f"| {r} | " + " | ".join(pct(j["criterios"][c]["aprovacao"]) for c in IDS_CRITERIOS) + " |")
    linhas += ["", "## AC1 de cada juiz com a referência", "",
               "| Juiz | " + " | ".join(IDS_CRITERIOS) + " |", "|---|" + "---|" * len(IDS_CRITERIOS)]
    for r, j in o["juizes"].items():
        if r != o["referencia"]:
            linhas.append(f"| {r} | " + " | ".join(str(j["criterios"][c]["ac1_com_referencia"] if j["criterios"][c]["ac1_com_referencia"] is not None else "—") for c in IDS_CRITERIOS) + " |")
    linhas += ["", "AC1 entre todos os juízes de ~4B: " + ", ".join(f"{c} {v}" for c, v in o["concordancia_todos"].items()), ""]
    for par, p in o["pares"].items():
        linhas += [f"## Par {par}: {p['generico']} × {p['brasileiro']}", "",
                   "| Critério | AC1 entre o par | Aprovação (brasileiro − genérico) | IC 95% | p (Holm) |", "|---|---|---|---|---|"]
        for c, v in p["criterios"].items():
            linhas.append(f"| {c} | {v['ac1_entre_par']} | {100 * v['dif_aprovacao_br_menos_gen']:+.0f} p.p. | "
                          f"{[round(100 * x) for x in v['ic95']] if v['ic95'] else '—'} | {v.get('p_holm', '—')} |")
        linhas.append("")
    return "\n".join(linhas)


if __name__ == "__main__":
    main()
