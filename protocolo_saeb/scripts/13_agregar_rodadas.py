"""Agrega as rodadas de medição (10_deepeval_multijuiz.py --rodada N) por juiz: tempo e tokens.

Entrada: dados/avaliacao_auto/multijuiz_rodadas.jsonl. Saídas: resultados/rodadas.json e rodadas.md.

Principais (por juiz): média e desvio padrão (amostral, n-1) entre rodadas do total de segundos, de tokens de entrada
e de tokens de saída. Só entram rodadas completas (todos os pares questão × critério, tolerando até 5% sem resposta); as incompletas aparecem
na contagem, mas ficam fora das médias.
Secundárias (por juiz): taxa de saída válida (pares com resposta / pares esperados, em todas as rodadas), consistência
entre rodadas (% de pares com a mesma nota em todas as rodadas completas), AC1 de Gwet (aprovado/reprovado, nota >= 4)
com a referência gpt-oss:20b (média entre rodadas) e sondas de sanidade (multijuiz_sanidade.jsonl).
Com temperatura 0 e semente fixa, o desvio dos tokens tende a 0; o tempo é o indicador que varia.
Uso: python 13_agregar_rodadas.py [entrada.jsonl] [pasta_de_saida]   (só biblioteca padrão)
"""
import importlib.util
import json
import sys
from collections import defaultdict
from pathlib import Path
from statistics import mean, stdev

from comum import CRITERIOS, DADOS, LIMIAR, RAIZ, ler_jsonl, notas_do_juiz

_spec = importlib.util.spec_from_file_location("analisar", RAIZ / "scripts" / "05_analisar.py")
analisar = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(analisar)

ENTRADA = DADOS / "avaliacao_auto" / "multijuiz_rodadas.jsonl"
SANIDADE = DADOS / "avaliacao_auto" / "multijuiz_sanidade.jsonl"
QUESTOES_80 = DADOS / "geracoes" / "questoes_80.jsonl"
CONFIG = RAIZ / "config" / "juizes_multijuiz.json"
GEVAL = DADOS / "avaliacao_auto" / "geval.jsonl"
IDS_CRITERIOS = [c["id"] for c in CRITERIOS]
TOLERANCIA_FALHA = 0.05  # rodada com até 5% de pares sem resposta (timeout do juiz) ainda conta nas médias
META_RODADAS = 5  # o protocolo pede a média após 5 execuções do pipeline


def media_dp(valores):
    return {"media": round(mean(valores), 2), "dp": round(stdev(valores), 2) if len(valores) > 1 else None,
            "n_rodadas": len(valores)} if valores else None


def agregar(linhas, esperado, referencia, sondas, ordem):
    por = defaultdict(lambda: defaultdict(dict))  # rotulo -> rodada -> (item, criterio) -> linha
    segs = defaultdict(list)
    for r in linhas:
        por[r["rotulo"]][r["rodada"]][(r["item_id"], r["criterio"])] = r
        segs[r["rotulo"]].append(r.get("segundos") or 0)
    out = {}
    for rot in sorted(por, key=lambda x: (ordem.index(x) if x in ordem else 99, x)):
        rodadas = por[rot]
        completas = sorted(n for n, pares in rodadas.items() if len(pares) >= esperado * (1 - TOLERANCIA_FALHA))
        # rodadas que o laço já deixou para trás sem completar (par com falha): aparecem na tabela, não nas médias
        fechadas = sorted(n for n in rodadas if n not in completas and n < max(rodadas))
        mostrar = sorted(completas + fechadas)
        totais = {n: {k: sum(p.get(k, 0) for p in rodadas[n].values())
                      for k in ("segundos", "tokens_entrada", "tokens_saida")} for n in mostrar}
        ac1, ac1_por = [], {}
        for n in mostrar:
            chaves = [k for k in rodadas[n] if k in referencia]
            va = [rodadas[n][k]["nota_1a5"] >= LIMIAR for k in chaves]
            vb = [referencia[k] >= LIMIAR for k in chaves]
            v = (analisar.concordancia_binaria(va, vb) or {}).get("ac1")
            if v is not None:
                if n in completas:
                    ac1.append(v)
                ac1_por[n] = round(v, 3)
        aprov_por = {n: 100 * sum(p["nota_1a5"] >= LIMIAR for p in rodadas[n].values()) / len(rodadas[n]) for n in mostrar}
        aprov = [aprov_por[n] for n in completas]
        por_rodada = [{"rodada": n, **{k: totais[n][k] for k in ("segundos", "tokens_entrada", "tokens_saida")},
                       "aprovacao_pct": round(aprov_por[n], 2), "ac1": ac1_por.get(n),
                       "pares": len(rodadas[n]), "falhas": esperado - len(rodadas[n]), "incompleta": n not in completas} for n in mostrar]
        iguais = None
        if len(completas) > 1:
            chaves = set.intersection(*(set(rodadas[n]) for n in completas))
            iguais = round(sum(len({rodadas[n][k]["nota_1a5"] for n in completas}) == 1 for k in chaves) / len(chaves), 3)
        abertas = sorted(set(rodadas) - set(completas))
        out[rot] = {
            "andamento": {"rodada": abertas[-1], "feitos": len(rodadas[abertas[-1]]),
                          "seg_recente": round(mean(segs[rot][-60:]), 1)} if abertas else None,
            "meta_rodadas": META_RODADAS,
            "rodadas_completas": completas, "rodadas_incompletas": sorted(set(rodadas) - set(completas)),
            "por_rodada": por_rodada,  # completas (entram na média ± dp) e fechadas incompletas (só exibição)
            "segundos": media_dp([totais[n]["segundos"] for n in completas]),
            "tokens_entrada": media_dp([totais[n]["tokens_entrada"] for n in completas]),
            "tokens_saida": media_dp([totais[n]["tokens_saida"] for n in completas]),
            "saida_valida": round(sum(len(p) for p in rodadas.values()) / (esperado * len(rodadas)), 3),
            "consistencia_notas_entre_rodadas": iguais,
            "ac1_com_referencia": round(mean(ac1), 3) if ac1 else None,
            "ac1": media_dp(ac1),                  # média ± dp entre rodadas completas
            "aprovacao_pct": media_dp(aprov),      # % de pares com nota >= limiar, por rodada: média ± dp
            "sondas_passou": f"{sum(sondas[rot])}/{len(sondas[rot])}" if sondas.get(rot) else None}
    return out


def relatorio(out, esperado):
    def f(m, fmt="{:,.0f}"):
        if not m:
            return "–"
        dp = fmt.format(m["dp"]) if m["dp"] is not None else "–"
        return f"{fmt.format(m['media'])} ± {dp}"
    L = ["# Tempo, tokens e indicadores por juiz (média ± desvio padrão entre rodadas)", "",
         f"Cada rodada = todos os pares questão × critério ({esperado}). Só rodadas completas entram nas médias (rodada com até {TOLERANCIA_FALHA:.0%} de pares sem resposta por timeout conta como completa; "
         f"os pares sem resposta ficam fora do tempo e dos tokens, que por isso saem um pouco subestimados); "
         f"o desvio padrão é amostral (n-1) e só existe com 2 ou mais rodadas completas. Meta: {META_RODADAS} rodadas.", "",
         "| Juiz | Rodadas | Tempo (s) | Tokens de entrada | Tokens de saída | Aprovação (%) | AC1 c/ ref. | Saída válida | Notas iguais entre rodadas | Sondas |",
         "|---|---|---|---|---|---|---|---|---|---|"]
    for rot, d in out.items():
        inc = f" (+{len(d['rodadas_incompletas'])} incompleta)" if d["rodadas_incompletas"] else ""
        cons = f"{d['consistencia_notas_entre_rodadas']:.1%}" if d["consistencia_notas_entre_rodadas"] is not None else "–"
        L.append(f"| {rot} | {len(d['rodadas_completas'])}/{d['meta_rodadas']}{inc} | {f(d['segundos'])} | "
                 f"{f(d['tokens_entrada'])} | {f(d['tokens_saida'])} | {f(d['aprovacao_pct'], '{:.1f}')} | "
                 f"{f(d['ac1'], '{:.2f}')} | {d['saida_valida']:.1%} | {cons} | {d['sondas_passou'] or '–'} |")
    L += ["", "## Dado de cada rodada", "",
          "Os valores brutos que entram na média ± desvio padrão acima, uma linha por rodada completa.", "",
          "| Juiz | Rodada | Tempo (s) | Tokens de entrada | Tokens de saída | Aprovação (%) | AC1 c/ ref. | Pares sem resposta |", "|---|---|---|---|---|---|---|---|"]
    for rot, d in out.items():
        for r in d["por_rodada"]:
            ac = f"{r['ac1']:.2f}" if r["ac1"] is not None else "–"
            L.append(f"| {rot} | {r['rodada']} | {r['segundos']:,.0f} | {r['tokens_entrada']:,.0f} | "
                     f"{r['tokens_saida']:,.0f} | {r['aprovacao_pct']:.1f} | {ac} | {r['falhas']} |")
    return "\n".join(L) + "\n"


def ler_tolerante(caminho):
    """Como ler_jsonl, mas ignora linha truncada (o arquivo pode estar sendo escrito por uma rodada em andamento)."""
    linhas = []
    for l in Path(caminho).read_text(encoding="utf-8").splitlines():
        try:
            linhas.append(json.loads(l))
        except json.JSONDecodeError:
            pass
    return linhas


def calcular(entrada=ENTRADA):
    """Devolve (agregado por juiz, pares esperados por rodada), ou None se ainda não há rodadas."""
    if not Path(entrada).exists():
        return None
    questoes = ler_jsonl(QUESTOES_80)
    esperado = len(questoes) * len(IDS_CRITERIOS)
    ids = {r["item_id"] for r in questoes}
    referencia = {k: r["nota_1a5"] for k, r in notas_do_juiz(ler_jsonl(GEVAL)).items()
                  if k[0] in ids and k[1] in IDS_CRITERIOS}
    sondas = defaultdict(list)
    for r in ler_jsonl(SANIDADE):
        sondas[r["rotulo"]].append(r["passou"])
    ordem = [j["rotulo"] for j in json.loads(CONFIG.read_text(encoding="utf-8"))["juizes"]]
    return agregar(ler_tolerante(entrada), esperado, referencia, sondas, ordem), esperado


def main():
    entrada = Path(sys.argv[1]) if len(sys.argv) > 1 else ENTRADA
    saida = Path(sys.argv[2]) if len(sys.argv) > 2 else RAIZ / "resultados"
    resultado = calcular(entrada)
    if resultado is None:
        raise SystemExit(f"sem {entrada}: rode antes RODADAS=5 ./10_rodar_juizes.sh")
    out, esperado = resultado
    saida.mkdir(exist_ok=True)
    (saida / "rodadas.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    (saida / "rodadas.md").write_text(relatorio(out, esperado), encoding="utf-8")
    print(relatorio(out, esperado))


if __name__ == "__main__":
    main()
