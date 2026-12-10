import json
from types import SimpleNamespace

import pytest

from conftest import carregar
from comum import CRITERIOS, DADOS, ler_jsonl

selecao = carregar("09b_selecionar_80.py")
multijuiz = carregar("10_deepeval_multijuiz.py")


def test_selecao_80_reproduz_o_arquivo_avaliado():
    cfg = json.loads(selecao.SELECAO.read_text(encoding="utf-8"))
    escolhidos = selecao.selecionar(ler_jsonl(DADOS / "geracoes" / cfg["origem"]), cfg)
    assert escolhidos == ler_jsonl(selecao.SAIDA)
    assert len(escolhidos) == 80 and {r["ano"] for r in escolhidos} == {"2º", "5º", "9º"}


@pytest.mark.parametrize("mudanca,erro", [({"item_ids": ["a", "a"], "total": 2}, "repetidos"),
                                          ({"item_ids": ["a"], "total": 2}, "declara total"),
                                          ({"item_ids": ["z"], "total": 1}, "ausentes"),
                                          ({"item_ids": ["b"], "total": 1}, "fora dos anos")])
def test_selecao_80_recusa_lista_inconsistente(mudanca, erro):
    registros = [{"item_id": "a", "ano": "2º"}, {"item_id": "b", "ano": "1º"}]
    with pytest.raises(ValueError, match=erro):
        selecao.selecionar(registros, {"origem": "x", "anos": ["2º"], **mudanca})


class JuizFalso(multijuiz.Gravador, multijuiz.DeepEvalBaseLLM):
    digest = "sha256:falso"

    def __init__(self, resposta):
        self.resposta = resposta

    def load_model(self):
        return self

    def get_model_name(self):
        return "falso"

    def generate(self, prompt, schema=None):
        self._anotar(prompt, self.resposta)
        return self.resposta if schema is None else schema.model_validate_json(self.resposta)

    async def a_generate(self, prompt, schema=None):
        return self.generate(prompt, schema)


def test_registra_prompt_e_resposta_bruta_de_cada_chamada(tmp_path):
    saida = tmp_path / "prompts.jsonl"
    a = SimpleNamespace(juiz_modelo="falso", rotulo="falso-4b", grupo="generico", par="x")
    juiz = JuizFalso('{"score": 8, "reason": "ok"}')
    criterio = CRITERIOS[0]
    metrica = multijuiz.montar_metrica(criterio, juiz)
    metrica.measure(multijuiz.LLMTestCase(input="Ano: 5º ano.", actual_output="Enunciado: QUESTAO-TESTE"))
    multijuiz.gravar_chamadas(saida, a, juiz, criterio["id"], item_id="5-H03-01")
    linhas = ler_jsonl(saida)
    assert len(linhas) == 1
    assert linhas[0]["rotulo"] == "falso-4b" and linhas[0]["item_id"] == "5-H03-01" and linhas[0]["criterio"] == criterio["id"]
    assert "QUESTAO-TESTE" in linhas[0]["prompt"] and criterio["passos_geval"][0] in linhas[0]["prompt"]
    assert linhas[0]["resposta_bruta"] == '{"score": 8, "reason": "ok"}' and linhas[0]["chamada"] == 1
    assert juiz.descarregar() == []


def test_registra_a_chamada_mesmo_quando_a_resposta_e_invalida(tmp_path):
    saida = tmp_path / "prompts.jsonl"
    a = SimpleNamespace(juiz_modelo="falso", rotulo="falso-4b", grupo="generico", par="x")
    juiz = JuizFalso("isto não é JSON")
    metrica = multijuiz.montar_metrica(CRITERIOS[0], juiz)
    with pytest.raises(Exception):
        try:
            metrica.measure(multijuiz.LLMTestCase(input="x", actual_output="y"))
        finally:
            multijuiz.gravar_chamadas(saida, a, juiz, CRITERIOS[0]["id"], sonda="boa")
    assert ler_jsonl(saida) and all(l["resposta_bruta"] == "isto não é JSON" for l in ler_jsonl(saida))


tabelas = carregar("11b_tabelas_protocolo.py")


def test_config_de_juizes_e_valido():
    cfg = json.loads(tabelas.JUIZES.read_text(encoding="utf-8"))
    juizes = cfg["juizes"]
    rotulos = [j["rotulo"] for j in juizes]
    assert len(rotulos) == len(set(rotulos))
    for j in juizes:
        assert {"rotulo", "modelo", "grupo", "par", "familia", "camada", "preparo"} <= set(j), j
        assert j["grupo"] in ("generico", "brasileiro") and j["rotulo"] and j["modelo"]
        assert "lora" not in j["modelo"].lower(), "o juiz nunca pode ser o gerador (Qwen3-4B + LoRA)"
        assert "|" not in "".join(str(v) for v in j.values() if v), "10_rodar_juizes.sh separa os campos com |"
    assert {"generico", "brasileiro"} <= {j["grupo"] for j in juizes}


def test_alvo_de_preparo_existe_no_makefile():
    makefile = (tabelas.RAIZ / "Makefile").read_text(encoding="utf-8")
    for j in json.loads(tabelas.JUIZES.read_text(encoding="utf-8"))["juizes"]:
        if j["preparo"]:
            assert f"\n{j['preparo']}:" in makefile, j["preparo"]


def test_tabelas_do_protocolo_em_dia_e_com_juiz_novo():
    juizes = json.loads(tabelas.JUIZES.read_text(encoding="utf-8"))["juizes"]
    sanidade = ler_jsonl(tabelas.SANIDADE)
    texto = tabelas.PROTOCOLO.read_text(encoding="utf-8")
    regerado = tabelas.substituir(tabelas.substituir(texto, "juizes", tabelas.tabela_juizes(juizes)),
                                  "sondas", tabelas.tabela_sondas(juizes, sanidade))
    assert regerado == texto, "rode 11b_tabelas_protocolo.py"
    novo = {"rotulo": "novo-4b", "modelo": "x:4b", "grupo": "brasileiro", "par": None, "familia": "y", "camada": "4b", "preparo": None}
    assert any("novo-4b" in l and "ainda não rodou" in l for l in tabelas.tabela_sondas(juizes + [novo], sanidade))
    assert any(l.startswith("| novo-4b | `x:4b` | 4b | brasileiro | — |") for l in tabelas.tabela_juizes([novo]))


def test_painel_informa_a_camada_de_cada_juiz():
    painel = carregar("12_painel.py")
    config = json.loads(painel.CONFIG_JUIZES.read_text(encoding="utf-8"))["juizes"]
    assert {j["rotulo"]: j["camada"] for j in painel.montar()["juizes"]} == {j["rotulo"]: j["camada"] for j in config}
