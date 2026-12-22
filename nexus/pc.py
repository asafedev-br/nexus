"""Informações do computador: ficha, discos, drivers, bateria e requisitos do Windows 11.

Nada aqui leva nome de usuário, nome do computador ou número de série.
"""

import json
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

from . import winrun
from .winrun import ToolError

GB = 1024**3


def ask(script: str, run=winrun.powershell) -> list[dict]:
    """Roda uma consulta e devolve sempre uma lista."""
    text = run(f"{script} | ConvertTo-Json -Depth 3 -Compress").strip()
    if not text:
        return []
    found = json.loads(text)
    return found if isinstance(found, list) else [found]


def row(label: str, detail: str = "", badge: str = "", level: str = "", **extra) -> dict:
    return {"label": label, "detail": detail, "badge": badge, "level": level, **extra}


SPECS = """$o=Get-CimInstance Win32_OperatingSystem; $c=Get-CimInstance Win32_Processor|Select-Object -First 1
$b=Get-CimInstance Win32_BaseBoard; $m=@(Get-CimInstance Win32_PhysicalMemory); $g=@(Get-CimInstance Win32_VideoController)
[pscustomobject]@{os=$o.Caption; build=$o.BuildNumber; cpu=$c.Name; cores=$c.NumberOfCores; threads=$c.NumberOfLogicalProcessors
board=($b.Manufacturer+' '+$b.Product); ram=[math]::Round(($m|Measure-Object Capacity -Sum).Sum/1GB); modules=$m.Count
speed=$m[0].Speed; gpu=(($g|ForEach-Object Name) -join ', ')
disks=@(Get-PhysicalDisk|ForEach-Object{$_.FriendlyName+' ('+[math]::Round($_.Size/1GB)+' GB, '+$_.MediaType+')'})}"""


def summary(run=winrun.powershell) -> list[dict]:
    s = (ask(SPECS, run) or [{}])[0]
    disks = s.get("disks") or []
    pairs = [
        ("Sistema", f"{s.get('os', '')} (compilação {s.get('build', '')})"),
        ("Processador", f"{str(s.get('cpu', '')).strip()} ({s.get('cores')} núcleos, {s.get('threads')} threads)"),
        ("Placa-mãe", str(s.get("board", "")).strip()),
        ("Memória", f"{s.get('ram')} GB em {s.get('modules')} módulo(s), {s.get('speed')} MHz"),
        ("Vídeo", s.get("gpu", "")),
        ("Discos", "; ".join([disks] if isinstance(disks, str) else disks)),
    ]
    return [row(name, value) for name, value in pairs]


DISKS = """Get-PhysicalDisk | ForEach-Object { $r = $_ | Get-StorageReliabilityCounter -ErrorAction SilentlyContinue
[pscustomobject]@{name=$_.FriendlyName; type=[string]$_.MediaType; size=$_.Size; health=[string]$_.HealthStatus; temp=$r.Temperature; wear=$r.Wear; hours=$r.PowerOnHours} }"""


def disk_health(run=winrun.powershell) -> list[dict]:
    rows = []
    for d in ask(DISKS, run):
        extra = [f"{round((d.get('size') or 0) / GB)} GB", d.get("type") or ""]
        if d.get("temp"):
            extra.append(f"{d['temp']} °C")
        if d.get("wear") is not None:
            extra.append(f"desgaste {d['wear']}%")
        if d.get("hours"):
            extra.append(f"{d['hours']} horas ligado")
        ok = d.get("health") == "Healthy"
        life = None if d.get("wear") is None else max(0, 100 - d["wear"])
        rows.append(row(d.get("name", "Disco"), ", ".join(e for e in extra if e), "Saudável" if ok else "Atenção", "ok" if ok else "bad", life=life, temp=d.get("temp")))
    return rows


def volumes(run=winrun.powershell) -> list[dict]:
    found = ask("""Get-Volume | Where-Object { $_.DriveLetter -and $_.DriveType -eq 'Fixed' } | ForEach-Object {
$d = Get-Partition -DriveLetter $_.DriveLetter -ErrorAction SilentlyContinue | Get-Disk | Get-PhysicalDisk -ErrorAction SilentlyContinue
[pscustomobject]@{letter=[string]$_.DriveLetter; size=$_.Size; free=$_.SizeRemaining; type=[string]$d.MediaType} }""", run)
    return [row(f"Disco {v['letter']}:", f"{v.get('type') or 'tipo desconhecido'}, {round(v.get('free', 0) / GB)} GB livres de {round(v.get('size', 0) / GB)} GB",
                "TRIM" if v.get("type") == "SSD" else "Desfragmentar" if v.get("type") == "HDD" else "Otimizar", id=v["letter"],
                used=round(100 - 100 * v.get("free", 0) / v["size"]) if v.get("size") else 0) for v in found]


def optimize(letters: list[str], run=winrun.elevated) -> str:
    if any(len(x) != 1 or not x.isalpha() for x in letters):
        raise ToolError("disco inválido")
    # Sem -ReTrim nem -Defrag, o Windows escolhe o certo para cada tipo de disco.
    run("; ".join(f"Optimize-Volume -DriveLetter {x}" for x in letters))
    return f"{len(letters)} disco(s) otimizado(s), cada um do jeito certo para o tipo dele."


def drivers(run=winrun.powershell) -> list[dict]:
    found = ask("Get-CimInstance Win32_PnPEntity -Filter 'ConfigManagerErrorCode <> 0' | Select-Object Name, ConfigManagerErrorCode", run)
    codes = {22: "desativado", 28: "sem driver instalado", 10: "não consegue iniciar", 43: "parou por causa de erros"}
    return [row(d.get("Name") or "Aparelho desconhecido", codes.get(d["ConfigManagerErrorCode"], f"erro {d['ConfigManagerErrorCode']} do Windows"),
                "Atenção", "info" if d["ConfigManagerErrorCode"] == 22 else "bad") for d in found]


def parse_battery(xml: str) -> list[dict]:
    root = ET.fromstring(xml)
    space = {"b": "http://schemas.microsoft.com/battery/2012"}
    rows = []
    for number, battery in enumerate(root.iterfind(".//b:Batteries/b:Battery", space), 1):
        value = lambda name: int(battery.findtext(f"b:{name}", "0", space) or 0)
        design, full, cycles = value("DesignCapacity"), value("FullChargeCapacity"), value("CycleCount")
        if not design:
            continue
        health = min(100, round(100 * full / design))
        level = "ok" if health >= 80 else "info" if health >= 60 else "bad"
        advice = "Saudável." if health >= 80 else "Já perdeu capacidade." if health >= 60 else "Vale pensar em trocar."
        rows.append(row(f"Bateria {number}", f"Guarda {full} mWh de {design} mWh originais. {advice}" + (f" {cycles} ciclos." if cycles else ""), f"{health}%", level, value=health))
    return rows


def battery(run=winrun.run) -> list[dict]:
    with tempfile.TemporaryDirectory(prefix="nexus-") as folder:
        report = Path(folder) / "bateria.xml"
        run(["powercfg", "/batteryreport", "/xml", "/output", str(report)], 60)
        return parse_battery(report.read_text(encoding="utf-8-sig", errors="replace")) if report.exists() else []


W11 = """$c=Get-CimInstance Win32_Processor|Select-Object -First 1; $m=Get-CimInstance Win32_ComputerSystem
$d=Get-CimInstance Win32_LogicalDisk -Filter "DeviceID='$env:SystemDrive'"
$s=Get-ItemProperty 'HKLM:\\SYSTEM\\CurrentControlSet\\Control\\SecureBoot\\State' -ErrorAction SilentlyContinue
$t=(tpmtool getdeviceinformation | Out-String)
[pscustomobject]@{ram=[math]::Round($m.TotalPhysicalMemory/1GB); disk=[math]::Round($d.Size/1GB); cores=$c.NumberOfCores; mhz=$c.MaxClockSpeed
width=$c.AddressWidth; uefi=($null -ne $s); secure=($s.UEFISecureBootEnabled -eq 1); tpm=$t}"""


def windows11(run=winrun.powershell) -> list[dict]:
    s = (ask(W11, run) or [{}])[0]
    tpm = str(s.get("tpm", ""))
    version = next((line.split(":", 1)[1].strip() for line in tpm.splitlines() if "2.0" in line and ":" in line), "")
    checks = [
        ("Processador de 64 bits com 2 núcleos e 1 GHz", s.get("width") == 64 and (s.get("cores") or 0) >= 2 and (s.get("mhz") or 0) >= 1000, "O modelo exato precisa estar na lista da Microsoft."),
        ("Memória de 4 GB ou mais", (s.get("ram") or 0) >= 4, f"Este computador tem {s.get('ram')} GB."),
        ("Disco do sistema com 64 GB ou mais", (s.get("disk") or 0) >= 64, f"O disco do Windows tem {s.get('disk')} GB."),
        ("UEFI", bool(s.get("uefi")), "Modo de inicialização moderno, escolhido na BIOS."),
        ("Inicialização Segura ligada", bool(s.get("secure")), "Liga-se na BIOS (Secure Boot)."),
        ("TPM 2.0", bool(version), "Na BIOS costuma se chamar TPM, fTPM ou PTT."),
    ]
    return [row(name, note, "Atende" if ok else "Não atende", "ok" if ok else "bad") for name, ok, note in checks]
