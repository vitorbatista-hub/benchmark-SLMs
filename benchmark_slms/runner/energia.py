"""Medição de energia por chamada (CPU via RAPL, GPU via nvidia-smi) e conversão em carbono e água.

Segue a literatura de benchmarks de energia de inferência (TokenPowerBench, SLM-Bench, CEGI):
energia medida na fronteira do hardware, prefill e decode contabilizados separadamente,
coeficientes publicados só como fator de conversão (nunca como substituto da medição).

Fontes (cada uma pode estar indisponível; nunca se estima no lugar de medir):
  - CPU: contador RAPL ``package-0`` (/sys/class/powercap), exige leitura liberada
    (``sudo chmod -R a+r /sys/class/powercap/intel-rapl*/``). Cobre o pacote todo, não a máquina.
  - GPU: potência instantânea do ``nvidia-smi`` integrada no tempo (trapézio).

Fatores de conversão (padrão = os do artigo; sobrescreva por variável de ambiente):
  BENCHMARK_CO2_G_POR_KWH   (padrão 103.0)  intensidade de carbono da rede
  BENCHMARK_AGUA_L_POR_KWH  (padrão 5.4)    água por kWh (WUE no local + fora dele)
"""

from __future__ import annotations

import os
import shutil
import subprocess
import threading
import time
from pathlib import Path

RAPL_DIR = Path("/sys/class/powercap")
CO2_G_POR_KWH_PADRAO = 103.0
AGUA_L_POR_KWH_PADRAO = 5.4
J_POR_WH = 3600.0


def fatores_conversao() -> dict[str, float]:
    def _env(nome: str, padrao: float) -> float:
        try:
            return float(os.environ.get(nome, padrao))
        except ValueError:
            return padrao

    return {
        "co2_g_por_kwh": _env("BENCHMARK_CO2_G_POR_KWH", CO2_G_POR_KWH_PADRAO),
        "agua_l_por_kwh": _env("BENCHMARK_AGUA_L_POR_KWH", AGUA_L_POR_KWH_PADRAO),
    }


def converter(joules: float, fatores: dict[str, float] | None = None) -> dict[str, float]:
    """Energia em J → Wh, kWh, CO2 (g) e água (L)."""
    f = fatores or fatores_conversao()
    kwh = joules / J_POR_WH / 1000.0
    return {
        "wh": joules / J_POR_WH,
        "co2_g": kwh * f["co2_g_por_kwh"],
        "agua_l": kwh * f["agua_l_por_kwh"],
    }


class _ContadorRAPL:
    """Contador cumulativo do pacote (µJ), com tratamento de wraparound."""

    def __init__(self, base: Path = RAPL_DIR):
        self._arq: Path | None = None
        self._max_uj = 0
        self._ultimo = 0
        self._acum_uj = 0
        for d in sorted(base.glob("intel-rapl:*")):
            if d.name.count(":") != 1:  # só domínios de topo (package)
                continue
            try:
                if not (d / "name").read_text().startswith("package"):
                    continue
                self._ultimo = int((d / "energy_uj").read_text())
                self._max_uj = int((d / "max_energy_range_uj").read_text())
            except (OSError, ValueError):
                continue  # sem permissão ou formato inesperado
            self._arq = d / "energy_uj"
            break

    @property
    def disponivel(self) -> bool:
        return self._arq is not None

    def joules(self) -> float | None:
        if self._arq is None:
            return None
        try:
            atual = int(self._arq.read_text())
        except (OSError, ValueError):
            return None
        delta = atual - self._ultimo
        if delta < 0:
            delta += self._max_uj
        self._ultimo = atual
        self._acum_uj += delta
        return self._acum_uj / 1e6


class _ContadorGPU:
    """Integra a potência do nvidia-smi (amostragem contínua em processo filho)."""

    def __init__(self, intervalo_ms: int = 100):
        self._intervalo_ms = intervalo_ms
        self._proc: subprocess.Popen | None = None
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()
        self._joules = 0.0
        self._ultimo_t: float | None = None
        self._ultimo_w: float | None = None

    @staticmethod
    def existe() -> bool:
        return shutil.which("nvidia-smi") is not None

    def iniciar(self) -> bool:
        if self._proc is not None:
            return True
        if not self.existe():
            return False
        try:
            self._proc = subprocess.Popen(
                ["nvidia-smi", "--query-gpu=power.draw", "--format=csv,noheader,nounits",
                 "-lms", str(self._intervalo_ms)],
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
            )
        except OSError:
            return False
        self._thread = threading.Thread(target=self._ler, daemon=True)
        self._thread.start()
        return True

    def _ler(self) -> None:
        assert self._proc is not None and self._proc.stdout is not None
        for linha in self._proc.stdout:
            try:
                w = float(linha.strip().splitlines()[0])  # 1ª GPU
            except (ValueError, IndexError):
                continue
            t = time.monotonic()
            with self._lock:
                if self._ultimo_t is not None and self._ultimo_w is not None:
                    self._joules += (t - self._ultimo_t) * (w + self._ultimo_w) / 2.0
                self._ultimo_t, self._ultimo_w = t, w

    def parar(self) -> None:
        if self._proc is not None:
            self._proc.terminate()
            self._proc = None

    def joules(self) -> float | None:
        if self._proc is None:
            return None
        with self._lock:
            # estende a última amostra até agora (potência assumida constante)
            extra = 0.0
            if self._ultimo_t is not None and self._ultimo_w is not None:
                extra = (time.monotonic() - self._ultimo_t) * self._ultimo_w
            return self._joules + extra


class MedidorEnergia:
    """Leitura cumulativa de energia (J) por fonte. ``ler()`` → snapshot; subtrair dois snapshots."""

    def __init__(self, usar_gpu: bool | None = None, rapl_base: Path = RAPL_DIR):
        self._rapl = _ContadorRAPL(rapl_base)
        self._gpu = _ContadorGPU()
        self.usar_gpu = False
        self.potencia_ociosa_w: float | None = None
        self.configurar(usar_gpu)

    def configurar(self, usar_gpu: bool | None) -> None:
        """``usar_gpu``: None = automático (liga se houver nvidia-smi)."""
        quer = _ContadorGPU.existe() if usar_gpu is None else usar_gpu
        if quer and self._gpu.iniciar():
            self.usar_gpu = True
        else:
            self.usar_gpu = False
            self._gpu.parar()

    @property
    def fontes(self) -> list[str]:
        return (["cpu_rapl"] if self._rapl.disponivel else []) + (["gpu_nvidia_smi"] if self.usar_gpu else [])

    @property
    def disponivel(self) -> bool:
        return bool(self.fontes)

    def ler(self) -> dict[str, float | None]:
        return {"cpu": self._rapl.joules(), "gpu": self._gpu.joules() if self.usar_gpu else None}

    def calibrar_ocioso(self, segundos: float = 5.0) -> float | None:
        """Potência média (W) sem carga, para descontar do consumo da chamada (energia líquida)."""
        if not self.disponivel:
            return None
        a, t0 = self.ler(), time.monotonic()
        time.sleep(segundos)
        b, dt = self.ler(), time.monotonic() - t0
        self.potencia_ociosa_w = diferenca(a, b) / dt if dt > 0 else None
        return self.potencia_ociosa_w


def diferenca(antes: dict[str, float | None], depois: dict[str, float | None]) -> float:
    """Soma das fontes disponíveis nos dois snapshots (J)."""
    total = 0.0
    for k in ("cpu", "gpu"):
        if antes.get(k) is not None and depois.get(k) is not None:
            total += depois[k] - antes[k]
    return max(total, 0.0)


def diferenca_por_fonte(antes: dict[str, float | None], depois: dict[str, float | None]) -> dict[str, float | None]:
    return {
        k: (max(depois[k] - antes[k], 0.0) if antes.get(k) is not None and depois.get(k) is not None else None)
        for k in ("cpu", "gpu")
    }


_medidor: MedidorEnergia | None = None


def obter_medidor() -> MedidorEnergia:
    global _medidor
    if _medidor is None:
        _medidor = MedidorEnergia()
    return _medidor
