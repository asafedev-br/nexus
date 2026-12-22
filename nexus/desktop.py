"""Versão para Windows: o painel em uma janela própria, sem terminal nem navegador."""

import ctypes
import logging
import socket
import threading
import time
import urllib.request
from pathlib import Path

from . import updater

HOST = "127.0.0.1"
PORTS = range(8765, 8775)
TITLE = "NEXUS - Monitor do PC"  # único o bastante para achar a janela pelo nome
MUTEX = "NexusMonitorApp"  # o mesmo nome do AppMutex em nexus.iss
WEBVIEW2 = r"Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"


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


_mutex = None


def release_instance() -> None:
    """Solta a marca antes de atualizar: com ela presa, o instalador silencioso desiste."""
    global _mutex
    if _mutex:
        ctypes.WinDLL("kernel32").CloseHandle(ctypes.c_void_p(_mutex))
        _mutex = None


def claim_instance() -> bool:
    """Marca este processo como o NEXUS aberto. Falso se já existe outro."""
    if getattr(ctypes, "windll", None) is None:
        return True
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    # O Windows solta a marca sozinho quando o processo termina.
    global _mutex
    kernel32.CreateMutexW.restype = ctypes.c_void_p
    _mutex = kernel32.CreateMutexW(None, False, MUTEX)
    return ctypes.get_last_error() != 183  # ERROR_ALREADY_EXISTS


def has_webview2() -> bool:
    """Sem o WebView2 o pywebview cairia no motor do Internet Explorer, sem avisar."""
    import winreg

    places = (
        (winreg.HKEY_LOCAL_MACHINE, "SOFTWARE\\WOW6432Node\\"),
        (winreg.HKEY_LOCAL_MACHINE, "SOFTWARE\\"),
        (winreg.HKEY_CURRENT_USER, "SOFTWARE\\"),
    )
    for hive, prefix in places:
        try:
            with winreg.OpenKey(hive, prefix + WEBVIEW2) as key:
                if winreg.QueryValueEx(key, "pv")[0] not in ("", "0.0.0.0"):
                    return True
        except OSError:
            continue
    return False


def focus_window() -> bool:
    """Traz para a frente a janela do NEXUS que já está aberta."""
    windll = getattr(ctypes, "windll", None)
    if windll is None:
        return False
    handle = windll.user32.FindWindowW(None, TITLE)
    if not handle:
        return False
    windll.user32.ShowWindow(handle, 9)  # SW_RESTORE
    windll.user32.SetForegroundWindow(handle)
    return True


def alert(message: str) -> None:
    """Sem terminal, um erro precisa aparecer em uma caixa de mensagem."""
    windll = getattr(ctypes, "windll", None)
    if windll is not None:
        windll.user32.MessageBoxW(None, message, TITLE, 0x10)


def show_window(url: str) -> None:
    """Abre a janela do aplicativo e só volta quando ela é fechada."""
    if not has_webview2():
        raise RuntimeError("falta o Microsoft Edge WebView2 (baixe em microsoft.com/edge/webview2)")
    import webview

    webview.create_window(TITLE, url, width=1280, height=820, min_size=(900, 600), background_color="#000000",
                          text_select=True, zoomable=True)
    # private_mode desligado para a escolha de tema continuar na próxima abertura.
    webview.start(gui="edgechromium", private_mode=False, storage_path=str(data_dir() / "webview"))


def make_server(port: int):
    import uvicorn

    from .collector import Collector
    from .server import create_app
    from .store import Store

    app = create_app(Collector(), Store(str(data_dir() / "nexus.db")))
    # Sem console não há saída padrão: a configuração de log do uvicorn quebraria.
    return uvicorn.Server(uvicorn.Config(app, host=HOST, port=port, log_config=None))


def run(show, build) -> None:
    port, running = pick_port()
    url = f"http://{HOST}:{port}"
    if running:  # painel aberto pela linha de comando: só falta a janela
        show(url)
        return

    server = build(port)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        while not server.started:
            if not thread.is_alive():
                raise RuntimeError("o painel não iniciou")
            time.sleep(0.05)
        show(url)
    finally:
        server.should_exit = True
        thread.join(timeout=5)


def focus_existing(tries: int = 100) -> None:
    """Outra cópia está abrindo ou aberta: espera a janela dela e traz para a frente."""
    for _ in range(tries):
        if focus_window():
            return
        time.sleep(0.2)


def start_update():
    """Procura versão nova sem atrasar a abertura. Devolve a função que instala ao fechar."""
    if not updater.is_installed():
        return lambda: None
    ready = []

    def look() -> None:
        try:
            found = updater.download(data_dir() / "update", updater.current_version())
            if found:
                ready.append(found)
        except Exception:  # sem internet ou GitHub fora: fica para a próxima
            logging.getLogger("nexus").warning("não deu para procurar atualização", exc_info=True)

    threading.Thread(target=look, daemon=True).start()

    def apply() -> None:
        if ready:
            release_instance()
            updater.install(*ready[0])

    return apply


def main(show=show_window, build=make_server, warn=alert, update=start_update) -> None:
    logging.basicConfig(filename=data_dir() / "nexus.log", level=logging.WARNING,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    try:
        if not claim_instance():
            focus_existing()
            return
        apply_update = update()
        try:
            run(show, build)
        finally:  # se o painel não abrir, a versão nova ainda pode consertar
            apply_update()
    except Exception as error:
        logging.getLogger("nexus").exception("falha ao abrir")
        warn(f"O NEXUS não conseguiu abrir: {error}\n\n"
             f"Detalhes em {data_dir() / 'nexus.log'}")
