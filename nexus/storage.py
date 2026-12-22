"""Raio-X do armazenamento: o que ocupa espaço em uma pasta. Só leitura."""

import heapq
import os
import stat
import time
from pathlib import Path

REPARSE = 0x400


def xray(root: Path, budget: float = 20.0, top: int = 12, clock=time.monotonic) -> dict:
    """Soma o tamanho de cada item da raiz e guarda os maiores arquivos.

    Para no limite de tempo e avisa que o resultado ficou parcial.
    """
    end = clock() + budget
    folders: dict[str, int] = {}
    biggest: list[tuple[int, str]] = []
    partial = False
    stack: list[tuple[str, str | None]] = [(str(root), None)]
    while stack:
        if clock() > end:
            partial = True
            break
        path, group = stack.pop()
        try:
            entries = list(os.scandir(path))
        except OSError:
            continue
        for entry in entries:
            try:
                info = entry.stat(follow_symlinks=False)
            except OSError:
                continue
            if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & REPARSE:
                continue
            key = group or entry.name
            if stat.S_ISDIR(info.st_mode):
                stack.append((entry.path, key))
                continue
            folders[key] = folders.get(key, 0) + info.st_size
            item = (info.st_size, entry.path)
            if len(biggest) < top:
                heapq.heappush(biggest, item)
            else:
                heapq.heappushpop(biggest, item)
    return {
        "root": str(root),
        "partial": partial,
        "total": sum(folders.values()),
        "folders": [{"name": n, "bytes": s} for n, s in sorted(folders.items(), key=lambda i: -i[1])[:top]],
        "files": [{"path": p, "bytes": s} for s, p in sorted(biggest, reverse=True)],
    }
