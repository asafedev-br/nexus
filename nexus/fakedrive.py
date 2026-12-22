"""Teste de pendrive, cartão ou SSD falsificado: o aparelho guarda o que promete?

Grava blocos numerados no espaço livre, lê de volta direto do aparelho (sem o cache
do Windows) e apaga tudo no fim. Um aparelho falso perde ou sobrescreve blocos
quando passa da capacidade real. Nesse caso ele pode estragar também os arquivos
que já estavam lá: por isso o aviso de fazer cópia antes.
"""

import ctypes
import errno
import hashlib
import mmap
import os
import re
import shutil
import tempfile
import threading
from pathlib import Path

BLOCK = 4 * 1024**2
SPARE = 64 * 1024**2  # folga para o sistema de arquivos
PER_FILE = 256  # 1 GB por arquivo: cabe em FAT32
CHECK_EVERY = 64  # a cada 256 MB, relê uma amostra do que já foi gravado
PREFIX = "NEXUS-teste-"
MARK = "nexus.marca"  # só apaga sobra que tenha a marca e nada além dos blocos


def pattern(index: int) -> bytes:
    """Conteúdo único e sem repetição: compressão não encolhe e um bloco não passa por outro."""
    return hashlib.shake_256(f"nexus-{index}".encode()).digest(BLOCK)


def read_raw(path: Path, offset: int) -> bytes:
    """Lê um bloco do aparelho, sem passar pelo cache do Windows."""
    if getattr(ctypes, "windll", None) is None:
        with path.open("rb") as file:
            file.seek(offset)
            return file.read(BLOCK)
    return _read_windows(path, offset)


def _read_windows(path: Path, offset: int) -> bytes:  # pragma: no cover (o CI roda em Linux)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateFileW.restype = ctypes.c_void_p
    handle = kernel32.CreateFileW(str(path), 0x80000000, 7, None, 3, 0x20000000, None)  # leitura sem buffer
    if handle == ctypes.c_void_p(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    buffer = mmap.mmap(-1, BLOCK)  # memória alinhada, exigência da leitura sem buffer
    view = (ctypes.c_char * BLOCK).from_buffer(buffer)
    try:
        read = ctypes.c_uint32()
        position = ctypes.c_longlong(offset)
        ok = kernel32.SetFilePointerEx(ctypes.c_void_p(handle), position, None, 0) and kernel32.ReadFile(
            ctypes.c_void_p(handle), view, BLOCK, ctypes.byref(read), None)
        if not ok:  # disco retirado ou setor ilegível: erro, não "dado trocado"
            raise ctypes.WinError(ctypes.get_last_error())
        return buffer[: read.value]
    finally:
        del view
        buffer.close()
        kernel32.CloseHandle(ctypes.c_void_p(handle))


def locate(folder: Path, index: int) -> tuple[Path, int]:
    return folder / f"{index // PER_FILE:05d}.bin", (index % PER_FILE) * BLOCK


def clear_leftovers(root: Path) -> None:
    """Apaga sobras de um teste interrompido, e só o que o próprio NEXUS criou."""
    for folder in Path(root).glob(PREFIX + "*"):
        try:
            names = [p.name for p in folder.iterdir()]
        except OSError:
            continue
        if MARK in names and all(n == MARK or re.fullmatch(r"\d{5}\.bin", n) for n in names):
            shutil.rmtree(folder, ignore_errors=True)


def test(root: Path, progress=lambda **_: None, cancel: threading.Event | None = None,
         read=read_raw, free: int | None = None) -> dict:
    """Devolve "ok": True passou, False dado trocado (falso), None não deu para concluir."""
    cancel = cancel or threading.Event()
    clear_leftovers(root)
    free = shutil.disk_usage(root).free if free is None else free
    blocks = max(0, free - SPARE) // BLOCK
    result = {"ok": True, "tested": 0, "planned": blocks * BLOCK, "cancelled": False, "leftover": None}
    folder = Path(tempfile.mkdtemp(prefix=PREFIX, dir=root))

    def intact(index: int) -> bool:
        return read(*locate(folder, index)) == pattern(index)

    written = 0
    try:
        (folder / MARK).touch()
        while written < blocks and not cancel.is_set():
            path, offset = locate(folder, written)
            try:
                with path.open("r+b" if offset else "wb") as file:
                    file.seek(offset)
                    file.write(pattern(written))
                    file.flush()
                    os.fsync(file.fileno())
            except OSError as error:
                if error.errno != errno.ENOSPC:
                    raise
                break  # outro programa ocupou espaço: confere o que já foi gravado
            written += 1
            progress(done=written * BLOCK, total=blocks * BLOCK, phase="gravando")
            if written % CHECK_EVERY == 0 or written == blocks:
                sample = {0, written // 4, written // 2, written * 3 // 4, written - 1}
                if not all(intact(i) for i in sample):
                    result["ok"] = False
                    break
        for index in range(written):
            if cancel.is_set():
                break
            if not intact(index):
                result["ok"] = False
                break
            result["tested"] += BLOCK
            progress(done=result["tested"], total=written * BLOCK, phase="conferindo")
    except OSError:
        # Disco retirado, antivírus, defeito: não é prova de falsificação.
        result["ok"] = None if result["ok"] else False
        result["tested"] = result["tested"] or written * BLOCK
    finally:
        shutil.rmtree(folder, ignore_errors=True)
        if folder.exists() or not Path(root).exists():  # disco retirado: não deu para apagar
            result["leftover"] = str(folder)
    result["cancelled"] = cancel.is_set() and result["ok"] is True
    return result


class Job:
    """Um teste por vez, em segundo plano, para a tela acompanhar."""

    def __init__(self, run=test):
        self.run = run
        self.cancel = threading.Event()
        self.thread: threading.Thread | None = None
        self.state: dict = {"running": False}

    def start(self, root: Path) -> None:
        if self.thread and self.thread.is_alive():
            raise ValueError("já há um teste em andamento")
        self.cancel.clear()
        self.state = {"running": True, "drive": str(root), "done": 0, "total": 0, "phase": "gravando"}

        def work() -> None:
            try:
                result = self.run(root, progress=self.state.update, cancel=self.cancel)
                self.state.update(running=False, result=result)
            except OSError:
                self.state.update(running=False, error="não deu para gravar neste disco")

        self.thread = threading.Thread(target=work, daemon=True)
        self.thread.start()
