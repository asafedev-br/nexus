"""Gera o arquivo que alimenta a demonstração, rodando o motor de verdade."""

import json
import math
import random
import time
from dataclasses import asdict
from pathlib import Path

from .care import example
from .engine import Engine
from .health import summarize
from .model import Event, Sample
from .scenarios import TITLES, generate
from .store import Store


def build() -> dict:
    result = {}
    for name, title in TITLES.items():
        engine = Engine()
        frames = [engine.push(s) for s in generate(name)]
        for frame in frames:
            del frame["open"]
        result[name] = {"title": title, "frames": frames, "events": [asdict(e) for e in engine.events]}
    return result


def history(now: float) -> dict:
    """Uma semana fictícia, gravada num banco em memória e resumida pelo mesmo código do painel."""
    rng = random.Random(7)
    now -= now % 3600 + 60  # termina numa hora cheia, para a última coluna não sair pela metade
    store = Store()
    start = now - 6 * 86400
    # (dias atrás, hora, métrica, título)
    alerts = [(5, 15, "cpu", "Processador acima do normal"), (3, 11, "disco", "Disco enchendo"),
              (0, 1, "memoria", "Memória no limite"), (0, 2, "memoria", "Memória enchendo"),
              (0, 3, "cpu", "Processador acima do normal")]
    step = 60
    for i in range(int((now - start) / step) + 1):
        t = start + i * step
        hour = time.localtime(t).tm_hour
        if 3 < hour < 8 and now - t > 86400:
            continue  # o computador de exemplo passa a madrugada desligado
        busy = max(0.0, math.sin((hour - 7) / 24 * 2 * math.pi))
        today = now - t < 86400  # o último dia pesa mais: um programa foi segurando memória
        store.save(
            Sample(
                t,
                cpu=8 + 26 * busy + rng.uniform(-4, 4),
                memoria=44 + 10 * busy + (16 * (1 - (now - t) / 86400) if today else 0) + rng.uniform(-2, 2),
                disco=71 - 3 * (now - t) / (6 * 86400),
                temperatura=44 + 18 * busy + rng.uniform(-2, 2),
            ),
            [],
        )
    events = []
    for days, hours, metric, title in alerts:
        moment = now - days * 86400 - hours * 3600
        events.append(Event(metric, "desvio", moment, moment + 600, title, "", ""))
    store.save(Sample(now, 14, 61, 71, 49), events)
    return summarize(store.hours(), store.events())


def write(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(build(), ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    path.with_name("health.json").write_text(json.dumps(history(time.time()), ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    path.with_name("care.json").write_text(json.dumps(example(), ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
