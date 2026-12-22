"""Lê o computador com o psutil."""

import os
import time

import psutil

from .model import Process, Sample
from .system import gpu

IDLE = {"system idle process", "idle"}


class Collector:
    def __init__(self, top: int = 5):
        self.top = top
        self.cores = psutil.cpu_count() or 1
        self.disk = os.path.abspath(os.sep)
        self._gpu: tuple[float, float | None] = (0.0, None)  # (quando li, temperatura)
        self._reads = 0
        self._processes: tuple[Process, ...] = ()
        # A primeira leitura de CPU do psutil é sempre zero.
        psutil.cpu_percent()
        for p in psutil.process_iter():
            self._safe(p.cpu_percent)

    @staticmethod
    def _safe(call):
        try:
            return call()
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            return None

    def processes(self) -> tuple[Process, ...]:
        totals: dict[str, list[float]] = {}  # um programa pode ter vários processos
        for p in psutil.process_iter(["name", "memory_percent"]):
            cpu = self._safe(p.cpu_percent)
            name = p.info["name"] or "?"
            if cpu is None or name.lower() in IDLE:
                continue
            total = totals.setdefault(name, [0.0, 0.0])
            total[0] += cpu / self.cores
            total[1] += p.info["memory_percent"] or 0.0
        found = [Process(name, round(c, 1), round(m, 1)) for name, (c, m) in totals.items()]
        by_cpu = sorted(found, key=lambda p: -p.cpu)[: self.top]
        by_memory = sorted(found, key=lambda p: -p.memory)[: self.top]
        return tuple(dict.fromkeys(by_cpu + by_memory))

    def temperature(self) -> float | None:
        read = getattr(psutil, "sensors_temperatures", None)
        values = [s.current for group in (read() if read else {}).values() for s in group if s.current]
        if values:
            return max(values)
        # No Windows o processador não expõe a temperatura sem driver; a placa de vídeo expõe.
        when, value = self._gpu
        if time.time() - when > 10:
            card = gpu()
            self._gpu = (time.time(), card["temperature"] if card else None)
        return self._gpu[1]

    def sample(self) -> Sample:
        # Listar todos os processos é o que mais pesa: o monitor não pode travar o PC que vigia.
        if self._reads % 3 == 0:
            self._processes = self.processes()
        self._reads += 1
        return Sample(
            t=time.time(),
            cpu=psutil.cpu_percent(),
            memoria=psutil.virtual_memory().percent,
            disco=psutil.disk_usage(self.disk).percent,
            temperatura=self.temperature(),
            processes=self._processes,
        )
