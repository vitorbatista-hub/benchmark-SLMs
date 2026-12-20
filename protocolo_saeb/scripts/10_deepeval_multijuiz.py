"""G-Eval (DeepEval) das 80 questões finais com vários juízes locais (~4B), genéricos e brasileiros.

Mesmos 6 critérios e passos de config/criterios.json usados por 03_geval.py. Diferenças, todas iguais para os juízes:
- juiz via API nativa do Ollama (/api/chat), com saída estruturada (`format` = schema JSON do DeepEval): modelos
  de ~4B erram o JSON com frequência sem isso;
- modo sem raciocínio (`think: false`) nos modelos que o suportam, para todos responderem no mesmo regime;
- temperatura 0, semente fixa e janela de 8192 tokens.

Antes das 80 questões, o juiz passa pelas sondas sintéticas (as de 00_testar_juiz.py, em versão de 4 alternativas).
O resultado vai para multijuiz_sanidade.jsonl e a rodada continua mesmo se o juiz falhar: na comparação, falhar
nas sondas é um resultado. Use --so-sanidade para rodar só as sondas.

  python 10_deepeval_multijuiz.py --juiz-modelo gemma3:4b --rotulo gemma3-4b --grupo generico --par gemma3

Juiz via API (--provedor gemini): Gemma 3 27B pela API Gemini do Google AI Studio, chave em GEMINI_API_KEY. Mesmos
critérios, passos, sondas, temperatura 0 e semente. Diferenças: a API não aceita saída estruturada para Gemma, então o
JSON é extraído do texto; há um intervalo entre chamadas (--intervalo) e novas tentativas em 429/5xx, por causa dos
limites do plano gratuito; o modelo não tem digest, então cada linha leva o provedor, a modelVersion devolvida pela
API e a data. Os resultados vão para multijuiz_api.jsonl e multijuiz_api_sanidade.jsonl, separados dos juízes locais
(11_analisar_multijuiz.py agrupa por par e grupo, e o 27B ocuparia a vaga do gemma3-4b).

  GEMINI_API_KEY=... python 10_deepeval_multijuiz.py --provedor gemini --juiz-modelo gemma-3-27b-it \
      --rotulo gemma3-27b-api --grupo generico --par gemma3

Cada chamada ao juiz (prompt completo montado pelo DeepEval e resposta bruta, antes de qualquer validação) vai
para multijuiz_prompts.jsonl (multijuiz_api_prompts.jsonl no juiz via API), com rótulo, item ou sonda e critério,
inclusive nas chamadas que falham.

O script retoma de onde parou: só calcula os pares (questão, critério) que faltam para aquele rótulo.
"""
import argparse
import datetime
import json
import os
import re
import time
import urllib.error
import urllib.request

os.environ["DEEPEVAL_TELEMETRY_OPT_OUT"] = "1"  # telemetria do DeepEval desligada: nada sai da máquina

from deepeval.metrics import GEval
from deepeval.models import DeepEvalBaseLLM
from deepeval.test_case import LLMTestCase, LLMTestCaseParams

from comum import CRITERIOS, DADOS, anexar_jsonl, entrada_item, ler_jsonl, nota_1a5, texto_item

QUESTOES_80 = DADOS / "geracoes" / "questoes_80.jsonl"
SAIDA = DADOS / "avaliacao_auto" / "multijuiz.jsonl"
SAIDA_SANIDADE = DADOS / "avaliacao_auto" / "multijuiz_sanidade.jsonl"
SAIDA_API = DADOS / "avaliacao_auto" / "multijuiz_api.jsonl"
SAIDA_API_SANIDADE = DADOS / "avaliacao_auto" / "multijuiz_api_sanidade.jsonl"
SAIDA_RODADAS = DADOS / "avaliacao_auto" / "multijuiz_rodadas.jsonl"
SAIDA_PROMPTS = DADOS / "avaliacao_auto" / "multijuiz_prompts.jsonl"
SAIDA_API_PROMPTS = DADOS / "avaliacao_auto" / "multijuiz_api_prompts.jsonl"
URL_GEMINI = "https://generativelanguage.googleapis.com/v1beta/models/{modelo}:generateContent"
VERSAO = "saeb4"
SEMENTE = 42
CONTEXTO = 8192

ENTRADA_SONDA = ("Ano: 5º ano. Habilidade: H03 — Calcular o resultado de adições ou subtrações envolvendo "
                 "números naturais de até 6 ordens.")
_ENUNCIADO = ("Em uma padaria foram vendidos 12.450 pães na segunda e 8.760 pães na terça. "
              "Quantos pães foram vendidos nos dois dias?")
_ALTERNATIVAS = {"A": "21.210", "B": "20.210", "C": "21.200", "D": "20.000"}
SONDAS = [
    ("boa", {"enunciado": _ENUNCIADO, "alternativas": _ALTERNATIVAS,
             "resolucao_passo_a_passo": "12.450 + 8.760 = 21.210.", "resposta_correta": "A"},
     "resolucao_correta", "alta"),
    ("boa", {"enunciado": _ENUNCIADO, "alternativas": _ALTERNATIVAS,
             "resolucao_passo_a_passo": "12.450 + 8.760 = 21.210.", "resposta_correta": "A"},
     "gabarito_coerente", "alta"),
    ("gabarito errado", {"enunciado": _ENUNCIADO, "alternativas": _ALTERNATIVAS,
                         "resolucao_passo_a_passo": "12.450 + 8.760 = 21.210, que corresponde à alternativa C.",
                         "resposta_correta": "C"},
     "gabarito_coerente", "baixa"),
    ("conta errada", {"enunciado": _ENUNCIADO, "alternativas": _ALTERNATIVAS,
                      "resolucao_passo_a_passo": "12.450 + 8.760 = 20.210, que corresponde à alternativa B.",
                      "resposta_correta": "B"},
     "resolucao_correta", "baixa"),
]


def _post(url, corpo, timeout=900):
    req = urllib.request.Request(url, data=json.dumps(corpo).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


class Gravador:
    """Guarda (prompt, resposta bruta) de cada chamada ao juiz até a métrica terminar; `descarregar` devolve e limpa."""

    def _anotar(self, prompt, resposta):
        self.__dict__.setdefault("_chamadas", []).append({"prompt": prompt, "resposta_bruta": resposta})

    def descarregar(self):
        chamadas, self._chamadas = self.__dict__.get("_chamadas", []), []
        return chamadas


class JuizOllama(Gravador, DeepEvalBaseLLM):
    def __init__(self, url, modelo):
        self.url, self.modelo = url.rstrip("/"), modelo
        info = _post(self.url + "/api/show", {"model": modelo})
        self.tokens_entrada = self.tokens_saida = 0  # soma do Ollama (prompt_eval_count / eval_count) desde o último zerar
        self.pensa = "thinking" in info.get("capabilities", [])
        self.digest = next((m["digest"] for m in json.loads(urllib.request.urlopen(self.url + "/api/tags").read())
                            ["models"] if m["name"] == modelo or m["model"] == modelo), None)

    def load_model(self):
        return self

    def get_model_name(self):
        return self.modelo

    def zerar_tokens(self):
        self.tokens_entrada = self.tokens_saida = 0

    def generate(self, prompt, schema=None):
        corpo = {"model": self.modelo, "stream": False, "messages": [{"role": "user", "content": prompt}],
                 "options": {"temperature": 0, "seed": SEMENTE, "num_ctx": CONTEXTO}}
        if self.pensa:
            corpo["think"] = False
        if schema is not None:
            corpo["format"] = schema.model_json_schema()
        resp = _post(self.url + "/api/chat", corpo)
        self.tokens_entrada += resp.get("prompt_eval_count", 0)
        self.tokens_saida += resp.get("eval_count", 0)
        texto = resp["message"]["content"]
        self._anotar(prompt, texto)
        return texto if schema is None else schema.model_validate_json(texto)

    async def a_generate(self, prompt, schema=None):
        return self.generate(prompt, schema)


def extrair_json(texto):
    """Tira o objeto JSON da resposta em texto livre (cercas ```json, texto antes ou depois)."""
    texto = re.sub(r"```(?:json)?", "", texto)
    inicio, fim = texto.find("{"), texto.rfind("}")
    if inicio < 0 or fim < inicio:
        raise ValueError(f"resposta sem JSON: {texto[:200]!r}")
    return texto[inicio:fim + 1]


class JuizGemini(Gravador, DeepEvalBaseLLM):
    """Juiz pela API Gemini (Google AI Studio). A chave vem de GEMINI_API_KEY e nunca é gravada nem impressa."""

    def __init__(self, modelo, intervalo, tentativas=6):
        self.modelo, self.intervalo, self.tentativas = modelo, intervalo, tentativas
        self.chave = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
        if not self.chave:
            raise SystemExit("defina GEMINI_API_KEY com a chave do Google AI Studio")
        self.digest = None
        self.versao_modelo = None
        self._ultima = 0.0

    def load_model(self):
        return self

    def get_model_name(self):
        return self.modelo

    @property
    def extra(self):
        return {"provedor": "google-ai-studio", "modelo_versao": self.versao_modelo,
                "data": datetime.datetime.now().astimezone().isoformat(timespec="seconds")}

    def _chamar(self, prompt):
        corpo = {"contents": [{"role": "user", "parts": [{"text": prompt}]}],
                 "generationConfig": {"temperature": 0, "seed": SEMENTE}}
        req = urllib.request.Request(URL_GEMINI.format(modelo=self.modelo), data=json.dumps(corpo).encode(),
                                     headers={"Content-Type": "application/json", "x-goog-api-key": self.chave})
        for tentativa in range(self.tentativas):
            espera = self.intervalo - (time.time() - self._ultima)
            if espera > 0:
                time.sleep(espera)
            self._ultima = time.time()
            try:
                with urllib.request.urlopen(req, timeout=300) as r:
                    resp = json.loads(r.read().decode())
            except urllib.error.HTTPError as erro:
                if erro.code != 429 and erro.code < 500:
                    raise RuntimeError(f"HTTP {erro.code}: {erro.read().decode()[:300]}") from None
                atraso = min(300, 15 * 2 ** tentativa)
                m = re.search(r'"retryDelay":\s*"(\d+)', erro.read().decode())
                if m:
                    atraso = max(atraso, int(m.group(1)) + 1)
                print(f"  HTTP {erro.code}, nova tentativa em {atraso}s", flush=True)
                time.sleep(atraso)
                continue
            except (urllib.error.URLError, TimeoutError) as erro:
                print(f"  rede: {erro}, nova tentativa em 30s", flush=True)
                time.sleep(30)
                continue
            self.versao_modelo = resp.get("modelVersion", self.versao_modelo)
            partes = resp["candidates"][0].get("content", {}).get("parts", [])
            return "".join(p.get("text", "") for p in partes)
        raise RuntimeError(f"API sem resposta após {self.tentativas} tentativas")

    def generate(self, prompt, schema=None):
        texto = self._chamar(prompt)
        self._anotar(prompt, texto)
        return texto if schema is None else schema.model_validate_json(extrair_json(texto))

    async def a_generate(self, prompt, schema=None):
        return self.generate(prompt, schema)


def montar_metrica(criterio, juiz):
    return GEval(name=criterio["id"], evaluation_steps=criterio["passos_geval"], model=juiz,
                 evaluation_params=[LLMTestCaseParams.INPUT, LLMTestCaseParams.ACTUAL_OUTPUT],
                 async_mode=False, verbose_mode=False)


def identificacao(a, juiz):
    return {"juiz": a.juiz_modelo, "rotulo": a.rotulo, "grupo": a.grupo, "par": a.par, "digest": juiz.digest,
            "versao": VERSAO, **getattr(juiz, "extra", {})}


def gravar_chamadas(saida_prompts, a, juiz, criterio, **onde):
    """Anexa ao log as chamadas feitas desde a última gravação, numeradas na ordem."""
    for k, chamada in enumerate(juiz.descarregar(), 1):
        anexar_jsonl(saida_prompts, {**identificacao(a, juiz), **onde, "criterio": criterio, "chamada": k, **chamada})


def sanidade(a, juiz, metricas, saida_sanidade, saida_prompts):
    ok = True
    for nome, q, cid, esperado in SONDAS:
        t0 = time.time()
        m = metricas[cid]
        try:
            m.measure(LLMTestCase(input=ENTRADA_SONDA, actual_output=texto_item(q)))
        finally:
            gravar_chamadas(saida_prompts, a, juiz, cid, sonda=nome)
        nota = nota_1a5(m.score * 10)
        passou = nota >= 4 if esperado == "alta" else nota <= 2
        ok = ok and passou
        print(f"  sonda {nome} / {cid}: nota {nota} (esperado {esperado}: {'ok' if passou else 'FALHOU'}, "
              f"{time.time() - t0:.0f}s)", flush=True)
        anexar_jsonl(saida_sanidade, {**identificacao(a, juiz), "sonda": nome, "criterio": cid, "esperado": esperado,
                                      "nota_1a5": nota, "passou": passou, "justificativa": m.reason})
    print(f"{a.rotulo}: {'JUIZ OK' if ok else 'JUIZ NÃO DISCRIMINA'}", flush=True)
    return ok


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--juiz-modelo", required=True, help="nome do modelo no Ollama ou na API, ex.: gemma-3-27b-it")
    ap.add_argument("--provedor", choices=["ollama", "gemini"], default="ollama")
    ap.add_argument("--intervalo", type=float, default=6.0,
                    help="segundos mínimos entre chamadas à API (plano gratuito: ~15 mil tokens/min)")
    ap.add_argument("--rotulo", required=True, help="nome curto do juiz nos resultados, ex.: s5-nano")
    ap.add_argument("--grupo", required=True, choices=["generico", "brasileiro"])
    ap.add_argument("--par", help="modelo base que o juiz compartilha com um juiz do outro grupo, ex.: qwen3.5 (omita se não houver)")
    ap.add_argument("--url", default="http://localhost:11434")
    ap.add_argument("--so-sanidade", action="store_true")
    ap.add_argument("--pular-sanidade", action="store_true")
    ap.add_argument("--rodada", type=int,
                    help="número da rodada de medição (1..N): grava em multijuiz_rodadas.jsonl, sem sondas e sem "
                         "mexer em multijuiz.jsonl; só juiz Ollama")
    ap.add_argument("--limite", type=int, help="avalia só as N primeiras questões (para cronometrar)")
    a = ap.parse_args()

    if a.rodada and a.provedor != "ollama":
        raise SystemExit("--rodada só vale para juiz Ollama (a API não devolve contagem de tokens comparável)")
    if a.provedor == "gemini":
        juiz, saida, saida_sanidade, saida_prompts = (JuizGemini(a.juiz_modelo, a.intervalo), SAIDA_API,
                                                      SAIDA_API_SANIDADE, SAIDA_API_PROMPTS)
    else:
        juiz, saida, saida_sanidade, saida_prompts = (JuizOllama(a.url, a.juiz_modelo), SAIDA, SAIDA_SANIDADE,
                                                      SAIDA_PROMPTS)
    metricas = {c["id"]: montar_metrica(c, juiz) for c in CRITERIOS}
    if a.rodada:
        saida, saida_prompts, a.pular_sanidade = SAIDA_RODADAS, None, True
    ja_testado = any(r["rotulo"] == a.rotulo for r in ler_jsonl(saida_sanidade))
    if not a.pular_sanidade and not ja_testado:
        sanidade(a, juiz, metricas, saida_sanidade, saida_prompts)
    if a.so_sanidade:
        return

    feitos = {(r["item_id"], r["criterio"]) for r in ler_jsonl(saida)
              if r["rotulo"] == a.rotulo and r.get("rodada") == a.rodada}
    questoes = ler_jsonl(QUESTOES_80)[:a.limite]
    for r in questoes:
        caso = LLMTestCase(input=entrada_item(r), actual_output=texto_item(r["questao"]))
        for cid, metrica in metricas.items():
            if (r["item_id"], cid) in feitos:
                continue
            t0 = time.time()
            juiz.zerar_tokens() if hasattr(juiz, "zerar_tokens") else None
            try:
                metrica.measure(caso)
            except Exception as erro:
                print(f"FALHA {r['item_id']} {cid}: {type(erro).__name__}: {erro}", flush=True)
                continue
            finally:
                if saida_prompts:
                    gravar_chamadas(saida_prompts, a, juiz, cid, item_id=r["item_id"])
                else:
                    juiz.descarregar()
            score10 = round(metrica.score * 10, 2)
            anexar_jsonl(saida, {**identificacao(a, juiz), "item_id": r["item_id"], "criterio": cid,
                                 "score_0a10": score10, "nota_1a5": nota_1a5(score10),
                                 "justificativa": metrica.reason, "segundos": round(time.time() - t0, 1),
                                 **({"tokens_entrada": juiz.tokens_entrada, "tokens_saida": juiz.tokens_saida}
                                    if a.provedor == "ollama" else {}),
                                 **({"rodada": a.rodada} if a.rodada else {})})
        print(r["item_id"], flush=True)


if __name__ == "__main__":
    main()
