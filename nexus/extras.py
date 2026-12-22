"""Corrigir tudo, restaurar backup, sobras, tempo de boot, drivers e apps removidos."""

import json
import os
import re
import time
from pathlib import Path

from . import apps, cleanup, journal, pc, programs, recovery, tweaks, winrun
from .pc import ask, row
from .winrun import ToolError


def problems(report=lambda _: None, scan=cleanup.scan, upgrades=programs.upgrades, applied=tweaks.applied, disks=pc.disk_health, drivers=pc.drivers) -> list[dict]:
    """Só o que precisa de atenção. O que o NEXUS sabe resolver vem com `id`."""
    rows = []
    report("procurando arquivos temporários")
    junk = scan()
    total = sum(j["bytes"] for j in junk)
    if total > 100 * 1024**2:
        rows.append(row("Arquivos temporários", "Podem sair sem perder nada seu.", "Limpar", "info", id="limpar", size=total))
    report("conferindo programas")
    try:
        old = upgrades()
    except ToolError:
        old = []
    if old:
        rows.append(row("Programas desatualizados", f"{len(old)} com versão nova: {', '.join(p['name'] for p in old[:4])}...", "Atualizar", "info", id="atualizar"))
    try:
        missing = [key for key in tweaks.LIGHT if not applied(key)]
    except ToolError:
        missing = []
    if missing:
        rows.append(row("Propaganda e rastreamento ligados", f"{len(missing)} ajustes do perfil Leve ainda não aplicados. Dá para desfazer.", "Ajustar", "info", id="ajustes"))
    report("conferindo discos e drivers")
    rows += [row(f"Disco {d['label']}", "O próprio disco avisa de problema: copie seus arquivos.", "Atenção", "bad") for d in disks() if d["level"] == "bad"]
    rows += [row(d["label"], d["detail"], "Ver em Drivers", "bad") for d in drivers() if d["level"] == "bad"]
    return rows


def fix(ids: list[str], report=lambda _: None, scan=cleanup.scan, clean=cleanup.clean, upgrades=programs.upgrades, each=programs.each,
        apply=tweaks.apply, point=recovery.create_point) -> str:
    if not ids or any(i not in ("limpar", "atualizar", "ajustes") for i in ids):
        raise ToolError("marque o que o NEXUS deve corrigir")
    done = []
    if "ajustes" in ids or "atualizar" in ids:
        report("criando ponto de restauração")
        try:
            point()
        except ToolError as error:  # sem rede de segurança, não muda nada no sistema
            done.append(f"Sem ponto de restauração ({error}): não mudei ajustes nem atualizei programas.")
            ids = [i for i in ids if i == "limpar"]
    if "limpar" in ids:
        report("limpando")
        result = clean([j["id"] for j in scan()])
        done.append(f"{result['removed']} arquivos temporários apagados.")
    if "ajustes" in ids:
        report("aplicando ajustes")
        for key in tweaks.LIGHT:
            apply(key)
        done.append("Ajustes do perfil Leve aplicados.")
    if "atualizar" in ids:
        done.append(each([p["id"] for p in upgrades()], "upgrade", report=report))
    return " ".join(done)


def backups(bases: list[Path] | None = None) -> list[Path]:
    """Pastas de backup em Documentos e na raiz de cada disco (pendrive)."""
    if bases is None:
        bases = [Path.home() / "Documents"] + [Path(f"{letter}:/") for letter in "DEFGHIJ"]
    found = []
    for base in bases:
        try:
            found += [p for p in base.glob("NEXUS-backup-*") if p.is_dir()]
        except OSError:
            continue
    return sorted(found, key=lambda p: p.name, reverse=True)


def backup_rows(found: list[Path]) -> list[dict]:
    mine = Path.home() / "Documents"
    return [row(p.name, f"{p.parent}: {len(list(p.rglob('*.inf')))} drivers, {len(list(p.glob('wifi/*.xml')))} redes Wi-Fi",
                "" if p.parent == mine else "Fora de Documentos: é seu?", "" if p.parent == mine else "bad", id=str(p)) for p in found]


def restore_backup(ids: list[str], found: list[Path], run=winrun.elevated, report=lambda _: None) -> str:
    if len(ids) != 1 or ids[0] not in {str(p) for p in found}:
        raise ToolError("marque um backup da lista")
    folder = Path(ids[0])
    drivers = any((folder / "drivers").rglob("*.inf"))
    networks = len(list((folder / "wifi").glob("*.xml")))
    if not drivers and not networks:
        raise ToolError("este backup está vazio")
    scripts = []
    if drivers:
        scripts.append(f"pnputil /add-driver {winrun.quote(folder / 'drivers' / '*.inf')} /subdirs /install | Out-Null; 'NEXUS-DRIVERS=' + $LASTEXITCODE")
    if networks:  # o laço fica no PowerShell: um comando por rede estouraria o limite de tamanho
        scripts.append(f"$ok=0; Get-ChildItem -LiteralPath {winrun.quote(folder / 'wifi')} -Filter *.xml | ForEach-Object {{ "
                       "netsh wlan add profile \"filename=$($_.FullName)\" user=all | Out-Null; if ($LASTEXITCODE -eq 0) { $ok++ } }; 'NEXUS-WIFI=' + $ok")
    report("devolvendo drivers e redes")
    out = dict(line.strip().split("=", 1) for line in run("; ".join(scripts)).splitlines() if line.strip().startswith("NEXUS-") and "=" in line)
    said, bad = [], False
    if drivers:  # 259: nada precisava mudar; 3010: falta reiniciar
        good = out.get("NEXUS-DRIVERS") in ("0", "259", "3010")
        said.append("Drivers devolvidos." if good else f"Os drivers NÃO entraram (código {out.get('NEXUS-DRIVERS', '?')}).")
        bad |= not good
    if networks:
        count = int(out.get("NEXUS-WIFI", "0") or 0)
        said.append(f"{count} de {networks} redes Wi-Fi devolvidas.")
        bad |= count < networks
    if bad:
        raise ToolError(" ".join(said))
    return " ".join(said) + " Reinicie o computador."


def plain(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower())


def leftovers(removed: list[str], installed: list[dict], places: list[Path] | None = None) -> list[dict]:
    """Pastas com o nome exato de um programa que o NEXUS desinstalou e que não está mais instalado."""
    places = places or [Path(os.environ[v]) for v in ("LOCALAPPDATA", "APPDATA", "PROGRAMDATA") if os.environ.get(v)]
    alive = {plain(p["name"]) for p in installed}
    wanted = {plain(n) for n in removed if len(plain(n)) >= 4} - alive - {"microsoft", "windows", "google", "temp", "packages"}
    rows = []
    for place in places:
        try:
            for folder in place.iterdir():
                if folder.is_dir() and not folder.is_symlink() and plain(folder.name) in wanted:
                    rows.append(row(folder.name, str(folder), "Sobra", "info", id=str(folder)))
        except OSError:
            continue
    return rows


def removed_programs(log: Path | None = None) -> list[str]:
    return [e["data"]["name"] for e in journal.read(log) if e["kind"] == "desinstalado"]


BOOT = """Get-WinEvent -FilterHashtable @{LogName='Microsoft-Windows-Diagnostics-Performance/Operational'; Id=100} -MaxEvents 10 | ForEach-Object {
$x=[xml]$_.ToXml(); $ms=($x.Event.EventData.Data | Where-Object Name -eq 'BootTime').'#text'; '{0}|{1}' -f $_.TimeCreated.ToString('dd/MM HH:mm'), $ms }"""


def boot_times(run=winrun.elevated) -> list[dict]:
    rows = []
    for line in run(BOOT).splitlines():
        when, _, ms = line.partition("|")
        if ms.strip().isdigit():
            seconds = round(int(ms) / 1000)
            rows.append(row(f"{seconds} segundos", f"Ligado em {when}", "Lento" if seconds > 90 else "", "bad" if seconds > 90 else "", value=seconds, when=when))
    return rows


SEARCH = """$s=New-Object -ComObject Microsoft.Update.Session; $f=$s.CreateUpdateSearcher().Search("IsInstalled=0 and Type='Driver'").Updates"""


def new_drivers(run=winrun.powershell) -> list[dict]:
    found = ask(SEARCH + "; @(foreach($u in $f){ [pscustomobject]@{id=$u.Identity.UpdateID; title=$u.Title; maker=$u.DriverManufacturer} })",
                lambda script: run(script, 600))
    return [row(d["title"], d.get("maker") or "", id=d["id"]) for d in found]


def install_drivers(ids: list[str], run=winrun.elevated, report=lambda _: None) -> str:
    """Só os marcados, com ponto de restauração antes."""
    if not ids or not all(re.fullmatch(r"[0-9a-fA-F-]{36}", i) for i in ids):
        raise ToolError("marque os drivers na lista")
    report("criando ponto de restauração e instalando; pode demorar")
    wanted = ",".join(winrun.quote(i) for i in ids)
    script = (recovery.POINT + "; " + SEARCH + f"; $want=@({wanted}); $c=New-Object -ComObject Microsoft.Update.UpdateColl; "
              "foreach($u in $f){ if($want -contains $u.Identity.UpdateID){ if(-not $u.EulaAccepted){$u.AcceptEula()}; [void]$c.Add($u) } }; "
              "if($c.Count -eq 0){ throw 'Os drivers marcados nao estao mais disponiveis.' }; "
              "$d=$s.CreateUpdateDownloader(); $d.Updates=$c; [void]$d.Download(); $i=$s.CreateUpdateInstaller(); $i.Updates=$c; $r=$i.Install(); "
              "$ok=0; for($n=0;$n -lt $c.Count;$n++){ if($r.GetUpdateResult($n).ResultCode -eq 2){$ok++} }; "
              "'NEXUS-OK=' + $ok; if($r.RebootRequired){ 'NEXUS-REINICIAR' }")
    out = run(script)
    ok = int(next((l.split("=")[1] for l in out.splitlines() if l.startswith("NEXUS-OK=")), "0"))
    message = f"{ok} de {len(ids)} drivers instalados." + (" Reinicie o computador." if "NEXUS-REINICIAR" in out else "")
    if ok < len(ids):
        raise ToolError(message)
    return message


VENDORS = {"nvidia": "https://www.nvidia.com/pt-br/drivers/", "amd": "https://www.amd.com/pt/support/download/drivers.html",
           "radeon": "https://www.amd.com/pt/support/download/drivers.html", "intel": "https://www.intel.com.br/content/www/br/pt/download-center/home.html"}


def video_site(run=winrun.powershell, open_page=None) -> str:
    names = " ".join(str(g.get("Name", "")) for g in ask("Get-CimInstance Win32_VideoController | Select-Object Name", run)).lower()
    for brand, url in VENDORS.items():
        if brand in names:
            (open_page or os.startfile)(url)
            return "Abri a página oficial do driver da sua placa de vídeo."
    raise ToolError("não reconheci o fabricante da placa de vídeo")


def removed_apps(log: Path | None = None) -> list[dict]:
    try:
        history = json.loads((log or apps.log_path()).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [row(e["name"], f"Removido em {time.strftime('%d/%m/%Y', time.localtime(e['t']))}", id=e["name"]) for e in reversed(history)]


def open_store(ids: list[str], log: Path | None = None, open_page=None) -> str:
    if len(ids) != 1 or ids[0] not in {r["id"] for r in removed_apps(log)}:
        raise ToolError("marque um aplicativo da lista")
    (open_page or os.startfile)(f"ms-windows-store://search/?query={ids[0].replace(' ', '%20')}")
    return "Abri a Microsoft Store na busca do aplicativo."


DELAYS = {"1800": "Daqui a 30 minutos", "3600": "Daqui a 1 hora", "7200": "Daqui a 2 horas", "14400": "Daqui a 4 horas"}


def delays() -> list[dict]:
    return [row(name, "Salve seu trabalho: na hora, os programas são fechados.", id=seconds) for seconds, name in DELAYS.items()]


def shutdown_later(ids: list[str], run=winrun.run) -> str:
    if len(ids) != 1 or ids[0] not in DELAYS:
        raise ToolError("marque um só horário")
    run(["shutdown", "/s", "/t", ids[0]])
    when = time.strftime("%H:%M", time.localtime(time.time() + int(ids[0])))
    return f"O computador desliga às {when}. Dá para cancelar aqui."


def cancel_shutdown(run=winrun.run) -> str:
    try:
        run(["shutdown", "/a"])
    except ToolError as error:
        raise ToolError("não há desligamento agendado") from error
    return "Desligamento cancelado."
