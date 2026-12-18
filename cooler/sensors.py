"""PC stats without admin rights: CPU/RAM via psutil, GPU via nvidia-smi (cached)."""
from __future__ import annotations

import subprocess
import time
from dataclasses import dataclass

import psutil

try:                              # in-process GPU reads (no process spawn); falls back to nvidia-smi
    import pynvml
except ImportError:
    pynvml = None

_NO_WINDOW = 0x08000000  # CREATE_NO_WINDOW


@dataclass
class Stats:
    cpu_pct: float = 0.0
    cpu_hot_core: float = 0.0
    ram_pct: float = 0.0
    ram_used_gb: float = 0.0
    ram_total_gb: float = 0.0
    gpu_pct: float | None = None
    gpu_temp: float | None = None
    gpu_watts: float | None = None
    vram_pct: float | None = None
    vram_used_gb: float | None = None
    vram_total_gb: float | None = None


class Sensors:
    def __init__(self) -> None:
        psutil.cpu_percent(percpu=True)  # prime the counters
        self._gpu: tuple[float, ...] | None = None
        self._gpu_at = 0.0
        self._nvml = None
        if pynvml is not None:
            try:
                pynvml.nvmlInit()
                self._nvml = pynvml.nvmlDeviceGetHandleByIndex(0)
            except Exception:
                self._nvml = None

    def _read_gpu_nvml(self) -> tuple[float, ...] | None:
        try:
            h = self._nvml
            util = pynvml.nvmlDeviceGetUtilizationRates(h).gpu
            temp = pynvml.nvmlDeviceGetTemperature(h, pynvml.NVML_TEMPERATURE_GPU)
            watts = pynvml.nvmlDeviceGetPowerUsage(h) / 1000
            mem = pynvml.nvmlDeviceGetMemoryInfo(h)
            return (float(util), float(temp), watts, mem.used / 2**20, mem.total / 2**20)
        except Exception:
            return None

    def _read_gpu(self) -> tuple[float, ...] | None:
        if time.monotonic() - self._gpu_at < 2.0:
            return self._gpu
        self._gpu_at = time.monotonic()
        if self._nvml is not None:
            self._gpu = self._read_gpu_nvml()
            if self._gpu is not None:
                return self._gpu
        try:
            out = subprocess.run(
                ["nvidia-smi", "--query-gpu=utilization.gpu,temperature.gpu,power.draw,memory.used,memory.total",
                 "--format=csv,noheader,nounits"],
                capture_output=True, text=True, timeout=4, creationflags=_NO_WINDOW,
            ).stdout.strip().splitlines()[0]
            u, t, w, mu, mt = (float(x) for x in out.split(","))
            self._gpu = (u, t, w, mu, mt)
        except Exception:
            self._gpu = None
        return self._gpu

    def read(self) -> Stats:
        cores = psutil.cpu_percent(percpu=True)
        vm = psutil.virtual_memory()
        s = Stats(
            cpu_pct=sum(cores) / len(cores) if cores else 0.0,
            cpu_hot_core=max(cores) if cores else 0.0,
            ram_pct=vm.percent, ram_used_gb=vm.used / 2**30, ram_total_gb=vm.total / 2**30,
        )
        g = self._read_gpu()
        if g:
            s.gpu_pct, s.gpu_temp, s.gpu_watts = g[0], g[1], g[2]
            s.vram_used_gb, s.vram_total_gb = g[3] / 1024, g[4] / 1024
            s.vram_pct = 100 * g[3] / g[4] if g[4] else None
        return s
