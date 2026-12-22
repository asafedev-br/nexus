"""Versão nova: avisa no painel, instala quando a pessoa pede e conta o que mudou."""

import json
import logging
import threading
from pathlib import Path

from . import updater

# O que a tela de novidades mostra. Vai junto no programa, então funciona sem internet.
NEWS = [
    ("Benchmark da placa de vídeo", "Uma cena 3D desenhada na hora, com nota. Fica em Diagnóstico, Benchmark."),
    ("Gráficos nas ferramentas", "Medidores de disco, internet, nota do computador, boot e Windows 11."),
    ("Atualização com um clique", "Quando sair versão nova, o aviso aparece embaixo: é só clicar."),
]


class Center:
    def __init__(self) -> None:
        self.ready: tuple[Path, str] | None = None
        self.available = ""
        self.restart = False
        self.quit = None  # a janela do aplicativo preenche com o que a fecha

    def look(self, folder: Path, get=None) -> None:
        """Baixa e confere a versão nova, se houver. Roda em segundo plano."""
        get = get or updater.fetch
        seen = {}

        def remember(url: str) -> bytes:
            data = get(url)
            if url == updater.LATEST:
                seen["tag"] = json.loads(data).get("tag_name", "")
            return data

        try:
            self.ready = updater.download(folder, updater.current_version(), remember)
        except Exception:  # sem internet ou GitHub fora: fica para a próxima
            logging.getLogger("nexus").warning("não deu para procurar atualização", exc_info=True)
            return
        if self.ready:
            self.available = seen.get("tag", "").removeprefix("v")

    def state(self) -> dict:
        return {"current": updater.current_version(), "available": self.available, "installing": self.restart}

    def apply_now(self, later=threading.Timer) -> None:
        if not self.ready or not self.quit:
            raise ValueError("não há atualização pronta para instalar")
        self.restart = True
        later(1.5, self.quit).start()  # dá tempo de o painel mostrar o aviso


CENTER = Center()


def seen_path() -> Path:
    return Path.home() / ".nexus" / "versao-vista"


def news(file: Path | None = None) -> dict:
    """As novidades desta versão, enquanto a pessoa não tiver fechado a tela."""
    file = file or seen_path()
    current = updater.current_version()
    try:
        seen = file.read_text(encoding="utf-8").strip()
    except OSError:
        seen = ""
    return {"version": current, "items": [] if seen == current else [{"title": t, "text": d} for t, d in NEWS]}


def dismiss(file: Path | None = None) -> None:
    file = file or seen_path()
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(updater.current_version(), encoding="utf-8")
