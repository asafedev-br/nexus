"""Cópias iguais do mesmo arquivo. A comparação é pelo conteúdo e nada vem marcado."""

import hashlib
import os
from pathlib import Path

from .winrun import ToolError

FOLDERS = ("Downloads", "Documents", "Pictures", "Videos", "Desktop", "Music")
SKIP = {"node_modules", ".git", ".venv", "venv", "__pycache__", "appdata"}
MIN_SIZE = 256 * 1024
MAX_FILES = 60_000


def walk(roots):
    seen = 0
    for root in roots:
        for folder, dirs, files in os.walk(root):
            dirs[:] = [d for d in dirs if d.lower() not in SKIP and not d.startswith(".")]
            for name in files:
                seen += 1
                if seen > MAX_FILES:
                    return
                yield Path(folder) / name


def digest(path: Path, limit: int | None = None) -> str:
    found = hashlib.blake2b()
    with path.open("rb") as handle:
        if limit:
            found.update(handle.read(limit))
        else:
            while block := handle.read(1 << 20):
                found.update(block)
    return found.hexdigest()


def _split(paths: list[Path], key) -> list[list[Path]]:
    groups: dict = {}
    for path in paths:
        try:
            groups.setdefault(key(path), []).append(path)
        except OSError:
            continue  # em uso ou sem permissão
    return [group for group in groups.values() if len(group) > 1]


def find(roots=None, minimum: int = MIN_SIZE) -> list[list[Path]]:
    roots = roots or [Path.home() / name for name in FOLDERS]
    by_size: dict[int, list[Path]] = {}
    seen: set[tuple[int, int]] = set()
    for path in walk(roots):
        try:
            info = path.stat()
        except OSError:
            continue
        # Atalhos, junções e links levam ao mesmo arquivo: conta uma vez só.
        if path.is_symlink() or (info.st_dev, info.st_ino) in seen:
            continue
        seen.add((info.st_dev, info.st_ino))
        # Arquivo só na nuvem (OneDrive) seria baixado ao ler: fica de fora.
        if info.st_size >= minimum and not getattr(info, "st_file_attributes", 0) & 0x400000:
            by_size.setdefault(info.st_size, []).append(path)
    groups = []
    for same in by_size.values():
        if len(same) < 2:
            continue
        for start in _split(same, lambda p: digest(p, 64 * 1024)):
            groups += _split(start, digest)
    return sorted(groups, key=lambda g: -g[0].stat().st_size * (len(g) - 1))


def recycle(path: Path) -> None:  # pragma: no cover  (usa o shell do Windows)
    """Manda para a Lixeira; nunca apaga de vez."""
    import ctypes
    from ctypes import wintypes

    class Operation(ctypes.Structure):
        _fields_ = [("hwnd", wintypes.HWND), ("wFunc", wintypes.UINT), ("pFrom", wintypes.LPCWSTR), ("pTo", wintypes.LPCWSTR),
                    ("fFlags", wintypes.WORD), ("aborted", wintypes.BOOL), ("mappings", ctypes.c_void_p), ("title", wintypes.LPCWSTR)]

    # 3: apagar. ALLOWUNDO | NOCONFIRMATION | SILENT | WANTNUKEWARNING (pergunta se não couber na Lixeira).
    operation = Operation(None, 3, f"{path}\0\0", None, 0x40 | 0x10 | 0x4 | 0x4000, False, None, None)
    if ctypes.windll.shell32.SHFileOperationW(ctypes.byref(operation)) or operation.aborted or path.exists():
        raise ToolError(f"não foi possível mandar {path.name} para a Lixeira")


def remove(chosen: list[str], groups: list[list[Path]], trash=recycle) -> int:
    """Só o que está na lista achada, e sempre sobrando pelo menos uma cópia."""
    picked = set(chosen)
    known = {str(p) for group in groups for p in group}
    if not picked <= known:
        raise ToolError("a lista mudou: procure de novo")
    for group in groups:
        if all(str(p) in picked for p in group):
            raise ToolError(f"deixe pelo menos uma cópia de {group[0].name}")
    removed = 0
    for group in groups:
        for path in group:
            if str(path) not in picked:
                continue
            keeper = next(p for p in group if str(p) not in picked)
            # Confere na hora: se algum mudou desde a busca, não são mais cópias.
            if not (path.exists() and keeper.exists() and not path.samefile(keeper) and digest(path) == digest(keeper)):
                raise ToolError(f"{path.name} mudou desde a busca: procure de novo")
            trash(path)
            removed += 1
    return removed
