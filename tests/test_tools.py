import errno
import threading
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from nexus import fakedrive, server, startup
from nexus.checkup import score
from nexus.server import create_app
from nexus.store import Store

PANEL = {"x-nexus": "painel"}


class Registry:
    """Registro falso com o pouco que o NEXUS usa."""

    HKEY_CURRENT_USER, HKEY_LOCAL_MACHINE, KEY_SET_VALUE, REG_BINARY = "HKCU", "HKLM", 2, 3

    def __init__(self, keys):
        self.keys = keys

    class Key(tuple):
        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

    def OpenKey(self, hive, path):
        if (hive, path) not in self.keys:
            raise OSError
        return self.Key((hive, path))

    def CreateKeyEx(self, hive, path, *_):
        self.keys.setdefault((hive, path), {})
        return self.Key((hive, path))

    def QueryInfoKey(self, key):
        return 0, len(self.keys[tuple(key)]), 0

    def EnumValue(self, key, i):
        name, value = list(self.keys[tuple(key)].items())[i]
        return name, value, 1

    def SetValueEx(self, key, name, _, __, value):
        self.keys[tuple(key)][name] = value


def test_nota_desconta_problemas_e_atencao():
    assert score([{"level": "ok"}]) == 100
    assert score([{"level": "problema"}, {"level": "atencao"}]) == 78
    assert score([{"level": "problema"}] * 9) == 0


def test_liga_e_desliga_so_o_que_e_do_usuario(tmp_path):
    (tmp_path / "Notas.lnk").write_text("")
    (tmp_path / "desktop.ini").write_text("")
    reg = Registry({("HKCU", startup.RUN): {"Chat": "chat.exe"}, ("HKLM", startup.RUN): {"Audio": "a.exe"}})
    states = lambda: {e["name"]: (e["enabled"], e["editable"]) for e in startup.entries(reg, tmp_path)}
    assert states() == {"Audio": (True, False), "Chat": (True, True), "Notas": (True, True)}
    startup.set_enabled("user:Chat", False, reg, tmp_path)
    startup.set_enabled("folder:Notas.lnk", False, reg, tmp_path)
    assert states()["Chat"] == (False, True) and states()["Notas"] == (False, True)
    startup.set_enabled("user:Chat", True, reg, tmp_path)
    assert states()["Chat"] == (True, True)
    assert reg.keys[("HKCU", startup.RUN)] == {"Chat": "chat.exe"}  # o comando não é tocado
    for bad in ("machine:Audio", "user:Outro"):
        with pytest.raises(ValueError):
            startup.set_enabled(bad, False, reg, tmp_path)


@pytest.fixture
def small(monkeypatch):
    monkeypatch.setattr(fakedrive, "BLOCK", 4096)
    monkeypatch.setattr(fakedrive, "SPARE", 0)
    monkeypatch.setattr(fakedrive, "PER_FILE", 4)
    monkeypatch.setattr(fakedrive, "CHECK_EVERY", 3)


def test_disco_bom_passa_e_nao_sobra_arquivo(tmp_path, small):
    (tmp_path / "foto.jpg").write_text("minha")
    result = fakedrive.test(tmp_path, free=4096 * 10)
    assert result == {"ok": True, "tested": 40960, "planned": 40960, "cancelled": False, "leftover": None}
    assert [p.name for p in tmp_path.iterdir()] == ["foto.jpg"]


def test_disco_falso_e_pego(tmp_path, small):
    def fake(path, offset):  # depois de 5 blocos o aparelho devolve lixo
        index = int(path.stem) * fakedrive.PER_FILE + offset // fakedrive.BLOCK
        return fakedrive.pattern(index) if index < 5 else bytes(fakedrive.BLOCK)

    result = fakedrive.test(tmp_path, read=fake, free=4096 * 10)
    assert not result["ok"] and result["tested"] <= 5 * 4096
    assert not list(tmp_path.glob(fakedrive.PREFIX + "*"))


def test_leitura_direta_le_o_bloco_certo(tmp_path):
    path = tmp_path / "a.bin"
    path.write_bytes(fakedrive.pattern(0) + fakedrive.pattern(1))
    assert fakedrive.read_raw(path, fakedrive.BLOCK) == fakedrive.pattern(1)


def test_erro_de_leitura_nao_vira_falso_e_sobra_alheia_fica(tmp_path, small):
    mine, ours = tmp_path / "NEXUS-teste-fotos", tmp_path / "NEXUS-teste-velho"
    for folder in (mine, ours):
        folder.mkdir()
        (folder / "00000.bin").write_bytes(b"x")
    (ours / fakedrive.MARK).touch()

    def unplugged(*_):
        raise OSError("retirado")

    assert fakedrive.test(tmp_path, read=unplugged, free=4096 * 10)["ok"] is None
    assert mine.exists() and not ours.exists()


def test_parar_o_teste(tmp_path, small):
    cancel = threading.Event()
    result = fakedrive.test(tmp_path, progress=lambda **_: cancel.set(), cancel=cancel, free=4096 * 10)
    assert result["cancelled"] and result["tested"] == 0
    assert not list(tmp_path.glob(fakedrive.PREFIX + "*"))


def test_um_teste_por_vez_e_so_em_disco_da_lista(tmp_path):
    gate = threading.Event()
    job = fakedrive.Job(run=lambda root, **_: gate.wait(5) and {"ok": True})
    job.start(tmp_path)
    with pytest.raises(ValueError):
        job.start(tmp_path)
    gate.set()
    job.thread.join(5)
    assert job.state["result"] == {"ok": True} and not job.state["running"]
    app = create_app(None, Store(), interval=60, web=tmp_path)
    client = TestClient(app, base_url="http://127.0.0.1")
    system_drive = Path.home().anchor
    assert system_drive not in client.get("/api/drive").json()["drives"]
    assert client.post("/api/drive/test", json={"drive": system_drive}, headers=PANEL).status_code == 400
    assert client.post("/api/drive/test", json={"drive": "Z:\\"}).status_code == 403
    assert client.post("/api/startup", json={"id": "user:nada", "enabled": False}, headers=PANEL).status_code == 400


def test_disco_cheio_confere_o_que_coube(tmp_path, small, monkeypatch):
    real, calls = fakedrive.os.fsync, []

    def full(fd):
        calls.append(fd)
        if len(calls) > 2:
            raise OSError(errno.ENOSPC, "cheio")
        real(fd)

    monkeypatch.setattr(fakedrive.os, "fsync", full)
    result = fakedrive.test(tmp_path, free=4096 * 10)
    assert result["ok"] and result["tested"] == 2 * 4096


def test_avisa_quando_nao_consegue_apagar(tmp_path, small, monkeypatch):
    monkeypatch.setattr(fakedrive.shutil, "rmtree", lambda *_, **__: None)
    assert fakedrive.test(tmp_path, free=4096 * 2)["leftover"]


def test_erro_de_disco_vira_mensagem(tmp_path):
    def broken(*_, **__):
        raise OSError("protegido contra gravação")

    job = fakedrive.Job(run=broken)
    job.start(tmp_path)
    job.thread.join(5)
    assert job.state["error"] and not job.state["running"]


def test_painel_inicia_para_o_teste_e_muda_a_inicializacao(tmp_path, monkeypatch):
    release = threading.Event()
    monkeypatch.setattr(fakedrive.Job.__init__, "__defaults__", (lambda *_, **__: release.wait(5) and {"ok": True},))
    monkeypatch.setattr(server.system, "disks", lambda: [{"name": str(tmp_path)}])
    changed = []
    monkeypatch.setattr(server.startup, "set_enabled", lambda *args: changed.append(args))
    client = TestClient(create_app(None, Store(), interval=60, web=tmp_path), base_url="http://127.0.0.1")
    body = {"drive": str(tmp_path)}
    assert client.post("/api/drive/test", json=body, headers=PANEL).json()["running"]
    assert client.post("/api/drive/test", json=body, headers=PANEL).status_code == 400
    assert client.post("/api/drive/cancel", headers=PANEL).status_code == 200
    release.set()
    assert client.post("/api/startup", json={"id": "user:a", "enabled": False}, headers=PANEL).json() == {"enabled": False}
    assert changed == [("user:a", False)]
