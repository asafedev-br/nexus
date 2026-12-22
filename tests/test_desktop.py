import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from nexus import desktop


@pytest.fixture
def site():
    """Sobe um servidor local que responde com o corpo pedido."""
    servers = []

    def start(body: bytes) -> int:
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        server = ThreadingHTTPServer((desktop.HOST, 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        servers.append(server)
        return server.server_address[1]

    yield start
    for server in servers:
        server.shutdown()
        server.server_close()


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind((desktop.HOST, 0))
        return probe.getsockname()[1]


def test_usa_a_primeira_porta_livre():
    port = free_port()
    assert desktop.pick_port([port]) == (port, False)


def test_reconhece_um_nexus_ja_aberto(site):
    port = site(b"<title>NEXUS</title>")
    assert desktop.pick_port([port]) == (port, True)


def test_pula_porta_ocupada_por_outro_programa(site):
    taken, spare = site(b"outro"), free_port()
    assert desktop.pick_port([taken, spare]) == (spare, False)


def test_avisa_quando_nao_ha_porta(site):
    with pytest.raises(RuntimeError):
        desktop.pick_port([site(b"outro")])


def test_so_abre_o_navegador_se_ja_estiver_rodando(monkeypatch):
    monkeypatch.setattr(desktop, "pick_port", lambda: (8765, True))
    opened = []
    desktop.main(serve=pytest.fail, open_url=opened.append)
    assert opened == ["http://127.0.0.1:8765"]


def test_grava_o_historico_na_pasta_do_usuario(monkeypatch, tmp_path):
    monkeypatch.setattr(desktop.Path, "home", lambda: tmp_path)
    monkeypatch.setattr(desktop, "pick_port", lambda: (8766, False))
    monkeypatch.setattr(desktop.threading, "Timer", lambda *a: type("T", (), {"start": lambda self: None})())
    calls = []
    desktop.main(serve=lambda app, **options: calls.append(options), open_url=lambda url: None)
    assert calls[0]["port"] == 8766
    assert (tmp_path / ".nexus" / "nexus.db").exists()
