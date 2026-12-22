"""Ranking dos juízes a partir de resultados/rodadas.json (saída de 13_agregar_rodadas.py) e PDF com a tabela.

Cada métrica vira nota de 0 a 1 por normalização min-max entre os juízes (1 = melhor; tempo e tokens de saída
são invertidos). A nota final é a soma ponderada. Três cenários de pesos mostram o quanto o ranking depende da escolha.
Não entram no ranking: tokens de entrada (mesmo prompt para todos; a diferença vem do tokenizador) e aprovação (mede
rigor do juiz, não qualidade). Uso: python 14_ranking_juizes.py [saida.pdf]  (só biblioteca padrão + google-chrome)
"""
import html
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
ENTRADA = RAIZ / "resultados" / "rodadas.json"

# critério: (rótulo, peso por cenário, maior_é_melhor)
CRITERIOS = {
    "ac1": ("Concordância com a referência (AC1)", True),
    "consistencia": ("Notas iguais entre rodadas", True),
    "sondas": ("Sondas de sanidade", True),
    "tempo": ("Tempo total", False),
    "tokens_saida": ("Tokens de saída", False),
    "valida": ("Saída válida", True),
}
CENARIOS = {
    "Base": {"ac1": .30, "consistencia": .15, "sondas": .15, "tempo": .20, "tokens_saida": .10, "valida": .10},
    "Qualidade primeiro": {"ac1": .45, "consistencia": .20, "sondas": .15, "tempo": .10, "tokens_saida": .05, "valida": .05},
    "Eficiência primeiro": {"ac1": .15, "consistencia": .10, "sondas": .05, "tempo": .35, "tokens_saida": .25, "valida": .10},
}


def valores(d):
    feitas, total = (int(x) for x in d["sondas_passou"].split("/"))
    return {"ac1": d["ac1"]["media"], "consistencia": d["consistencia_notas_entre_rodadas"], "sondas": feitas / total,
            "tempo": d["segundos"]["media"], "tokens_saida": d["tokens_saida"]["media"], "valida": d["saida_valida"]}


def pontuar(dados):
    v = {r: valores(d) for r, d in dados.items()}
    notas = {r: {} for r in v}
    for c, (_, maior) in CRITERIOS.items():
        xs = [v[r][c] for r in v]
        lo, hi = min(xs), max(xs)
        for r in v:
            n = 1.0 if hi == lo else (v[r][c] - lo) / (hi - lo)
            notas[r][c] = n if maior else 1 - n
    final = {nome: {r: sum(p[c] * notas[r][c] for c in p) for r in v} for nome, p in CENARIOS.items()}
    return v, notas, final


def posicoes(pontos):
    ordem = sorted(pontos, key=lambda r: -pontos[r])
    return {r: i + 1 for i, r in enumerate(ordem)}


def num(x, nd=0):
    return f"{x:,.{nd}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def tabela(cab, linhas):
    h = "".join(f"<th>{html.escape(c)}</th>" for c in cab)
    b = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in l) + "</tr>" for l in linhas)
    return f"<table><thead><tr>{h}</tr></thead><tbody>{b}</tbody></table>"


def justificativa(r, v, notas, pos, dados):
    todos = list(v)
    melhores = [CRITERIOS[c][0] for c in CRITERIOS if notas[r][c] >= .99]
    piores = [CRITERIOS[c][0] for c in CRITERIOS if notas[r][c] <= .01]
    partes = []
    if melhores:
        partes.append("melhor do grupo em " + ", ".join(melhores))
    if piores:
        partes.append("pior do grupo em " + ", ".join(piores))
    if not partes:
        partes.append("sem liderar nem ficar por último em nenhum critério")
    x = v[r]
    partes.append(f"AC1 {num(x['ac1'], 2)}, estabilidade {x['consistencia']:.1%}".replace(".", ",") +
                  f", {num(x['tempo'])} s, {num(x['tokens_saida'])} tokens de saída, sondas {dados[r]['sondas_passou']}")
    return "; ".join(partes) + "."


def gerar_html(dados, excluidos=()):
    v, notas, final = pontuar(dados)
    base = final["Base"]
    pos = {n: posicoes(p) for n, p in final.items()}
    ordem = sorted(base, key=lambda r: -base[r])
    cab = ["Juiz", "Rodadas", "Tempo (s)", "Tokens de entrada", "Tokens de saída", "Aprovação (%)", "AC1 c/ ref.",
           "Notas iguais entre rodadas", "Saída válida", "Sondas"]

    def mdp(m, nd=0):
        return f"{num(m['media'], nd)} ± {num(m['dp'], nd) if m['dp'] is not None else '–'}"
    t1 = tabela(cab, [[html.escape(r), f"{len(d['rodadas_completas'])}/{d['meta_rodadas']}", mdp(d["segundos"]),
                       mdp(d["tokens_entrada"]), mdp(d["tokens_saida"]), mdp(d["aprovacao_pct"], 1), mdp(d["ac1"], 2),
                       f"{d['consistencia_notas_entre_rodadas']:.1%}".replace(".", ","),
                       f"{d['saida_valida']:.1%}".replace(".", ","), d["sondas_passou"]] for r, d in dados.items()])
    t2 = tabela(["Critério", "Sentido"] + [f"Peso: {n}" for n in CENARIOS],
                [[CRITERIOS[c][0], "maior é melhor" if CRITERIOS[c][1] else "menor é melhor"] +
                 [f"{CENARIOS[n][c]:.0%}" for n in CENARIOS] for c in CRITERIOS])
    t3 = tabela(["#", "Juiz", "Nota (Base)"] + [f"Posição: {n}" for n in CENARIOS],
                [[pos["Base"][r], f"<b>{html.escape(r)}</b>", num(base[r], 3)] + [pos[n][r] for n in CENARIOS] for r in ordem])
    t4 = tabela(["Juiz"] + [CRITERIOS[c][0] for c in CRITERIOS],
                [[html.escape(r)] + [num(notas[r][c], 2) for c in CRITERIOS] for r in ordem])
    just = "".join(f"<p><b>{pos['Base'][r]}. {html.escape(r)}</b> — {html.escape(justificativa(r, v, notas, pos, dados))}</p>"
                   for r in ordem)
    faltas = {r: (sum(x["falhas"] for x in d["por_rodada"] if x["rodada"] in d["rodadas_completas"]),
                  sum(x["pares"] + x["falhas"] for x in d["por_rodada"] if x["rodada"] in d["rodadas_completas"]))
              for r, d in dados.items()}
    sem_resposta = "; ".join(f"{html.escape(r)}: {n} de {num(t)}" for r, (n, t) in faltas.items() if n) or "nenhum"
    fora = f" Fora desta tabela, por falta de dados: {html.escape(', '.join(excluidos))}." if excluidos else ""
    return f"""<!DOCTYPE html><html lang="pt-BR"><head><meta charset="utf-8"><title>Ranking dos juízes</title><style>
@page {{ size: A4 landscape; margin: 14mm; }}
body {{ font-family: "DejaVu Sans", Arial, sans-serif; font-size: 10px; color: #222; }}
h1 {{ font-size: 18px; margin: 0 0 4px; }} h2 {{ font-size: 13px; margin: 16px 0 6px; }}
table {{ border-collapse: collapse; width: 100%; margin-bottom: 6px; }}
th, td {{ border: 1px solid #bbb; padding: 3px 5px; text-align: right; }}
th {{ background: #eef1f5; }} td:first-child, th:first-child {{ text-align: left; }}
p {{ margin: 3px 0; line-height: 1.4; }} .nota {{ color: #555; }} .quebra {{ page-break-before: always; }}
</style></head><body>
<h1>Juízes do protocolo SAEB — métricas por 5 rodadas e ranking</h1>
<p class="nota">Cada rodada avalia as 80 questões × 6 critérios (480 pares). Valores: média ± desvio padrão (amostral) entre as 5 rodadas.
Temperatura 0, semente fixa: o desvio dos tokens de entrada tende a zero e o tempo é o que varia. Rodadas com até 5% de pares sem
resposta por timeout contam como completas; esses pares ficam fora de tempo e tokens ({sem_resposta}).
Fonte: resultados/rodadas.json.{fora}</p>
<h2>1. Métricas</h2>{t1}
<p class="nota">AC1 = concordância (Gwet, aprovado/reprovado com nota ≥ 4) com a referência gpt-oss:20b, não acerto absoluto. Notas iguais entre rodadas = % de pares com a mesma nota nas 5 rodadas.
Saída válida = pares com resposta ÷ pares esperados. Sondas = sondas de sanidade, rodada separada.</p>
<h2 class="quebra">2. Critérios e pesos do ranking</h2>{t2}
<p>Cada métrica vira nota de 0 a 1 por normalização min-max entre os {len(v)} juízes (1 = melhor; tempo e tokens de saída são invertidos); a nota final é a soma ponderada.
O cenário <b>Base</b> dá 60% à qualidade da nota (concordância, estabilidade, sondas), 30% ao custo (tempo, tokens de saída) e 10% à saída válida.
Os outros dois cenários mostram o quanto o ranking depende dessa escolha, que é uma decisão de valor e não um resultado dos dados.</p>
<p><b>Fora do ranking:</b> tokens de entrada (o prompt é o mesmo para todos; a diferença vem do tokenizador de cada modelo) e aprovação (mede se o juiz é brando ou rígido, não se está certo).</p>
<h2>3. Ranking</h2>{t3}
<p class="nota">Min-max exagera diferenças pequenas: com {len(v)} juízes, o melhor e o pior em cada critério ficam com 1 e 0 mesmo que a distância seja curta (ex.: saída válida, 99,6% a 100%). Posições vizinhas na nota base com diferença pequena não são distinções firmes.</p>
<h2 class="quebra">4. Justificativa por juiz (cenário Base)</h2>{just}
<h2>5. Nota por critério (0 a 1, já com tempo e tokens invertidos)</h2>{t4}
</body></html>"""


def main():
    saida = Path(sys.argv[1]) if len(sys.argv) > 1 else RAIZ / "resultados" / "ranking_juizes.pdf"
    dados = json.loads(ENTRADA.read_text(encoding="utf-8"))
    todos = list(dados)
    dados = {r: d for r, d in dados.items() if d["segundos"] and d["ac1"] and d["sondas_passou"]}
    excluidos = [r for r in todos if r not in dados]
    chrome = shutil.which("google-chrome") or shutil.which("chromium")
    if not chrome:
        raise SystemExit("precisa de google-chrome ou chromium para gerar o PDF")
    with tempfile.TemporaryDirectory() as tmp:
        pagina = Path(tmp) / "ranking.html"
        pagina.write_text(gerar_html(dados, excluidos), encoding="utf-8")
        subprocess.run([chrome, "--headless", "--disable-gpu", "--no-sandbox", f"--user-data-dir={tmp}/perfil",
                        "--no-pdf-header-footer", f"--print-to-pdf={saida}", pagina.as_uri()],
                       check=True, capture_output=True)
    v, notas, final = pontuar(dados)
    for n, p in final.items():
        print(n, ", ".join(f"{i + 1}.{r}" for i, r in enumerate(sorted(p, key=lambda r: -p[r]))))
    print("PDF:", saida)


if __name__ == "__main__":
    main()
