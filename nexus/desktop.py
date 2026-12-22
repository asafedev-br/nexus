"""Entrada da versão para Windows: abre o painel no navegador, sem linha de comando."""

import socket
import threading
import urllib.request
import webbrowser
from pathlib import Path

HOST = "127.0.0.1"
PORTS = range(8765, 8775)


def data_dir() -> Path:
    """Pasta do usuário onde o histórico é gravado, mesmo instalado em local protegido."""
    folder = Path.home() / ".nexus"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def is_nexus(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://{HOST}:{port}/", timeout=1) as response:
            return b"NEXUS" in response.read(4096)
    except OSError:
        return False


def is_free(port: int) -> bool:
    with socket.socket() as probe:
        try:
            probe.bind((HOST, port))
        except OSError:
            return False
    return True


def pick_port(ports=PORTS) -> tuple[int, bool]:
    """Devolve a porta e se já existe um NEXUS respondendo nela."""
    for port in ports:
        if is_free(port):
            return port, False
        if is_nexus(port):
            return port, True
    raise RuntimeError(f"nenhuma porta livre entre {ports[0]} e {ports[-1]}")


def main(serve=None, open_url=webbrowser.open):
    port, running = pick_port()
    url = f"http://{HOST}:{port}"
    if running:
        print(f"O NEXUS já está aberto em {url}")
        open_url(url)
        return

    if serve is None:
        import uvicorn

        serve = uvicorn.run

    from .collector import Collector
    from .server import create_app
    from .store import Store

    app = create_app(Collector(), Store(str(data_dir() / "nexus.db")))
    print(f"NEXUS rodando em {url}")
    print("Para encerrar, feche esta janela.")
    threading.Timer(1.5, open_url, [url]).start()
    serve(app, host=HOST, port=port, log_level="warning")
