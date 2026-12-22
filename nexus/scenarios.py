"""Dados inventados e reproduzíveis, para a demonstração e para os testes."""

import random

from .model import Process, Sample

STEP = 10  # segundos entre amostras
LENGTH = 360  # uma hora

TITLES = {
    "normal": "Uso normal, com picos curtos",
    "vazamento": "Vazamento de memória",
    "processo": "Programa preso no processador",
    "disco": "Disco enchendo",
}


def generate(name: str, seed: int = 7) -> list[Sample]:
    if name not in TITLES:
        raise ValueError(f"cenário desconhecido: {name}")
    rng = random.Random(seed)
    samples = []
    for i in range(LENGTH):
        cpu = 18 + rng.gauss(0, 3) + (35 if i % 70 in (40, 41) else 0)
        memory = 48 + rng.gauss(0, 0.6)
        disk = 71 + rng.gauss(0, 0.05)
        editor = Process("editor.exe", 6, 12)
        browser = Process("navegador.exe", 7, 21)
        extra = None
        if name == "vazamento" and i >= 120:
            memory += (i - 120) * 0.2
            extra = Process("sincronizador.exe", 4, min(80, 3 + (i - 120) * 0.2))
        if name == "processo" and 150 <= i < 270:
            cpu += 68
            extra = Process("conversor.exe", 66 + rng.gauss(0, 2), 4)
        if name == "disco" and i >= 100:
            disk += (i - 100) * 0.09
        processes = tuple(p for p in (browser, editor, extra) if p)
        clip = lambda v: max(0.0, min(100.0, v))
        samples.append(Sample(i * STEP, clip(cpu), clip(memory), clip(disk), None, processes))
    return samples
