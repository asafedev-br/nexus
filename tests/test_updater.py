import pytest
import hashlib
import json
import threading
import time

from nexus import desktop, updater

URL = updater.DOWNLOADS + "v2.0.0/NEXUS-2.0.0-instalador.exe"


def release(data=b"novo", tag="v2.0.0", url=URL):
    digest = "sha256:" + hashlib.sha256(data).hexdigest()
    return {"tag_name": tag, "assets": [{"browser_download_url": url, "digest": digest}]}


def server(info, data=b"novo"):
    return lambda url: json.dumps(info).encode() if url == updater.LATEST else data


def test_baixa_so_a_versao_mais_nova(tmp_path):
    installer, digest = updater.download(tmp_path, "1.2.0", server(release()))
    assert installer.read_bytes() == b"novo"
    assert digest == hashlib.sha256(b"novo").hexdigest()
    assert updater.download(tmp_path, "2.0.0", server(release())) is None
    assert updater.download(tmp_path, "10.0", server(release())) is None


def test_recusa_arquivo_que_nao_confere_ou_vem_de_outro_lugar(tmp_path):
    assert updater.download(tmp_path, "1.0.0", server(release(), b"trocado")) is None
    assert updater.download(tmp_path, "1.0.0", server(release(url="https://exemplo.com/x-instalador.exe"))) is None
    assert not (tmp_path / "atualizacao.exe").exists()


def test_so_a_copia_instalada_se_atualiza(tmp_path):
    exe = str(tmp_path / "NEXUS.exe")
    assert not updater.is_installed(exe)
    assert not updater.is_installed()
    (tmp_path / "unins000.exe").write_bytes(b"")
    assert updater.is_installed(exe)


def test_instala_em_silencio(tmp_path):
    calls, exe = [], tmp_path / "a.exe"
    start = lambda command, **_: calls.append(command)
    exe.write_bytes(b"novo")
    digest = hashlib.sha256(b"novo").hexdigest()
    updater.install(exe, digest, start)
    assert calls == [[str(exe), *updater.SILENT, f"/LOG={tmp_path / 'a.log'}"]]
    exe.write_bytes(b"trocado")
    updater.install(exe, digest, start)
    assert len(calls) == 1


def test_instala_depois_que_a_janela_fecha(tmp_path, monkeypatch):
    events = []
    monkeypatch.setattr(desktop, "data_dir", lambda: tmp_path)
    monkeypatch.setattr(desktop.updater, "is_installed", lambda: True)
    ready = threading.Event()
    monkeypatch.setattr(desktop.updater, "download", lambda *_: ready.set() or (tmp_path / "a.exe", "x"))
    monkeypatch.setattr(desktop.updater, "install", lambda *_: events.append("instalou"))
    monkeypatch.setattr(desktop, "claim_instance", lambda: True)
    monkeypatch.setattr(desktop, "release_instance", lambda: events.append("soltou"))

    def window(*_):
        assert ready.wait(5)
        time.sleep(0.1)  # a thread ainda guarda o instalador depois de baixar
        events.append("fechou")

    monkeypatch.setattr(desktop, "run", window)
    desktop.main()
    assert events == ["fechou", "soltou", "instalou"]


def test_center_announces_installs_and_tells_what_is_new(tmp_path, monkeypatch):
    from nexus import update_center

    monkeypatch.setattr(updater, "current_version", lambda: "1.2.0")
    center = update_center.Center()
    with pytest.raises(ValueError):
        center.apply_now()
    center.look(tmp_path, server(release()))
    state = center.state()
    assert (state["current"], state["available"], state["checking"], state["failed"]) == ("1.2.0", "2.0.0", False, False)
    assert state["notes"]
    with pytest.raises(ValueError):
        update_center.Center().check()
    looked = []

    class Run:
        def __init__(self, target, args, daemon):
            self.start = lambda: looked.append(args[0])

    center.check(thread=Run)
    center.check(thread=Run)  # já está procurando
    assert looked == [tmp_path]
    center.quit = lambda: None
    started = []

    class Now:
        def __init__(self, _delay, what):
            self.start = lambda: started.append(what)

    center.apply_now(later=Now)
    assert center.restart and started == [center.quit]
    ran = []
    updater.install(*center.ready, start=lambda command, **_: ran.append(command), restart=True)
    assert "/REINICIAR=1" in ran[0]

    def offline(_):
        raise OSError

    other = update_center.Center()
    other.look(tmp_path, offline)
    assert not other.available

    seen = tmp_path / "vista"
    assert update_center.news(seen)["items"]
    update_center.dismiss(seen)
    assert update_center.news(seen)["items"] == []
