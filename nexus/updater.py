"""Atualização do aplicativo instalado: baixa a versão nova e instala quando a janela fecha.

É a única conexão que o NEXUS faz sozinho: pergunta ao GitHub qual é a última versão,
sem enviar nada sobre o computador. O instalador só roda se o SHA-256 conferir com o
publicado na release.
"""

import hashlib
import json
import logging
import os
import subprocess
import sys
import urllib.request
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

LATEST = "https://api.github.com/repos/asafedev-br/nexus/releases/latest"
DOWNLOADS = "https://github.com/asafedev-br/nexus/releases/download/"
LIMIT = 200 * 1024 * 1024  # bem acima do tamanho do instalador
SILENT = ("/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CLOSEAPPLICATIONS")

log = logging.getLogger("nexus")


def current_version() -> str:
    try:
        return version("nexus-system-intelligence")
    except PackageNotFoundError:
        return "0"


def is_installed(exe: str | None = None) -> bool:
    """Só a cópia do instalador se atualiza: ela tem o desinstalador ao lado."""
    if exe is None:
        if not getattr(sys, "frozen", False):
            return False
        exe = sys.executable
    return (Path(exe).parent / "unins000.exe").is_file()


def numbers(text: str) -> tuple[int, ...]:
    return tuple(int(part) for part in text.removeprefix("v").split("."))


def find_update(release: dict, installed: str) -> tuple[str, str] | None:
    """Endereço e SHA-256 do instalador, se a release for mais nova que a instalada."""
    if numbers(release["tag_name"]) <= numbers(installed):
        return None
    for asset in release["assets"]:
        url, digest = asset["browser_download_url"], asset.get("digest") or ""
        if url.startswith(DOWNLOADS) and url.endswith("-instalador.exe") and digest.startswith("sha256:"):
            return url, digest.removeprefix("sha256:")
    return None


def fetch(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "NEXUS"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read(LIMIT)


def download(folder: Path, installed: str, get=fetch) -> tuple[Path, str] | None:
    """Baixa o instalador da versão nova e devolve o caminho e o SHA-256. Devolve None se não há o que instalar."""
    found = find_update(json.loads(get(LATEST)), installed)
    if found is None:
        return None
    url, digest = found
    data = get(url)
    if hashlib.sha256(data).hexdigest() != digest:
        log.warning("atualização descartada: o arquivo baixado não confere")
        return None
    folder.mkdir(parents=True, exist_ok=True)
    installer = folder / "atualizacao.exe"
    installer.write_bytes(data)
    return installer, digest


def install(installer: Path, digest: str, start=subprocess.Popen, restart: bool = False) -> None:
    # Confere de novo: o arquivo ficou no disco enquanto a janela estava aberta.
    if hashlib.sha256(installer.read_bytes()).hexdigest() != digest:
        log.warning("atualização descartada: o instalador mudou depois de baixado")
        return
    extra = ["/REINICIAR=1"] if restart else []  # o instalador reabre o NEXUS no fim
    # Sem isto o NEXUS reaberto herdaria a pasta temporária do que acabou de fechar.
    env = {**os.environ, "PYINSTALLER_RESET_ENVIRONMENT": "1"}
    start([str(installer), *SILENT, *extra, f"/LOG={installer.with_suffix('.log')}"], env=env)
