"""Instalar, atualizar e desinstalar programas pelo winget e pelo desinstalador de cada um."""

import re
import subprocess

from . import winrun
from .winrun import ToolError

VALID_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9.+_-]{1,100}$")
WINGET = ["--accept-source-agreements", "--disable-interactivity"]

# kit: [(id do winget, nome)]
KITS = {
    "Essencial": [("Google.Chrome", "Google Chrome"), ("7zip.7zip", "7-Zip"), ("VideoLAN.VLC", "VLC"), ("SumatraPDF.SumatraPDF", "SumatraPDF"), ("Mozilla.Firefox", "Firefox")],
    "Escritório": [("TheDocumentFoundation.LibreOffice", "LibreOffice"), ("Zoom.Zoom", "Zoom"), ("Adobe.Acrobat.Reader.64-bit", "Adobe Reader"), ("Notepad++.Notepad++", "Notepad++")],
    "Programador": [("Git.Git", "Git"), ("Microsoft.VisualStudioCode", "VS Code"), ("OpenJS.NodeJS.LTS", "Node.js LTS"), ("Python.Python.3.13", "Python"), ("Microsoft.WindowsTerminal", "Windows Terminal")],
    "Gamer": [("Valve.Steam", "Steam"), ("EpicGames.EpicGamesLauncher", "Epic Games"), ("Discord.Discord", "Discord")],
    "Criador": [("OBSProject.OBSStudio", "OBS Studio"), ("GIMP.GIMP", "GIMP"), ("Audacity.Audacity", "Audacity"), ("KDE.Kdenlive", "Kdenlive")],
    "Técnico": [("CPUID.CPU-Z", "CPU-Z"), ("CrystalDewWorld.CrystalDiskInfo", "CrystalDiskInfo"), ("REALiX.HWiNFO", "HWiNFO"), ("Rufus.Rufus", "Rufus")],
}


def table(text: str) -> list[dict]:
    """Lê a tabela do winget pelas colunas do cabeçalho, em qualquer idioma."""
    lines = [line.split("\r")[-1].rstrip() for line in text.splitlines()]
    for index, line in enumerate(lines):
        if index and len(line) > 10 and set(line) == {"-"}:
            header = lines[index - 1]
            break
    else:
        return []
    starts = [m.start() for m in re.finditer(r"\S+", header)]
    rows = []
    for line in lines[index + 1:]:
        cells = [line[a:b].strip() for a, b in zip(starts, starts[1:] + [None])]
        # O rodapé ("2 atualizações disponíveis") não tem um id válido na segunda coluna.
        if len(cells) < 3 or not cells[2] or line[starts[1] - 1:starts[1]] != " " or not VALID_ID.match(cells[1]):
            continue
        rows.append({"name": cells[0], "id": cells[1], "version": cells[2], "available": cells[3] if len(cells) > 3 else ""})
    return rows


def search(term: str, run=winrun.run) -> list[dict]:
    term = term.strip()
    if len(term) < 2:
        return []
    return table(run(["winget", "search", "--query", term[:60], "--source", "winget", "--count", "30", *WINGET], 90, False))


def upgrades(run=winrun.run) -> list[dict]:
    rows = table(run(["winget", "upgrade", *WINGET], 120, False))
    return [r for r in rows if r["available"]]


def each(ids: list[str], verb: str, run=winrun.run, report=lambda _: None) -> str:
    """Um por vez, para um que falhar não levar os outros."""
    if bad := [i for i in ids if not VALID_ID.match(i)]:
        raise ToolError(f"identificador inválido: {bad[0]}")
    failed = []
    for number, package in enumerate(ids, 1):
        report(f"{number} de {len(ids)}: {package}")
        extra = ["--accept-package-agreements"] if verb in ("install", "upgrade") else []
        try:
            run(["winget", verb, "--id", package, "--exact", "--silent", *extra, *WINGET], 1800)
        except ToolError:
            failed.append(package)
    done = len(ids) - len(failed)
    words = {"install": "instalados", "upgrade": "atualizados"}[verb]
    return f"{done} de {len(ids)} {words}." + (f" Não deu certo: {', '.join(failed)}." if failed else "")


UNINSTALL = r"Software\Microsoft\Windows\CurrentVersion\Uninstall"


def installed(reg=None) -> list[dict]:
    """Os programas que o próprio Windows lista em Aplicativos instalados."""
    if reg is None:
        try:
            import winreg as reg
        except ImportError:
            return []
    found = {}
    places = [(reg.HKEY_LOCAL_MACHINE, UNINSTALL), (reg.HKEY_LOCAL_MACHINE, UNINSTALL.replace("Software", r"Software\WOW6432Node")), (reg.HKEY_CURRENT_USER, UNINSTALL)]
    for hive, path in places:
        try:
            with reg.OpenKey(hive, path) as root:
                keys = [reg.EnumKey(root, i) for i in range(reg.QueryInfoKey(root)[0])]
        except OSError:
            continue
        for key in keys:
            try:
                with reg.OpenKey(hive, rf"{path}\{key}") as handle:
                    values = {reg.EnumValue(handle, i)[0]: reg.EnumValue(handle, i)[1] for i in range(reg.QueryInfoKey(handle)[1])}
            except OSError:
                continue
            name, command = values.get("DisplayName"), values.get("UninstallString")
            if not name or not command or values.get("SystemComponent") == 1 or values.get("ParentKeyName"):
                continue
            found.setdefault(name, {"id": f"{key}", "name": name, "publisher": str(values.get("Publisher", "")),
                                    "size": int(values.get("EstimatedSize", 0) or 0) * 1024, "command": str(command)})
    return sorted(found.values(), key=lambda p: p["name"].lower())


def launch(command: str, run=subprocess.run) -> None:
    """Abre o desinstalador; se ele exigir administrador, passa pelo cmd, que faz o Windows perguntar."""
    try:
        run(command, timeout=1800)
    except OSError as error:
        if getattr(error, "winerror", None) != 740:
            raise
        # O cmd não entende caminho com espaço sem aspas.
        quoted = command if command.startswith('"') else re.sub(r"^(.+?\.exe)", r'"\1"', command, count=1, flags=re.IGNORECASE)
        if run(quoted, shell=True, timeout=1800).returncode:
            raise ToolError("o desinstalador não abriu") from error


def uninstall(ids: list[str], programs: list[dict], start=launch, report=lambda _: None) -> str:
    """Abre o desinstalador oficial de cada programa; é ele que pergunta e apaga."""
    by_id = {p["id"]: p for p in programs}
    if any(i not in by_id for i in ids):
        raise ToolError("a lista mudou: atualize e marque de novo")
    failed = []
    for number, key in enumerate(ids, 1):
        report(f"{number} de {len(ids)}: siga a janela de {by_id[key]['name']}")
        try:
            start(by_id[key]["command"])
        except (OSError, subprocess.SubprocessError, ToolError):
            failed.append(by_id[key]["name"])
    if failed:
        raise ToolError(f"não abriu o desinstalador de {', '.join(failed)}")
    return "Desinstaladores encerrados. A lista mostra o que ainda está instalado."
