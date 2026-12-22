"""Organiza a pasta Downloads por tipo. Move, nunca apaga, e sabe desfazer."""

import json
import shutil
import time
from pathlib import Path

MIN_AGE = 24 * 3600
GROUPS = {
    "Imagens": "png jpg jpeg gif webp bmp svg heic",
    "Documentos": "pdf doc docx xls xlsx ppt pptx odt txt md csv epub",
    "Instaladores": "exe msi msix appx",
    "Compactados": "zip rar 7z tar gz",
    "Videos": "mp4 mkv mov avi webm",
    "Audios": "mp3 wav flac ogg m4a",
}
KIND = {f".{ext}": group for group, exts in GROUPS.items() for ext in exts.split()}


def downloads() -> Path:
    return Path.home() / "Downloads"


def log_path() -> Path:
    return Path.home() / ".nexus" / "organizacao.json"


def plan(folder: Path | None = None, now: float | None = None) -> list[dict]:
    folder = folder or downloads()
    limit = (now or time.time()) - MIN_AGE
    moves = []
    if not folder.is_dir():
        return moves
    for path in sorted(folder.iterdir(), key=lambda p: p.name.lower()):
        group = KIND.get(path.suffix.lower())
        # Recentes ficam: a pessoa ainda pode estar usando.
        if not group or path.is_symlink() or not path.is_file():
            continue
        info = path.stat()
        # A data de criação conta: um download novo pode trazer a data antiga do servidor.
        if max(info.st_mtime, info.st_ctime) < limit:
            moves.append({"name": path.name, "group": group, "bytes": info.st_size})
    return moves


def _free_name(path: Path) -> Path:
    candidate, n = path, 2
    while candidate.exists():
        candidate = path.with_name(f"{path.stem} ({n}){path.suffix}")
        n += 1
    return candidate


def apply(folder: Path | None = None, log: Path | None = None) -> int:
    folder, log = folder or downloads(), log or log_path()
    history = json.loads(log.read_text(encoding="utf-8")) if log.exists() else []
    batch: list[list[str]] = []
    log.parent.mkdir(parents=True, exist_ok=True)
    for move in plan(folder):
        source = folder / move["name"]
        target = _free_name(folder / move["group"] / move["name"])
        try:
            target.parent.mkdir(exist_ok=True)
            shutil.move(source, target)
        except OSError:
            continue
        batch.append([str(source), str(target)])
        # Grava a cada passo: se algo parar no meio, ainda dá para desfazer.
        log.write_text(json.dumps([*history, batch], ensure_ascii=False), encoding="utf-8")
    return len(batch)


def undo(log: Path | None = None) -> int:
    log = log or log_path()
    history = json.loads(log.read_text(encoding="utf-8")) if log.exists() else []
    if not history:
        return 0
    back = 0
    for source, target in reversed(history.pop()):
        origin, moved = Path(source), Path(target)
        if moved.is_file() and not origin.exists():
            shutil.move(moved, origin)
            back += 1
    log.write_text(json.dumps(history, ensure_ascii=False), encoding="utf-8")
    return back


def can_undo(log: Path | None = None) -> bool:
    log = log or log_path()
    return log.exists() and bool(json.loads(log.read_text(encoding="utf-8")))
