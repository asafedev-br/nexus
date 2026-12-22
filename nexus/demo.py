"""Gera o arquivo que alimenta a demonstração, rodando o motor de verdade."""

import json
from dataclasses import asdict
from pathlib import Path

from .care import example
from .engine import Engine
from .scenarios import TITLES, generate


def build() -> dict:
    result = {}
    for name, title in TITLES.items():
        engine = Engine()
        frames = [engine.push(s) for s in generate(name)]
        for frame in frames:
            del frame["open"]
        result[name] = {"title": title, "frames": frames, "events": [asdict(e) for e in engine.events]}
    return result


def write(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(build(), ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    path.with_name("care.json").write_text(json.dumps(example(), ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
