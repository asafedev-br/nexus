"""Diário do que o NEXUS mudou no computador, para a Central Desfazer."""

import json
import threading
import time
from pathlib import Path


LOCK = threading.RLock()


def path() -> Path:
    return Path.home() / ".nexus" / "mudancas.json"


def read(file: Path | None = None) -> list[dict]:
    file = file or path()
    try:
        return json.loads(file.read_text(encoding="utf-8"))
    except OSError:
        return []
    except ValueError:  # arquivo estragado: guarda de lado em vez de escrever por cima
        file.replace(file.with_suffix(".corrompido"))
        return []


def write(entries: list[dict], file: Path | None = None) -> None:
    file = file or path()
    file.parent.mkdir(parents=True, exist_ok=True)
    temp = file.with_suffix(".tmp")
    temp.write_text(json.dumps(entries, ensure_ascii=False), encoding="utf-8")
    temp.replace(file)


def add(kind: str, label: str, data: dict, file: Path | None = None) -> str:
    with LOCK:
        entries = read(file)
        stamp = time.time_ns()
        while any(e["id"] == str(stamp) for e in entries):
            stamp += 1
        entries.append({"id": str(stamp), "t": stamp / 1e9, "kind": kind, "label": label, "data": data})
        write(entries, file)
        return str(stamp)


def drop(ids: set[str], file: Path | None = None) -> None:
    with LOCK:
        write([e for e in read(file) if e["id"] not in ids], file)
