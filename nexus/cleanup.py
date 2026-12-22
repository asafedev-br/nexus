"""Limpeza de temporários: primeiro mostra, só apaga o que a pessoa escolher.

Regras: só dentro das pastas listadas aqui, só arquivos parados há mais de um dia,
sem seguir atalhos ou junções, e o que estiver em uso fica onde está.
"""

import os
import stat
import tempfile
import time
from collections.abc import Iterator
from pathlib import Path

MIN_AGE = 24 * 3600
REPARSE = 0x400  # junções e links do NTFS


def targets() -> dict[str, tuple[str, Path]]:
    found = {"usuario": ("Temporários do seu usuário", Path(tempfile.gettempdir()))}
    if root := os.environ.get("SystemRoot"):
        found["windows"] = ("Temporários do Windows", Path(root) / "Temp")
    if local := os.environ.get("LOCALAPPDATA"):
        found["despejos"] = ("Relatórios de travamento de programas", Path(local) / "CrashDumps")
    return found


def _is_link(info: os.stat_result) -> bool:
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info, "st_file_attributes", 0) & REPARSE)


def old_files(root: Path, now: float | None = None) -> Iterator[tuple[Path, int]]:
    limit = (now or time.time()) - MIN_AGE
    stack = [root]
    while stack:
        try:
            entries = list(os.scandir(stack.pop()))
        except OSError:
            continue
        for entry in entries:
            try:
                info = entry.stat(follow_symlinks=False)
            except OSError:
                continue
            if _is_link(info):
                continue
            if stat.S_ISDIR(info.st_mode):
                stack.append(Path(entry.path))
            elif max(info.st_mtime, info.st_ctime) < limit:
                yield Path(entry.path), info.st_size


def scan(places: dict | None = None) -> list[dict]:
    result = []
    for key, (label, root) in (places or targets()).items():
        sizes = [size for _, size in old_files(root)] if root.is_dir() else []
        result.append({"id": key, "label": label, "path": str(root), "files": len(sizes), "bytes": sum(sizes)})
    return result


def clean(ids: list[str], places: dict | None = None) -> dict:
    places = places or targets()
    removed = freed = kept = 0
    for key in ids:
        if key not in places or not places[key][1].is_dir():
            continue
        for path, size in old_files(places[key][1]):
            try:
                path.unlink()
            except OSError:  # em uso ou sem permissão
                kept += 1
            else:
                removed += 1
                freed += size
    return {"removed": removed, "bytes": freed, "kept": kept}
