"""Programas que abrem com o Windows: ligar e desligar sem apagar nada.

Usa a mesma marca do Gerenciador de Tarefas (StartupApproved), então o que for
desligado aqui aparece desligado lá e volta com um clique. Só mexe no que é do
usuário; o que vale para o computador todo aparece na lista, mas pede administrador.
"""

import os
import struct
import time
from pathlib import Path

RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
APPROVED = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved"


def _winreg():
    try:
        import winreg
    except ImportError:
        return None
    return winreg


def folder() -> Path:
    return Path(os.environ.get("APPDATA", "")) / r"Microsoft\Windows\Start Menu\Programs\Startup"


def _values(reg, hive, path: str) -> dict:
    try:
        with reg.OpenKey(hive, path) as key:
            found = (reg.EnumValue(key, i) for i in range(reg.QueryInfoKey(key)[1]))
            return {name: value for name, value, _ in found}
    except OSError:
        return {}


def _enabled(mark) -> bool:
    return not (mark and mark[0] & 1)  # primeiro byte ímpar: desligado


def entries(reg=None, start: Path | None = None) -> list[dict]:
    reg = reg or _winreg()
    if reg is None:
        return []
    start = start or folder()
    found = []
    for hive, kind, own in ((reg.HKEY_CURRENT_USER, "Run", True), (reg.HKEY_LOCAL_MACHINE, "Run", False)):
        marks = _values(reg, hive, rf"{APPROVED}\{kind}")
        for name in _values(reg, hive, RUN):
            found.append({"id": f"{'user' if own else 'machine'}:{name}", "name": name,
                          "enabled": _enabled(marks.get(name)), "editable": own})
    if start.is_dir():
        marks = _values(reg, reg.HKEY_CURRENT_USER, rf"{APPROVED}\StartupFolder")
        for item in start.iterdir():
            if item.name.lower() != "desktop.ini":
                found.append({"id": f"folder:{item.name}", "name": item.stem,
                              "enabled": _enabled(marks.get(item.name)), "editable": True})
    return sorted(found, key=lambda e: e["name"].lower())


def set_enabled(entry_id: str, enabled: bool, reg=None, start: Path | None = None) -> None:
    reg = reg or _winreg()
    entry = next((e for e in entries(reg, start) if e["id"] == entry_id), None)
    if entry is None or not entry["editable"]:
        raise ValueError("este item não pode ser mudado pelo NEXUS")
    source, name = entry_id.split(":", 1)
    kind = "StartupFolder" if source == "folder" else "Run"
    # 12 bytes: estado e, quando desligado, o instante em que foi desligado.
    when = 0 if enabled else int((time.time() + 11644473600) * 10**7)
    mark = struct.pack("<IQ", 2 if enabled else 3, when)
    with reg.CreateKeyEx(reg.HKEY_CURRENT_USER, rf"{APPROVED}\{kind}", 0, reg.KEY_SET_VALUE) as key:
        reg.SetValueEx(key, name, 0, reg.REG_BINARY, mark)
