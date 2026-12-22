import socket
import sys
import threading
import time
import types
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


class FakeServer:
    """Imita o uvicorn: marca que subiu e espera o pedido de encerrar."""

    def __init__(self, fails: bool = False):
        self.fails, self.started, self.should_exit = fails, False, False

    def run(self):
        if self.fails:
            return
        self.started = True
        while not self.should_exit:
            time.sleep(0.01)


@pytest.fixture
def home(monkeypatch, tmp_path):
    monkeypatch.setattr(desktop.Path, "home", lambda: tmp_path)
    monkeypatch.setattr(desktop, "pick_port", lambda: (8766, False))
    monkeypatch.setattr(desktop, "claim_instance", lambda: True)
    return tmp_path


def test_abre_a_janela_e_encerra_o_painel_ao_fechar(home):
    server, shown = FakeServer(), []
    desktop.main(show=shown.append, build=lambda port: server, warn=pytest.fail)
    assert shown == ["http://127.0.0.1:8766"]
    assert server.should_exit


def test_usa_o_painel_ja_aberto_pela_linha_de_comando(home, monkeypatch):
    monkeypatch.setattr(desktop, "pick_port", lambda: (8765, True))
    shown = []
    desktop.main(show=shown.append, build=pytest.fail, warn=pytest.fail)
    assert shown == ["http://127.0.0.1:8765"]


def test_segunda_copia_so_traz_a_primeira_para_a_frente(home, monkeypatch):
    monkeypatch.setattr(desktop, "claim_instance", lambda: False)
    monkeypatch.setattr(desktop.time, "sleep", lambda seconds: None)
    answers = iter([False, False, True])  # a janela da primeira ainda está carregando
    monkeypatch.setattr(desktop, "focus_window", lambda: next(answers))
    desktop.main(show=pytest.fail, build=pytest.fail, warn=pytest.fail)
    assert next(answers, "fim") == "fim"


def test_segunda_copia_desiste_sem_abrir_nada(monkeypatch):
    monkeypatch.setattr(desktop.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(desktop, "focus_window", lambda: False)
    desktop.focus_existing(tries=3)


@pytest.mark.parametrize("error, first", [(0, True), (183, False)])
def test_so_a_primeira_copia_fica_com_a_marca(monkeypatch, error, first):
    kernel32 = types.SimpleNamespace(CreateMutexW=lambda *a: 1)
    monkeypatch.setattr(desktop.ctypes, "windll", object(), raising=False)
    monkeypatch.setattr(desktop.ctypes, "WinDLL", lambda *a, **k: kernel32, raising=False)
    monkeypatch.setattr(desktop.ctypes, "get_last_error", lambda: error, raising=False)
    assert desktop.claim_instance() is first


def fake_registry(version):
    class Key:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def open_key(hive, path):
        if version is None:
            raise OSError
        return Key()

    return types.SimpleNamespace(HKEY_LOCAL_MACHINE=1, HKEY_CURRENT_USER=2, OpenKey=open_key,
                                 QueryValueEx=lambda key, name: (version, 1))


@pytest.mark.parametrize("version, found", [("140.0.1.2", True), ("0.0.0.0", False), (None, False)])
def test_confere_o_webview2_antes_de_abrir(monkeypatch, version, found):
    monkeypatch.setitem(sys.modules, "winreg", fake_registry(version))
    assert desktop.has_webview2() is found


def test_sem_webview2_nao_abre_uma_tela_quebrada(monkeypatch):
    monkeypatch.setattr(desktop, "has_webview2", lambda: False)
    with pytest.raises(RuntimeError, match="WebView2"):
        desktop.show_window("http://127.0.0.1:8765")


def test_avisa_na_tela_quando_o_painel_nao_sobe(home):
    warnings = []
    desktop.main(show=pytest.fail, build=lambda port: FakeServer(fails=True), warn=warnings.append)
    assert "não iniciou" in warnings[0]


def test_grava_o_historico_na_pasta_do_usuario(home):
    server = desktop.make_server(8766)
    assert server.config.port == 8766
    assert (home / ".nexus" / "nexus.db").exists()


def test_a_janela_guarda_o_tema_na_pasta_do_usuario(home, monkeypatch):
    calls = {}
    fake = types.SimpleNamespace(
        create_window=lambda title, url, **options: calls.update(title=title, url=url),
        start=lambda **options: calls.update(options),
    )
    monkeypatch.setitem(sys.modules, "webview", fake)
    monkeypatch.setattr(desktop, "has_webview2", lambda: True)
    desktop.show_window("http://127.0.0.1:8766")
    assert calls["title"] == desktop.TITLE
    assert calls["private_mode"] is False
    assert calls["storage_path"].startswith(str(home))


@pytest.mark.parametrize("handle, found", [(0, False), (42, True)])
def test_traz_para_a_frente_a_janela_aberta(monkeypatch, handle, found):
    user32 = types.SimpleNamespace(
        FindWindowW=lambda *a: handle, ShowWindow=lambda *a: None, SetForegroundWindow=lambda *a: None
    )
    monkeypatch.setattr(desktop.ctypes, "windll", types.SimpleNamespace(user32=user32), raising=False)
    assert desktop.focus_window() is found


def test_sem_windows_nao_ha_janela_nem_caixa_de_aviso(monkeypatch):
    monkeypatch.delattr(desktop.ctypes, "windll", raising=False)
    assert desktop.focus_window() is False
    desktop.alert("nada")


def test_o_aviso_usa_a_caixa_de_mensagem(monkeypatch):
    messages = []
    user32 = types.SimpleNamespace(MessageBoxW=lambda owner, text, title, kind: messages.append(text))
    monkeypatch.setattr(desktop.ctypes, "windll", types.SimpleNamespace(user32=user32), raising=False)
    desktop.alert("falhou")
    assert messages == ["falhou"]
