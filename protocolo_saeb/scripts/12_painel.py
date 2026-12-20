"""Painel web local da rodada multijuiz: progresso, notas por critério, pares genérico × brasileiro, justificativas.

Só leitura: lê os .jsonl a cada requisição e não altera nada. Escuta apenas em 127.0.0.1 e não carrega nada da
internet (sem CDN): os dados não saem da máquina.

  python 12_painel.py              # http://127.0.0.1:8765
  python 12_painel.py --porta 9000
Rotas: /  (painel/index.html)  e  /api/dados  (JSON montado na hora). Nenhum outro arquivo é servido.
Só biblioteca padrão.
"""
import argparse
import importlib.util
import json
import re
import subprocess
from collections import defaultdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from comum import CRITERIOS, DADOS, LIMIAR, RAIZ, VERSAO, ler_jsonl, notas_do_juiz

PAGINA = RAIZ / "painel" / "index.html"
AUTO = DADOS / "avaliacao_auto"
MULTI = AUTO / "multijuiz.jsonl"
SANIDADE = AUTO / "multijuiz_sanidade.jsonl"
PROMPTS = AUTO / "multijuiz_prompts.jsonl"  # opcional: prompt completo + resposta bruta de cada chamada
GEVAL = AUTO / "geval.jsonl"
QUESTOES_80 = DADOS / "geracoes" / "questoes_80.jsonl"
LOG = RAIZ / "logs" / "multijuiz.log"
CONFIG_JUIZES = RAIZ / "config" / "juizes_multijuiz.json"
REFERENCIA = {"rotulo": "gpt-oss-20b", "juiz": "gpt-oss:20b", "grupo": "referencia", "par": None}


def rodadas():
    """Tempo, tokens e consistência por juiz (13_agregar_rodadas.py); None se ainda não há rodadas."""
    try:
        spec = importlib.util.spec_from_file_location("agregar_rodadas", Path(__file__).with_name("13_agregar_rodadas.py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        r = mod.calcular()
        return {"por_juiz": r[0], "esperado": r[1]} if r else None
    except Exception:  # o painel nunca deve cair por causa disso
        return None


def juizes_planejados():
    """Lista de juízes de config/juizes_multijuiz.json, na ordem: rótulo, modelo, grupo, par, camada."""
    if not CONFIG_JUIZES.exists():
        return []
    juizes = json.loads(CONFIG_JUIZES.read_text(encoding="utf-8"))["juizes"]
    return [{"rotulo": j["rotulo"], "juiz": j["modelo"], "grupo": j["grupo"], "par": j["par"],
             "camada": j["camada"]} for j in juizes]


def em_execucao():
    """Rótulo do juiz que 10_deepeval_multijuiz.py está avaliando agora (ou None)."""
    try:
        saida = subprocess.run(["pgrep", "-af", "10_deepeval_multijuiz.py"], capture_output=True, text=True,
                               timeout=5).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    m = re.search(r"--rotulo\s+(\S+)", saida)
    return m.group(1) if m else None


def cauda(caminho, n=15):
    if not caminho.exists():
        return []
    linhas = caminho.read_text(encoding="utf-8", errors="replace").splitlines()
    return [l for l in linhas if l.strip()][-n:]


def montar():
    questoes = ler_jsonl(QUESTOES_80)
    ids = {q["item_id"] for q in questoes}
    criterios_ids = {c["id"] for c in CRITERIOS}

    juizes = {j["rotulo"]: dict(j) for j in juizes_planejados()}
    notas = []
    for r in ler_jsonl(MULTI):
        juizes.setdefault(r["rotulo"], {"rotulo": r["rotulo"], "juiz": r["juiz"], "grupo": r["grupo"],
                                        "par": r["par"]})
        juizes[r["rotulo"]]["digest"] = r.get("digest")
        notas.append({"rotulo": r["rotulo"], "item_id": r["item_id"], "criterio": r["criterio"],
                      "nota": r["nota_1a5"], "score": r.get("score_0a10"), "just": r.get("justificativa", ""),
                      "seg": r.get("segundos"), "versao": r.get("versao")})
    # Referência: gpt-oss:20b, mesma versão (saeb4), restrita às 80 questões e aos critérios atuais.
    for (item, crit), r in notas_do_juiz(ler_jsonl(GEVAL)).items():
        if item in ids and crit in criterios_ids:
            notas.append({"rotulo": REFERENCIA["rotulo"], "item_id": item, "criterio": crit, "nota": r["nota_1a5"],
                          "score": r.get("score_0a10"), "just": r.get("justificativa", ""), "seg": None,
                          "versao": r.get("versao", "origem")})

    sondas = defaultdict(list)
    for r in ler_jsonl(SANIDADE):
        sondas[r["rotulo"]].append({"sonda": r["sonda"], "criterio": r["criterio"], "esperado": r["esperado"],
                                    "nota": r["nota_1a5"], "passou": r["passou"],
                                    "just": r.get("justificativa", "")})

    prompts = defaultdict(list)  # (rotulo|item|criterio) -> registros, só se o arquivo existir
    for r in ler_jsonl(PROMPTS):
        prompts[f'{r.get("rotulo")}|{r.get("item_id")}|{r.get("criterio")}'].append(
            {k: v for k, v in r.items() if k not in ("rotulo", "item_id", "criterio")})

    return {
        "versao": VERSAO,
        "limiar": LIMIAR,
        "esperado_por_juiz": len(questoes) * len(CRITERIOS),
        "rodando": em_execucao(),
        "referencia": REFERENCIA,
        "juizes": list(juizes.values()),
        "criterios": [{"id": c["id"], "nucleo": bool(c.get("nucleo")), "criterio_geval": c.get("criterio_geval"),
                       "passos": c.get("passos_geval", []), "pergunta_professor": c.get("pergunta_professor")}
                      for c in CRITERIOS],
        "questoes": [{"id": q["item_id"], "ano": q.get("ano"), "habilidade": q.get("habilidade"),
                      "codigo": q.get("codigo_matriz_saeb"), "descricao": q.get("descricao_habilidade"),
                      "dificuldade": q.get("dificuldade_pedida"), **{k: q["questao"].get(k) for k in
                      ("enunciado", "alternativas", "resposta_correta", "resolucao_passo_a_passo")}}
                     for q in questoes],
        "notas": notas,
        "sondas": sondas,
        "rodadas": rodadas(),
        "prompts": prompts,
        "tem_prompts": PROMPTS.exists(),
        "log": cauda(LOG),
    }


class Painel(BaseHTTPRequestHandler):
    def _enviar(self, corpo, tipo):
        self.send_response(200)
        self.send_header("Content-Type", tipo)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def do_GET(self):
        rota = self.path.split("?")[0]
        if rota in ("/", "/index.html"):
            self._enviar(PAGINA.read_bytes(), "text/html; charset=utf-8")
        elif rota == "/api/dados":
            self._enviar(json.dumps(montar(), ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")
        else:
            self.send_error(404)

    def log_message(self, *args):  # silencioso: o painel faz uma requisição a cada 30 s
        pass


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--porta", type=int, default=8765)
    a = ap.parse_args()
    servidor = ThreadingHTTPServer(("127.0.0.1", a.porta), Painel)
    print(f"Painel em http://127.0.0.1:{a.porta}  (Ctrl+C para parar)", flush=True)
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
