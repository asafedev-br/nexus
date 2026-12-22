import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from nexus import diag, duplicates, journal, pc, programs, recovery, toolbox, tweaks, winrun
from nexus.server import create_app
from nexus.store import Store
from nexus.winrun import ToolError

PANEL = {"x-nexus": "painel"}


class Reg:
    """Registro de mentira, só na memória."""

    HKEY_CURRENT_USER, HKEY_LOCAL_MACHINE, KEY_SET_VALUE, REG_DWORD, REG_SZ = "U", "M", 2, 4, 1

    def __init__(self):
        self.data: dict = {}

    class Key:
        def __init__(self, path):
            self.path = path

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

    def OpenKey(self, hive, path, *_):
        if not any(k == path or k.startswith(path + "\\") for h, k in self.data if h == hive):
            raise OSError
        return self.Key((hive, path))

    def CreateKeyEx(self, hive, path, *_):
        self.data.setdefault((hive, path), {})
        return self.Key((hive, path))

    def QueryValueEx(self, key, name):
        values = self.data.get(key.path, {})
        if name not in values:
            raise OSError
        return values[name]

    def SetValueEx(self, key, name, _, kind, value):
        self.data[key.path][name] = (value, kind)

    def DeleteValue(self, key, name):
        if name not in self.data[key.path]:
            raise FileNotFoundError
        del self.data[key.path][name]

    def QueryInfoKey(self, key):
        hive, path = key.path
        children = self._children(hive, path)
        return (len(children), len(self.data.get(key.path, {})))

    def _children(self, hive, path):
        return sorted({k[len(path) + 1:].split("\\")[0] for h, k in self.data if h == hive and k.startswith(path + "\\")})

    def EnumKey(self, key, index):
        return self._children(*key.path)[index]

    def EnumValue(self, key, index):
        name, (value, kind) = list(self.data[key.path].items())[index]
        return name, value, kind


def test_tweak_applies_and_goes_back_to_what_was_there(tmp_path):
    reg, log = Reg(), tmp_path / "log.json"
    reg.data[("U", tweaks.ADV)] = {"HideFileExt": (1, 4)}
    tweaks.apply("extensoes", reg, log)
    tweaks.apply("sugestoes", reg, log)
    tweaks.apply("extensoes", reg, log)  # repetir não anota de novo
    assert tweaks.applied("extensoes", reg) and len(journal.read(log)) == 2
    assert recovery.undo([e["id"] for e in journal.read(log)], log, reg) == "2 mudança(s) desfeita(s)."
    assert reg.data[("U", tweaks.ADV)]["HideFileExt"] == (1, 4)
    assert reg.data[("U", tweaks.CDM)] == {} and journal.read(log) == []


def test_tweaks_never_touch_protection():
    text = str(tweaks.TWEAKS).lower()
    assert not any(word in text for word in ("defender", "firewall", "enablelua", "smartscreen", "windowsupdate", "hkey_local"))


def test_undo_startup(tmp_path):
    log, calls = tmp_path / "log.json", []
    journal.add("inicializacao", "Chat desligado", {"item": "user:Chat", "enabled": True}, log)
    assert "Inicialização" in recovery.changes(log)[0]["detail"]
    recovery.undo([journal.read(log)[0]["id"]], log, set_startup=lambda *a: calls.append(a))
    assert calls == [("user:Chat", True)]


def test_duplicates_keep_one_copy(tmp_path):
    for name in ("a.bin", "b.bin", "c.bin"):
        (tmp_path / name).write_bytes(b"x" * 1000)
    (tmp_path / "d.bin").write_bytes(b"y" * 1000)
    groups = duplicates.find([tmp_path], minimum=10)
    assert [len(g) for g in groups] == [3]
    a, b, c = sorted(str(p) for p in groups[0])
    with pytest.raises(ToolError):
        duplicates.remove([a, b, c], groups, trash=Path.unlink)
    with pytest.raises(ToolError):
        duplicates.remove([str(tmp_path / "d.bin")], groups, trash=Path.unlink)
    assert duplicates.remove([b, c], groups, trash=Path.unlink) == 2
    assert Path(a).exists() and not Path(b).exists()


def test_duplicates_changed_file_is_not_removed(tmp_path):
    (tmp_path / "a.bin").write_bytes(b"x" * 100)
    (tmp_path / "b.bin").write_bytes(b"x" * 100)
    groups = duplicates.find([tmp_path], minimum=1)
    (tmp_path / "b.bin").write_bytes(b"z" * 100)
    with pytest.raises(ToolError):
        duplicates.remove([str(tmp_path / "b.bin")], groups, trash=Path.unlink)


WINGET = """  - \rName           Id             Version  Available Source
-------------------------------------------------------
7-Zip          7zip.7zip      24.09    26.06     winget
Git            Git.Git        2.54     2.56      winget
2 upgrades available.
"""


def test_winget_table_and_batch():
    rows = programs.upgrades(run=lambda *_: WINGET)
    assert [r["id"] for r in rows] == ["7zip.7zip", "Git.Git"]
    assert programs.search("x") == [] and len(programs.search("zip", run=lambda *_: WINGET)) == 2
    calls = []

    def run(args, _timeout):
        calls.append(args)
        if "Git.Git" in args:
            raise ToolError("falhou")
        return ""

    message = programs.each(["7zip.7zip", "Git.Git"], "upgrade", run=run)
    assert "1 de 2 atualizados" in message and "Git.Git" in message and calls[0][:3] == ["winget", "upgrade", "--id"]
    with pytest.raises(ToolError):
        programs.each(["a & del"], "install", run=run)


def test_installed_programs_and_uninstall():
    reg = Reg()
    base = programs.UNINSTALL
    reg.data[("M", base + r"\app")] = {"DisplayName": ("Jogo", 1), "UninstallString": ("remover.exe", 1), "EstimatedSize": (2048, 4)}
    reg.data[("M", base + r"\sys")] = {"DisplayName": ("Peça", 1), "UninstallString": ("x", 1), "SystemComponent": (1, 4)}
    found = programs.installed(reg)
    assert [(p["name"], p["size"]) for p in found] == [("Jogo", 2048 * 1024)]
    opened = []
    programs.uninstall(["app"], found, start=opened.append)
    assert opened == ["remover.exe"]
    with pytest.raises(ToolError):
        programs.uninstall(["sys"], found, start=opened.append)


def test_pc_reports():
    answers = {"os": "Windows 11", "build": "1", "cpu": "CPU", "cores": 6, "threads": 12, "board": "B", "ram": 16, "modules": 1, "speed": 3200, "gpu": "G", "disks": "SSD"}
    assert pc.summary(lambda _: json.dumps(answers))[3]["detail"].startswith("16 GB")
    disks = pc.disk_health(lambda _: json.dumps([{"name": "A", "size": 500 * pc.GB, "type": "SSD", "health": "Healthy", "temp": 40, "wear": 3, "hours": 10}, {"name": "B", "health": "Warning"}]))
    assert [d["badge"] for d in disks] == ["Saudável", "Atenção"]
    assert pc.volumes(lambda _: json.dumps({"letter": "C", "size": pc.GB, "free": 0, "type": "SSD"}))[0]["badge"] == "TRIM"
    assert pc.drivers(lambda _: "") == [] and pc.drivers(lambda _: json.dumps({"Name": "X", "ConfigManagerErrorCode": 28}))[0]["detail"] == "sem driver instalado"
    ran = []
    assert "2 disco" in pc.optimize(["C", "D"], run=ran.append) and "Optimize-Volume -DriveLetter C" in ran[0]
    with pytest.raises(ToolError):
        pc.optimize(["C; x"], run=ran.append)
    w = pc.windows11(lambda _: json.dumps({"ram": 2, "disk": 100, "cores": 4, "mhz": 2000, "width": 64, "uefi": True, "secure": False, "tpm": "-TPM Version: 2.0"}))
    assert [r["badge"] == "Atende" for r in w] == [True, False, True, True, False, True]


def test_battery():
    xml = ('<BatteryReport xmlns="http://schemas.microsoft.com/battery/2012"><Batteries><Battery>'
           "<DesignCapacity>50000</DesignCapacity><FullChargeCapacity>35000</FullChargeCapacity><CycleCount>300</CycleCount>"
           "</Battery></Batteries></BatteryReport>")
    assert pc.parse_battery(xml)[0]["badge"] == "70%"

    def run(args, _timeout):
        Path(args[-1]).write_text(xml, encoding="utf-8")

    assert len(pc.battery(run)) == 1


def test_internet_and_dns(tmp_path):
    assert diag.ping("x", run=lambda *_: "tempo=10ms\ntime=20 ms")["ms"] == 15
    assert diag.ping("x", run=lambda *_: "esgotado")["loss"] == 100
    assert diag.gateway(lambda _: json.dumps({"NextHop": "192.168.0.1"})) == "192.168.0.1" and diag.gateway(lambda _: "") == ""
    rows = diag.internet(run=lambda *_: "tempo=5ms " * 6, run_ps=lambda _: json.dumps({"NextHop": "10.0.0.1"}), speed=lambda up: 1.0 if up else 9.0, dns=lambda: 12, file=tmp_path / "net.json")
    assert rows[0]["detail"] == "Conexão estável." and rows[-2]["detail"].startswith("9.0")
    ok, slow, dead = {"ms": 5, "loss": 0}, {"ms": 200, "loss": 0}, {"ms": None, "loss": 100}
    assert "provedor" in diag.verdict(ok, dead) and "cabo" in diag.verdict(dead, dead)
    assert "roteador" in diag.verdict(slow, ok) and "provedor" in diag.verdict(ok, slow)
    assert diag.dns_options(lambda *_: "tempo=9ms")[0]["badge"] == "Mais rápido"
    ran = []
    log = tmp_path / "log.json"
    before = lambda _: json.dumps({"index": 7, "servers": "9.9.9.9,2620:fe::fe"})
    diag.set_dns("Google", run=ran.append, run_ps=before, log=log)
    diag.reset_dns(run=ran.append, run_ps=before, log=log)
    assert "8.8.8.8" in ran[0] and "ResetServerAddresses" in ran[1] and len(journal.read(log)) == 2
    recovery.undo([journal.read(log)[0]["id"]], log, set_dns=lambda b: diag.restore_dns(b, ran.append))
    assert "InterfaceIndex 7 -ServerAddresses ('9.9.9.9','2620:fe::fe')" in ran[-1]
    diag.restore_dns([{"index": 2, "servers": None}], ran.append)
    assert "-ResetServerAddresses" in ran[-1]
    with pytest.raises(ToolError):
        diag.set_dns("x", run=ran.append)



def test_benchmark_compares_with_the_last_one(tmp_path):
    speeds = lambda: dict(diag.REFERENCE)
    first = diag.benchmark(measure=speeds, file=tmp_path / "b.json")
    second = diag.benchmark(measure=speeds, file=tmp_path / "b.json")
    assert first[0]["badge"] == "1000" and "Antes: 1000" in second[0]["detail"]
    assert set(diag.measure(size=2, seconds=0.01)) == set(diag.REFERENCE)


def test_transfer_counts_bytes():
    class Answer:
        def __init__(self):
            self.left = 3

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def read(self, *_):
            self.left -= 1
            return b"x" * 1000 if self.left > 0 else b""

    for upload in (True, False):
        assert diag.transfer(upload, seconds=0.01, opener=lambda *_a, **_k: Answer()) >= 0


def test_recovery_actions(tmp_path):
    ran = []
    admin = lambda script, *_: ran.append(script) or "linha\nfim"
    assert "fim" in recovery.repair(["sfc", "dns"], run=admin, admin=admin)
    assert len(recovery.repairs()) == len(recovery.REPAIRS)
    with pytest.raises(ToolError):
        recovery.repair(["x"], run=admin, admin=admin)
    assert recovery.restore_points(lambda _: "01/01/2026 10:00|Antes")[0]["label"] == "Antes"
    assert "24 horas" in recovery.create_point(admin)
    with pytest.raises(ToolError, match="NÃO formate"):  # o comando "passou" sem copiar nada
        recovery.backup(["drivers"], tmp_path / "vazio", run=admin)

    def copies(script):
        ran.append(script)
        folder = next((tmp_path / "ok").iterdir())
        (folder / "drivers" / "a.inf").write_text("x")
        (folder / "wifi" / "casa.xml").write_text("x")

    message = recovery.backup(["drivers", "wifi"], tmp_path / "ok", run=copies)
    assert "1 drivers e 1 redes" in message and "senhas" in message and "pnputil" in ran[-1] and "netsh wlan export" in ran[-1]
    failed = lambda *_: "acesso negado\nNEXUS-CODIGO=5"
    assert "código 5" in recovery.repair(["sfc"], run=failed, admin=failed)
    with pytest.raises(ToolError):
        recovery.backup([], tmp_path, run=admin)


def test_winrun():
    import sys

    assert winrun.run([sys.executable, "-c", "print('oi')"]).strip() == "oi"
    with pytest.raises(ToolError):
        winrun.run([sys.executable, "-c", "raise SystemExit(2)"])
    with pytest.raises(ToolError):
        winrun.run(["nao-existe-mesmo"])
    with pytest.raises(ToolError):
        winrun.run([sys.executable, "-c", "import time; time.sleep(5)"], timeout=0.2)
    assert winrun.quote("a'b") == "'a''b'" and winrun.decode("ã".encode()) == "ã"
    assert winrun.elevated("x", run_ps=lambda *_: "") == ""

    def denied(*_):
        raise ToolError("x")

    with pytest.raises(ToolError, match="administrador"):
        winrun.elevated("x", run_ps=denied)


def test_box_runs_tasks_and_reports_errors(monkeypatch):
    box = toolbox.Box()

    def finish(*args, **kwargs):
        state = box.start(*args, **kwargs)
        box.threads[args[0]].join(10)
        return state

    assert [r["id"] for r in finish("reparar")["rows"]][0] == "verificar"
    assert finish("backup")["rows"][1]["id"] == "wifi"
    assert finish("instalar")["rows"]
    assert "desconhecido" in finish("ajustes", "aplicar", ["x"])["error"]
    assert "ação" in finish("ficha", "apagar")["error"]
    monkeypatch.setattr(programs, "installed", lambda: 1 / 0)
    assert "ZeroDivisionError" in finish("desinstalar")["error"]
    monkeypatch.setattr(programs, "upgrades", lambda: [{"name": "a", "id": "b.c", "version": "1", "available": "2"}])
    assert finish("atualizar")["rows"][0]["detail"] == "1 para 2"
    monkeypatch.setattr(programs, "each", lambda ids, verb, report: verb)
    assert finish("atualizar", "atualizar", ["b.c"])["message"] == "upgrade"
    assert finish("instalar", "instalar", ["b.c"])["message"] == "install"
    with pytest.raises(ToolError):
        box.start("nada")
    box.states["ficha"] = {"running": True}
    with pytest.raises(ToolError):
        box.start("ficha")


def test_tool_endpoints_only_answer_the_panel(tmp_path):
    class Still:
        def sample(self):
            raise RuntimeError

    with TestClient(create_app(Still(), Store(tmp_path / "n.db"), web=tmp_path), base_url="http://127.0.0.1") as client:
        assert client.get("/api/tools/reparar").status_code == 403
        assert client.post("/api/tools/reparar", json={}).status_code == 403
        assert client.get("/api/tools/nada", headers=PANEL).status_code == 404
        assert client.post("/api/tools/nada", json={}, headers=PANEL).status_code == 400
        assert client.post("/api/tools/reparar", json={}, headers=PANEL).status_code == 200
        assert client.get("/api/tools/reparar", headers=PANEL).json()["actions"][0]["id"] == "executar"


def test_box_sends_each_action_to_the_right_place(monkeypatch, tmp_path):
    monkeypatch.setattr(journal, "path", lambda: tmp_path / "log.json")
    box, seen = toolbox.Box(), []
    note = lambda name, result="ok": lambda *a, **k: seen.append(name) or result
    fakes = [
        (tweaks, "apply", None), (tweaks, "applied", True), (recovery, "undo", "desfeito"), (duplicates, "remove", 1),
        (duplicates, "find", []), (programs, "uninstall", "ok"), (programs, "installed", []), (programs, "search", [{"name": "A", "id": "a.b", "version": "1"}]),
        (pc, "optimize", "ok"), (pc, "summary", []), (diag, "set_dns", "ok"), (diag, "reset_dns", "ok"), (diag, "internet", []), (diag, "dns_options", []),
        (diag, "benchmark", []), (recovery, "repair", "ok"), (recovery, "create_point", "ok"), (recovery, "restore_points", []), (recovery, "backup", "ok"),
    ]
    for module, name, result in fakes:
        monkeypatch.setattr(module, name, note(name, result))
    report = lambda _: None
    for tool in ("ajustes", "duplicados", "desinstalar", "ficha", "internet", "dns", "benchmark", "pontos", "desfazer"):
        assert isinstance(box.rows(tool, "", report), list)
    assert box.rows("instalar", "zip", report)[0]["id"] == "a.b"
    with pytest.raises(ToolError):  # nada aplicado pelo NEXUS: não há o que voltar
        box.act("ajustes", "voltar", ["extensoes"], report)
    journal.add("ajuste", tweaks.TWEAKS["extensoes"][1], {"before": []})
    for tool, key, ids in [
        ("ajustes", "aplicar", ["extensoes"]), ("ajustes", "voltar", ["extensoes"]), ("duplicados", "lixeira", ["a"]), ("desinstalar", "desinstalar", ["a"]),
        ("otimizar", "otimizar", ["C"]), ("dns", "trocar", ["Google"]), ("dns", "automatico", []), ("reparar", "executar", ["dns"]),
        ("pontos", "criar", []), ("desfazer", "desfazer", ["1"]), ("backup", "salvar", ["wifi"]),
    ]:
        assert box.act(tool, key, ids, report)
    with pytest.raises(ToolError):
        box.act("dns", "trocar", ["a", "b"], report)
    assert {"apply", "undo", "remove", "uninstall", "optimize", "set_dns", "reset_dns", "repair", "create_point", "backup"} <= set(seen)


def test_failures_do_not_pass_as_success(tmp_path):
    (tmp_path / "a.bin").write_bytes(b"x" * 100)
    (tmp_path / "b.bin").hardlink_to(tmp_path / "a.bin")  # o mesmo arquivo com dois nomes
    assert duplicates.find([tmp_path], minimum=1) == []

    log = tmp_path / "log.json"
    log.write_text("{estragado", encoding="utf-8")
    assert journal.read(log) == [] and log.with_suffix(".corrompido").exists()

    class Locked(Reg):
        def SetValueEx(self, key, name, *rest):
            raise PermissionError

    with pytest.raises(ToolError):
        tweaks.apply("extensoes", Locked(), log)
    assert journal.read(log) == []

    journal.add("inicializacao", "Chat", {"item": "x", "enabled": True}, log)

    def refuse(*_):
        raise ValueError

    with pytest.raises(ToolError, match="Chat"):
        recovery.undo([journal.read(log)[0]["id"]], log, set_startup=refuse)
    assert len(journal.read(log)) == 1

    calls = []

    class Done:
        returncode = 0

    def run(command, shell=False, timeout=0):
        calls.append((command, shell))
        if not shell:
            error = OSError()
            error.winerror = 740
            raise error
        return Done()

    programs.launch(r"C:\Program Files\Jogo\unins.exe /S", run)
    assert calls[-1] == ('"C:\\Program Files\\Jogo\\unins.exe" /S'.replace("\\\\", "\\"), True)
    broken = [{"id": "a", "name": "Quebrado", "command": "x"}]
    with pytest.raises(ToolError, match="Quebrado"):
        programs.uninstall(["a"], broken, start=refuse_start)


def refuse_start(_):
    raise OSError


def test_extras(tmp_path):
    from nexus import apps, extras

    assert set(sum(tweaks.PROFILES.values(), [])) <= set(tweaks.TWEAKS) and len(tweaks.TWEAKS) >= 45
    reg = Reg()
    tweaks.apply("menus", reg, tmp_path / "t.json")
    assert reg.data[("U", r"Control Panel\Desktop")]["MenuShowDelay"] == ("100", reg.REG_SZ)

    found = extras.problems(scan=lambda: [{"id": "u", "bytes": 10**9}], upgrades=lambda: [{"name": "A"}], applied=lambda _: False,
                            disks=lambda: [{"label": "X", "level": "bad"}], drivers=lambda: [{"label": "Y", "detail": "d", "level": "bad"}])
    assert [r.get("id") for r in found] == ["limpar", "atualizar", "ajustes", None, None]

    def denied():
        raise ToolError("x")

    applied = []
    text = extras.fix(["limpar", "ajustes", "atualizar"], scan=lambda: [{"id": "u"}], clean=lambda ids: {"removed": 3},
                      upgrades=lambda: [{"id": "a.b"}], each=lambda ids, verb, report: "1 de 1", apply=applied.append, point=denied)
    assert "Sem ponto" in text and "3 arquivos" in text and applied == []
    with pytest.raises(ToolError):
        extras.fix([])

    backup = tmp_path / "NEXUS-backup-2026"
    (backup / "drivers").mkdir(parents=True)
    (backup / "wifi").mkdir()
    ran = []
    with pytest.raises(ToolError, match="vazio"):
        extras.restore_backup([str(backup)], [backup], run=ran.append)
    (backup / "drivers" / "a.inf").write_text("x")
    (backup / "wifi" / "casa.xml").write_text("x")
    assert extras.backups([tmp_path]) == [backup] and "1 drivers, 1 redes" in extras.backup_rows([backup])[0]["detail"]
    good = lambda script: ran.append(script) or "NEXUS-DRIVERS=3010\nNEXUS-WIFI=1"
    assert "1 de 1 redes" in extras.restore_backup([str(backup)], [backup], run=good)
    assert "pnputil /add-driver" in ran[0] and "netsh wlan add profile" in ran[0]
    with pytest.raises(ToolError, match="NÃO entraram"):
        extras.restore_backup([str(backup)], [backup], run=lambda _: "NEXUS-DRIVERS=5\nNEXUS-WIFI=0")
    assert winrun.quote("Jo\u2019s") == "'Jo\u2019\u2019s'"
    one = "12345678-1234-1234-1234-123456789012"
    assert extras.new_drivers(lambda *_: json.dumps({"id": one, "title": "Video", "maker": "N"}))[0]["id"] == one
    assert extras.install_drivers([one], run=lambda s: ran.append(s) or "NEXUS-OK=1\nNEXUS-REINICIAR").endswith("Reinicie o computador.")
    assert "Checkpoint-Computer" in ran[-1] and one in ran[-1]
    for bad, out in ((["x'; calc"], ""), ([one], "NEXUS-OK=0")):
        with pytest.raises(ToolError):
            extras.install_drivers(bad, run=lambda _, o=out: o)
    with pytest.raises(ToolError):
        extras.restore_backup(["C:\\outra"], [backup], run=ran.append)

    place = tmp_path / "appdata"
    for name in ("Jogo Bom", "Outro", "Vivo"):
        (place / name).mkdir(parents=True)
    rows = extras.leftovers(["JogoBom", "Vivo"], [{"name": "Vivo"}], [place])
    assert [r["label"] for r in rows] == ["Jogo Bom"]
    journal.add("desinstalado", "Z", {"name": "Z"}, tmp_path / "j.json")
    assert extras.removed_programs(tmp_path / "j.json") == ["Z"] and recovery.changes(tmp_path / "j.json") == []

    assert [r["label"] for r in extras.boot_times(lambda _: "01/01 08:00|40000\nruim")] == ["40 segundos"]
    opened = []
    extras.video_site(run=lambda _: json.dumps({"Name": "NVIDIA RTX"}), open_page=opened.append)
    assert "nvidia.com" in opened[0]
    with pytest.raises(ToolError):
        extras.video_site(run=lambda _: "", open_page=opened.append)
    log = tmp_path / "apps.json"
    assert extras.removed_apps(log) == []
    log.write_text(json.dumps([{"name": "Clima", "t": 0, "id": "x"}]), encoding="utf-8")
    extras.open_store(["Clima"], log, opened.append)
    assert opened[-1].endswith("query=Clima")
    with pytest.raises(ToolError):
        extras.open_store(["x"], log, opened.append)
    assert apps.log_path().name == "aplicativos.json"


def test_box_routes_the_extra_tools(monkeypatch, tmp_path):
    from nexus import extras

    monkeypatch.setattr(journal, "path", lambda: tmp_path / "log.json")
    for name, result in [("problems", []), ("backups", []), ("backup_rows", []), ("leftovers", [{"id": "p"}]), ("boot_times", []), ("removed_apps", []),
                         ("fix", "ok"), ("new_drivers", []), ("install_drivers", "ok"), ("video_site", "ok"), ("restore_backup", "ok"), ("open_store", "ok")]:
        monkeypatch.setattr(extras, name, lambda *a, _r=result, **k: _r)
    listing = [{"id": "a", "name": "Jogo"}]
    monkeypatch.setattr(programs, "installed", lambda: [])
    monkeypatch.setattr(programs, "uninstall", lambda *a, **k: "ok")
    monkeypatch.setattr(duplicates, "recycle", lambda _: None)
    box = toolbox.Box()
    report = lambda _: None
    for tool in ("corrigir", "restaurar", "sobras", "boot", "removidos", "novos"):
        assert isinstance(box.rows(tool, "", report), list)
    for tool, key, ids in [("corrigir", "corrigir", ["limpar"]), ("novos", "instalar", ["x"]), ("drivers", "video", []),
                           ("restaurar", "restaurar", ["x"]), ("sobras", "lixeira", ["p"]), ("removidos", "loja", ["x"])]:
        assert box.act(tool, key, ids, report)
    box.found["desinstalar"] = listing
    box.act("desinstalar", "desinstalar", ["a"], report)
    assert journal.read()[-1]["label"] == "Jogo"


def test_shutdown_later():
    from nexus import extras

    ran = []
    assert len(extras.delays()) == 4
    assert "desliga às" in extras.shutdown_later(["3600"], run=ran.append) and ran[-1] == ["shutdown", "/s", "/t", "3600"]
    assert "cancelado" in extras.cancel_shutdown(run=ran.append) and ran[-1] == ["shutdown", "/a"]
    with pytest.raises(ToolError):
        extras.shutdown_later(["0"], run=ran.append)

    def nothing(_):
        raise ToolError("x")

    with pytest.raises(ToolError, match="agendado"):
        extras.cancel_shutdown(run=nothing)
    box = toolbox.Box()
    assert box.rows("desligar", "", None)[0]["id"] == "1800"
    for key in ("agendar", "cancelar"):
        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(extras, "shutdown_later", lambda ids: "ok")
            patch.setattr(extras, "cancel_shutdown", lambda: "ok")
            assert box.act("desligar", key, ["1800"], None) == "ok"
