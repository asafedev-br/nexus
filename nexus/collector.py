"""Lê o computador com o psutil."""

import os
import time

import psutil

from .model import Process, Sample

IDLE = {"system idle process", "idle"}


class Collector:
    def __init__(self, top: int = 5):
        self.top = top
        self.cores = psutil.cpu_count() or 1
        self.disk = os.path.abspath(os.sep)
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

    @staticmethod
    def temperature() -> float | None:
        # O psutil não lê temperatura no Windows nem no macOS.
        read = getattr(psutil, "sensors_temperatures", None)
        values = [s.current for group in (read() if read else {}).values() for s in group if s.current]
        return max(values) if values else None

    def sample(self) -> Sample:
        return Sample(
            t=time.time(),
            cpu=psutil.cpu_percent(),
            memoria=psutil.virtual_memory().percent,
            disco=psutil.disk_usage(self.disk).percent,
            temperatura=self.temperature(),
            processes=self.processes(),
        )
