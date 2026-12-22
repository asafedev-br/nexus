"""Tipos que circulam entre o coletor, o detector e o painel."""

from dataclasses import dataclass, field

METRICS = ("cpu", "memoria", "disco")
NAMES = {"cpu": "Processador", "memoria": "Memória", "disco": "Disco"}


@dataclass(frozen=True)
class Process:
    name: str
    cpu: float  # % do processador inteiro
    memory: float  # % da memória total


@dataclass(frozen=True)
class Sample:
    t: float  # segundos
    cpu: float
    memoria: float
    disco: float
    temperatura: float | None = None
    processes: tuple[Process, ...] = field(default=())


@dataclass
class Event:
    metric: str
    kind: str  # "desvio", "limite" ou "tendencia"
    start: float
    end: float | None
    title: str
    explanation: str
    action: str
