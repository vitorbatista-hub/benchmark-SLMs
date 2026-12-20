"""Medição de energia: RAPL (com wraparound), prefill/decode, conversão e agregação."""

from __future__ import annotations

from pathlib import Path

import pytest

from benchmark_slms.report.aggregate import _energia
from benchmark_slms.runner import energia as en
from benchmark_slms.runner.metricas import MetricasInferencia


def _rapl_falso(tmp_path: Path, uj: int, max_uj: int = 1_000_000) -> Path:
    d = tmp_path / "intel-rapl:0"
    d.mkdir()
    (d / "name").write_text("package-0\n")
    (d / "energy_uj").write_text(str(uj))
    (d / "max_energy_range_uj").write_text(str(max_uj))
    return d


def test_rapl_acumula_e_trata_wraparound(tmp_path: Path) -> None:
    d = _rapl_falso(tmp_path, 900_000)
    m = en.MedidorEnergia(usar_gpu=False, rapl_base=tmp_path)
    a = m.ler()
    (d / "energy_uj").write_text("100000")  # contador deu a volta: 900k → 1M → 100k = +200k µJ
    b = m.ler()
    assert en.diferenca(a, b) == pytest.approx(0.2)


def test_sem_permissao_nao_estima(tmp_path: Path) -> None:
    d = _rapl_falso(tmp_path, 0)
    (d / "energy_uj").chmod(0)
    m = en.MedidorEnergia(usar_gpu=False, rapl_base=tmp_path)
    if m.disponivel:  # rodando como root: leitura passa; nada a verificar
        pytest.skip("root ignora permissões")
    assert m.fontes == [] and m.ler() == {"cpu": None, "gpu": None}


def test_conversao_usa_fatores_do_ambiente(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BENCHMARK_CO2_G_POR_KWH", "200")
    monkeypatch.setenv("BENCHMARK_AGUA_L_POR_KWH", "10")
    c = en.converter(3_600_000)  # 1 kWh
    assert c == pytest.approx({"wh": 1000.0, "co2_g": 200.0, "agua_l": 10.0})


def test_metricas_separa_prefill_e_decode(tmp_path: Path) -> None:
    d = _rapl_falso(tmp_path, 0, max_uj=10**12)
    medidor = en.MedidorEnergia(usar_gpu=False, rapl_base=tmp_path)
    mi = MetricasInferencia()
    mi.medidor = medidor
    mi.iniciar_rodada()
    (d / "energy_uj").write_text(str(2_000_000))  # 2 J no prefill
    mi.marcar_primeiro_token()
    (d / "energy_uj").write_text(str(8_000_000))  # +6 J no decode
    mi.finalizar_rodada(tokens_saida=3)
    e = mi.energia
    assert e["energia_prefill_j"] == pytest.approx(2.0)
    assert e["energia_decode_j"] == pytest.approx(6.0)
    assert e["energia_total_j"] == pytest.approx(8.0)
    assert e["j_por_token_saida"] == pytest.approx(2.0)
    assert mi.to_inference_metrics().model_dump()["energia_total_j"] == pytest.approx(8.0)
    assert "energia" in mi.media_rodadas


def test_sem_medicao_campos_omitidos_na_serializacao() -> None:
    from benchmark_slms.core.contracts import InferenceMetrics

    dump = InferenceMetrics().model_dump()
    assert not [k for k in dump if k.startswith(("energia_", "co2_", "agua_", "j_por_"))]


def test_agregado_liga_energia_a_questoes_utilizaveis() -> None:
    pred = lambda j: {"metrics": {"energia_total_j": j, "co2_g": j / 3.6e6 * 103, "agua_l": j / 3.6e6 * 5.4,
                                   "j_por_token_saida": 1.0, "codigo_falha": "ok"}}
    ex = {"ambiente": {"energia": {"fontes": ["cpu_rapl"], "fatores_conversao": {}}},
          "tasks": {"cenario_b": {"predictions": [pred(1800), pred(1800)]}}}
    r = _energia([ex], {"numerador": 2})
    assert r["energia_total_wh"] == pytest.approx(1.0)
    assert r["wh_por_questao_utilizavel"] == pytest.approx(0.5)
    assert _energia([{"tasks": {}}], {"numerador": 0}) is None
