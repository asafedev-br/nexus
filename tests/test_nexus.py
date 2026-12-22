import sys
import types
import os
import json
import sqlite3
import time
from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from nexus import demo, health, scenarios
from nexus.collector import Collector
from nexus.detector import RULES, Detector
from nexus.diagnose import culprit, diagnose, duration
from nexus.engine import Engine
from nexus.model import Process, Sample
from nexus.report import report
from nexus.server import create_app
from nexus import apps, care, checkup, cleanup, incidents, network, organize, storage, system
from nexus.stats import baseline, trend
from nexus.store import Store


def run(name):
    engine = Engine()
    for sample in scenarios.generate(name):
        engine.push(sample)
    return engine.events


def test_baseline_ignores_one_spike():
    center, spread = baseline([10, 11, 9, 10, 95], floor=0.1)
    assert center == 10 and spread < 2


def test_trend():
    slope, rising = trend([(t, 2 * t) for t in range(10)])
    assert slope == 2 and rising == 1
    assert trend([(0, 1)]) == (0.0, 0.0)


def test_normal_use_with_short_spikes_raises_nothing():
    for seed in (1, 7, 42):
        engine = Engine()
        for sample in scenarios.generate("normal", seed):
            engine.push(sample)
        assert engine.events == [], seed


def test_leak_is_forecast_before_memory_is_full():
    events = run("vazamento")
    forecast = next(e for e in events if e.kind == "tendencia")
    full = next(s.t for s in scenarios.generate("vazamento") if s.memoria >= 92)
    assert forecast.metric == "memoria" and forecast.start < full
    assert "sincronizador.exe" in forecast.explanation
    assert "h" not in forecast.title.split("cerca de ")[1]
    assert any(e.kind == "limite" and "sincronizador.exe" in e.explanation for e in events)


def test_stuck_process_is_named_and_the_episode_closes():
    (event,) = run("processo")
    assert event.metric == "cpu" and "conversor.exe" in event.explanation
    assert 1500 <= event.start <= 1600 and event.end is not None


def test_disk_filling_is_forecast():
    assert any(e.metric == "disco" and e.kind == "tendencia" for e in run("disco"))


def test_long_change_becomes_the_new_normal():
    detector = Detector(RULES["cpu"])
    for t in range(60):
        detector.push(t, 20)
    states = [detector.push(t, 60).abnormal for t in range(60, 1500)]
    assert states[10] == "desvio" and states[-1] is None


def test_unknown_scenario():
    with pytest.raises(ValueError):
        scenarios.generate("x")


def test_diagnosis_text():
    assert [duration(s) for s in (30, 600, 7200, 3 * 86400)] == ["30 s", "10 min", "2 h", "3 dias"]
    sample = Sample(0, 5, 40, 99, processes=(Process("a", 1, 1),))
    assert culprit("disco", sample) is None and culprit("cpu", sample) is None
    assert "abaixo" in diagnose("cpu", "desvio", sample, 50).explanation


def test_store_keeps_history_and_drops_old_samples():
    store = Store()
    event = diagnose("disco", "limite", Sample(0, 1, 1, 99), None)
    store.save(Sample(0, 1, 2, 3), [event])
    store.save(Sample(10**7, 4, 5, 6), [event])
    assert [s["cpu"] for s in store.samples()] == [4]
    assert len(store.events()) == 1


def test_reopening_closes_old_episodes(tmp_path):
    path = tmp_path / "h.db"
    store = Store(path)
    store.save(Sample(50, 1, 1, 99), [diagnose("disco", "limite", Sample(10, 1, 1, 99), None)])
    store.db.close()
    assert Store(path).events()[0]["end"] == 50


def test_trend_window_is_measured_in_time_not_samples():
    """Ao vivo as leituras chegam a cada 2 s; um disco enchendo devagar precisa ser visto."""
    engine = Engine()
    for i in range(600):
        engine.push(Sample(i * 2, 10, 40, 60 + i * 0.02))
    assert any(e.metric == "disco" and e.kind == "tendencia" for e in engine.events)


def test_report_summarizes_history():
    store = Store()
    assert "Nenhuma" in report(store, 0)
    store.save(Sample(100, 10, 20, 30), [diagnose("disco", "limite", Sample(100, 1, 1, 99), None)])
    text = report(store, 0)
    assert "média 10%" in text and "Avisos: 1" in text and "Disco no limite" in text


def test_a_failed_reading_does_not_stop_the_monitor(tmp_path):
    class Flaky(Fake):
        calls = 0

        def sample(self):
            Flaky.calls += 1
            if Flaky.calls == 1:
                raise OSError("disco sumiu")
            return super().sample()

    (tmp_path / "index.html").write_text("ok")
    with TestClient(create_app(Flaky(), Store(), interval=0.01, web=tmp_path), base_url="http://127.0.0.1") as client:
        time.sleep(0.2)
        assert client.get("/api/history").json()["frames"]


def test_demo_file(tmp_path):
    path = tmp_path / "sub" / "demo.json"
    demo.write(path)
    data = json.loads(path.read_text(encoding="utf-8"))
    assert set(data) == set(scenarios.TITLES)
    assert len(data["disco"]["frames"]) == scenarios.LENGTH
    week = json.loads(path.with_name("health.json").read_text(encoding="utf-8"))
    assert week["dias"]["phrase"] and week["horas"]["phrase"]
    assert len(week["horas"]["points"]) == 24


def test_collector_reads_this_machine():
    sample = Collector(top=2).sample()
    assert 0 <= sample.cpu <= 100 and 0 < sample.memoria <= 100 and sample.processes


class Fake:
    def sample(self):
        return Sample(time.time(), 99, 50, 50)


def test_server_streams_and_refuses_other_origins(tmp_path):
    (tmp_path / "index.html").write_text("ok")
    app = create_app(Fake(), Store(), interval=0.01, web=tmp_path)
    with TestClient(app, base_url="http://127.0.0.1") as client:
        with client.websocket_connect("/api/live", headers={"host": "127.0.0.1"}) as socket:
            assert socket.receive_json()["metrics"]["cpu"]["value"] == 99
        assert client.get("/api/history").json()["frames"]
        assert client.get("/", headers={"host": "evil.example"}).status_code == 400
        with pytest.raises(Exception):
            with client.websocket_connect("/api/live", headers={"host": "127.0.0.1", "origin": "http://evil.example"}) as socket:
                socket.receive_json()


# --- cuidar do PC: tudo em pastas de mentira ---

def _later(monkeypatch):
    """Adianta o relógio dois dias: no Windows não dá para envelhecer a data de criação."""
    later = time.time() + 2 * 86400
    monkeypatch.setattr(time, "time", lambda: later)


def _old(path, data=b"x" * 10, days=3):
    path.write_bytes(data)
    past = time.time() - days * 86400
    os.utime(path, (past, past))
    return path


def test_cleanup_only_removes_old_files_inside_the_folder(tmp_path, monkeypatch):
    inside = tmp_path / "temp"
    (inside / "sub").mkdir(parents=True)
    _old(inside / "sub" / "velho.tmp")
    _old(inside / "novo.tmp", days=-2)  # data no futuro do relógio de teste
    outside = _old(tmp_path / "fora.txt")
    places = {"t": ("Teste", inside), "sumida": ("Não existe", tmp_path / "nada")}
    assert cleanup.scan(places)[0]["files"] == 0  # criado agora: ainda é recente
    _later(monkeypatch)
    assert [s["files"] for s in cleanup.scan(places)] == [1, 0]
    assert cleanup.clean(["t", "sumida", "inexistente"], places) == {"removed": 1, "bytes": 10, "kept": 0}
    assert outside.exists() and (inside / "novo.tmp").exists()


def test_cleanup_keeps_files_in_use_and_knows_its_folders(tmp_path, monkeypatch):
    _old(tmp_path / "preso.tmp")
    _later(monkeypatch)

    def locked(_path):
        raise PermissionError

    monkeypatch.setattr(cleanup.Path, "unlink", locked)
    assert cleanup.clean(["t"], {"t": ("Teste", tmp_path)})["kept"] == 1
    assert "usuario" in cleanup.targets()


def test_organize_moves_without_overwriting_and_undoes(tmp_path, monkeypatch):
    folder, log = tmp_path / "Downloads", tmp_path / "log.json"
    (folder / "Imagens").mkdir(parents=True)
    (folder / "Imagens" / "a.png").write_bytes(b"antigo")
    _old(folder / "a.png", b"novo")
    _old(folder / "b.pdf")
    _old(folder / "sem-tipo.xyz")
    _old(folder / "recente.zip", days=-2)
    assert organize.plan(folder) == []
    assert organize.plan(tmp_path / "nada") == []
    _later(monkeypatch)
    assert organize.apply(folder, log) == 2
    assert (folder / "Imagens" / "a.png").read_bytes() == b"antigo"
    assert (folder / "Imagens" / "a (2).png").read_bytes() == b"novo"
    assert (folder / "recente.zip").exists() and (folder / "sem-tipo.xyz").exists()
    assert organize.can_undo(log) and organize.undo(log) == 2
    assert (folder / "a.png").exists() and not organize.can_undo(log) and organize.undo(log) == 0
    assert organize.downloads().name == "Downloads" and organize.log_path().suffix == ".json"


def test_care_report_joins_everything(tmp_path):
    result = care.report({"t": ("Teste", tmp_path)}, tmp_path, tmp_path / "log.json")
    assert result["junk"][0]["files"] == 0 and result["moves"] == [] and result["undo"] is False
    assert any("Downloads" in c["title"] for c in result["checks"])


def test_checkup_puts_problems_first():
    data = care.example()
    data["info"]["disks"][0].update(percent=95.0, free_gb=20.0)
    data["info"]["memory_percent"] = 96.0
    data["info"]["gpu"]["temperature"] = 91.0
    levels = [c["level"] for c in checkup.checkup(data["info"], data["junk"], data["moves"])]
    assert levels[:3] == ["problema"] * 3 and levels == sorted(levels, key=["problema", "atencao", "ok"].index)


def test_system_info_reads_this_machine():
    info = system.info()
    assert info["memory_gb"] > 0 and info["threads"] > 0 and isinstance(info["startup"], list)


def test_server_refuses_file_actions_from_other_sites(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(cleanup, "clean", lambda ids: calls.append(ids) or {"removed": 0, "bytes": 0, "kept": 0})
    monkeypatch.setattr(organize, "apply", lambda: 3)
    monkeypatch.setattr(organize, "undo", lambda: 3)
    monkeypatch.setattr(care, "report", lambda: {"ok": True})
    app = create_app(Collector(), Store(), interval=60, web=tmp_path)
    mine = {"X-Nexus": "painel"}
    with TestClient(app, base_url="http://127.0.0.1") as client:
        assert client.get("/api/care").json() == {"ok": True}
        assert client.post("/api/cleanup", json={"ids": ["usuario"]}).status_code == 403
        assert client.post("/api/organize", headers={**mine, "Origin": "http://mal.example"}).status_code == 403
        assert calls == []
        assert client.post("/api/cleanup", json={"ids": ["usuario"]}, headers=mine).status_code == 200
        assert client.post("/api/organize", headers=mine).json() == {"moved": 3}
        assert client.post("/api/organize/undo", headers=mine).json() == {"restored": 3}


def test_system_reads_registry_startup_folder_and_gpu(tmp_path, monkeypatch):
    """Registro e placa de mentira, para valer também no Linux do CI."""

    class Key:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

    fake = types.SimpleNamespace(
        HKEY_CURRENT_USER=1,
        HKEY_LOCAL_MACHINE=2,
        OpenKey=lambda hive, path: Key(),
        QueryInfoKey=lambda key: (0, 1, 0),
        EnumValue=lambda key, i: ("Chat", "", 1),
        QueryValueEx=lambda key, name: ("Processador X  ", 1),
    )
    monkeypatch.setitem(sys.modules, "winreg", fake)
    folder = tmp_path / r"Microsoft\Windows\Start Menu\Programs\Startup"
    folder.mkdir(parents=True)
    (folder / "Nuvem.lnk").write_bytes(b"")
    monkeypatch.setenv("APPDATA", str(tmp_path))
    assert system.startup() == ["Chat", "Nuvem"] and system.cpu_name() == "Processador X"

    def missing(*_):
        raise OSError

    fake.OpenKey = missing
    assert system.startup() == ["Nuvem"] and system.cpu_name()
    monkeypatch.setitem(sys.modules, "winreg", None)  # como num sistema sem registro
    assert system.startup() == [] and system.cpu_name()

    monkeypatch.setattr(system.shutil, "which", lambda _: "nvidia-smi")
    output = types.SimpleNamespace(stdout="Placa, 51, 8192, 1.0\n")
    monkeypatch.setattr(system.subprocess, "run", lambda *a, **k: output)
    assert system.gpu() == {"name": "Placa", "temperature": 51.0, "memory_gb": 8, "driver": "1.0"}
    output.stdout = ""
    assert system.gpu() is None
    monkeypatch.setattr(system.shutil, "which", lambda _: None)
    assert system.gpu() is None


def test_apps_lists_only_catalog_and_removes_only_listed(tmp_path):
    commands = []

    def fake(command):
        commands.append(command)
        return "Microsoft.BingNews\nMicrosoft.WindowsStore\n"

    assert [a["id"] for a in apps.installed(fake)] == ["Microsoft.BingNews"]
    assert apps.remove("Microsoft.BingNews", fake, tmp_path / "log.json") == "Notícias"
    assert "Remove-AppxPackage" in commands[-1]
    before = len(commands)
    for bad in ("Microsoft.WindowsStore", "x'; Remove-Item C:\\ -Recurse #"):
        with pytest.raises(apps.AppError):
            apps.remove(bad, fake, tmp_path / "log.json")
    assert len(commands) == before

    def broken(_):
        raise apps.AppError("falhou")

    assert apps.installed(broken) == [] and apps.log_path().name == "aplicativos.json"


def test_powershell_reports_failure(monkeypatch):
    result = types.SimpleNamespace(returncode=1, stderr="acesso negado\nmais", stdout="")
    monkeypatch.setattr(apps.subprocess, "run", lambda *a, **k: result)
    with pytest.raises(apps.AppError, match="acesso negado"):
        apps.powershell("x")
    result.returncode, result.stdout = 0, "ok"
    assert apps.powershell("x") == "ok"


def test_server_apps_endpoints(tmp_path, monkeypatch):
    monkeypatch.setattr(apps, "installed", lambda: [{"id": "a"}])

    def remove(package):
        if package != "a":
            raise apps.AppError("fora da lista")
        return "A"

    monkeypatch.setattr(apps, "remove", remove)
    app = create_app(Collector(), Store(), interval=60, web=tmp_path)
    mine = {"X-Nexus": "painel"}
    with TestClient(app, base_url="http://127.0.0.1") as client:
        assert client.get("/api/apps").json() == [{"id": "a"}]
        assert client.post("/api/apps/remove", json={"id": "a"}).status_code == 403
        assert client.post("/api/apps/remove", json={"id": "a"}, headers=mine).json() == {"removed": "A"}
        assert client.post("/api/apps/remove", json={"id": "b"}, headers=mine).status_code == 400


def test_server_info_is_the_cheap_reading(tmp_path, monkeypatch):
    monkeypatch.setattr(system, "info", lambda: {"os": "x"})
    app = create_app(Collector(), Store(), interval=60, web=tmp_path)
    with TestClient(app, base_url="http://127.0.0.1") as client:
        assert client.get("/api/info").json() == {"os": "x"}


def test_incidents_explains_only_known_events():
    events = [
        {"p": "disk", "i": 153, "t": 10}, {"p": "disk", "i": 153, "t": 30},
        {"p": "storahci", "i": 129, "t": 20},
        {"p": "Application Hang", "i": 1002, "t": 5, "a": "jogo.exe"},
        {"p": "Hyper-V", "i": 129, "t": 99},
    ]
    result = incidents.investigate(7, lambda _: json.dumps(events))
    assert [i["level"] for i in result["items"]] == ["problema", "atencao", "atencao"]
    assert result["items"][1]["count"] == 2 and result["items"][1]["last"] == 30
    assert result["items"][2]["title"].endswith("jogo.exe")
    assert incidents.investigate(7, lambda _: "")["items"] == []
    assert incidents.investigate(7, lambda _: json.dumps(events[0]))["items"][0]["count"] == 1
    assert incidents.investigate(7, lambda _: "lixo")["available"] is False


def test_xray_sums_by_folder_and_stops_on_time(tmp_path):
    (tmp_path / "videos" / "a").mkdir(parents=True)
    (tmp_path / "videos" / "a" / "grande.bin").write_bytes(b"x" * 100)
    (tmp_path / "solto.txt").write_bytes(b"x" * 5)
    result = storage.xray(tmp_path, top=1)
    assert result["total"] == 105 and not result["partial"]
    assert result["folders"] == [{"name": "videos", "bytes": 100}]
    assert result["files"][0]["path"].endswith("grande.bin")
    ticks = iter([0, 100, 100])
    assert storage.xray(tmp_path, clock=lambda: next(ticks))["partial"]


def test_network_counts_remote_connections(monkeypatch):
    link = types.SimpleNamespace
    totals = iter([link(bytes_recv=0, bytes_sent=0), link(bytes_recv=2000, bytes_sent=500)])
    monkeypatch.setattr(network.psutil, "net_io_counters", lambda: next(totals))
    live = network.psutil.CONN_ESTABLISHED
    conns = [
        link(status=live, pid=os.getpid(), raddr=link(ip="8.8.8.8")),
        link(status=live, pid=os.getpid(), raddr=link(ip="127.0.0.1")),
        link(status="LISTEN", pid=os.getpid(), raddr=()),
    ]
    monkeypatch.setattr(network.psutil, "net_connections", lambda kind: conns)
    result = network.snapshot(wait=0)
    assert result["down"] == 2000 and result["up"] == 500 and result["programs"][0]["connections"] == 1


def test_server_new_readings(tmp_path, monkeypatch):
    monkeypatch.setattr(incidents, "investigate", lambda: {"items": []})
    monkeypatch.setattr(network, "snapshot", lambda: {"down": 0})
    monkeypatch.setattr(storage, "xray", lambda root: {"root": str(root)})
    app = create_app(Collector(), Store(), interval=60, web=tmp_path)
    mine = {"X-Nexus": "painel"}
    with TestClient(app, base_url="http://127.0.0.1") as client:
        assert client.get("/api/incidents").json() == {"items": []}
        assert client.get("/api/network").json() == {"down": 0}
        assert client.get("/api/storage").status_code == 403
        assert client.get("/api/storage", headers=mine).status_code == 200
        assert client.get("/api/storage?root=C:/Windows", headers=mine).status_code == 400


def noon(day, hour=12):
    """Horário local, para os testes valerem em qualquer fuso."""
    return datetime(2026, 3, day, hour).timestamp()


def record(store, start, cpu=10, memoria=40, disco=60, temperatura=None, count=40):
    for i in range(count):
        store.save(Sample(start + i, cpu, memoria, disco, temperatura), [])


def test_health_says_what_changed_between_days():
    store = Store()
    record(store, noon(10), memoria=40, temperatura=50)
    record(store, noon(12), memoria=55, temperatura=52)
    alert = diagnose("memoria", "limite", Sample(noon(12), 1, 99, 1), None)
    store.save(Sample(noon(12, 13), 10, 55, 60), [alert])
    days = health.summarize(store.hours(), store.events())["dias"]
    assert [p["label"] for p in days["points"]] == ["10/03", "11/03", "12/03"]
    first, gap, last = days["points"]
    assert gap["cpu"] is None and gap["count"] == 0
    assert first["temperatura"] == 50 and first["alertas"] == 0
    assert last["alertas"] == 1 and last["avisos"] == [alert.title]
    assert days["phrase"] == (
        "Em 12/03, a memória ficou mais ocupada: média de 55%, 15 pontos acima dos dias anteriores. "
        "Alertas: 1, contra 0 nos dias anteriores."
    )


def test_health_compares_recent_hours_and_keeps_only_a_day():
    store = Store()
    record(store, noon(9), cpu=90)
    for hour in (8, 9, 10, 11):
        record(store, noon(10, hour), cpu=60 if hour < 10 else 20)
    hours = health.summarize(store.hours(), [])["horas"]
    assert len(hours["points"]) == health.HOURS
    assert "o processador trabalhou menos: média de 20%" in hours["phrase"]
    assert hours["phrase"].startswith("Nas últimas 2 horas com leitura")
    assert hours["points"][-1]["temperatura"] is None


def test_health_without_change_or_without_enough_data():
    store = Store()
    assert health.summarize(store.hours(), [])["dias"] == {"points": [], "phrase": None}
    record(store, noon(10))
    record(store, noon(11, 8), count=5)  # poucas leituras não representam um dia
    days = health.summarize(store.hours(), [])["dias"]
    assert days["phrase"] is None and days["points"][1]["cpu"] is None
    record(store, noon(11, 9), temperatura=90)
    summary = health.summarize(store.hours(), [])
    assert "parecido com o dos dias anteriores" in summary["dias"]["phrase"]
    assert summary["horas"]["phrase"].startswith("Na última hora")


def test_old_database_keeps_working(tmp_path):
    path = tmp_path / "antigo.db"
    old = sqlite3.connect(path)
    old.executescript(
        "CREATE TABLE samples(t REAL PRIMARY KEY, cpu REAL, memoria REAL, disco REAL);"
        "CREATE TABLE events(metric TEXT, kind TEXT, start REAL, end REAL, title TEXT,"
        " explanation TEXT, action TEXT, PRIMARY KEY(metric, kind, start));"
    )
    with old:
        old.executemany("INSERT INTO samples VALUES(?,?,?,?)", [(noon(10) + i, 10, 40, 60) for i in range(40)])
    old.close()
    store = Store(path)
    assert store.hours()[0]["temperatura"] is None
    record(store, noon(11), temperatura=55)
    assert [h["temperatura"] for h in store.hours()] == [None, 55]
    store.save(Sample(noon(30), 1, 1, 1), [])  # passada uma semana, tudo o que é velho sai
    assert store.db.execute("SELECT COUNT(*) FROM temperatures").fetchone() == (0,)
    store.db.close()


def test_server_health(tmp_path):
    store = Store()
    record(store, noon(10))
    app = create_app(Collector(), store, interval=60, web=tmp_path)
    with TestClient(app, base_url="http://127.0.0.1") as client:
        assert client.get("/api/health").json()["dias"]["points"]
